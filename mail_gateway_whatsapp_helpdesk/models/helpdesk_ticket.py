# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import logging
from datetime import timedelta

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError
from odoo.tools import plaintext2html

_logger = logging.getLogger(__name__)

# R42: the same update is not sent twice within this time
UPDATE_REPEAT = timedelta(seconds=60)


class HelpdeskTicket(models.Model):
    _name = "helpdesk.ticket"
    _inherit = ["helpdesk.ticket", "mail.whatsapp.document.mixin"]

    # R12
    whatsapp_channel_id = fields.Many2one(
        "discuss.channel",
        string="WhatsApp conversation",
        index="btree_not_null",
        readonly=True,
        copy=False,
        ondelete="set null",
    )
    whatsapp_gateway_id = fields.Many2one(
        "mail.gateway",
        string="WhatsApp number",
        related="whatsapp_channel_id.gateway_id",
    )
    whatsapp_window_end = fields.Datetime(
        string="Service window end", related="whatsapp_channel_id.whatsapp_window_end"
    )
    whatsapp_window_summary = fields.Char(
        string="WhatsApp window", compute="_compute_whatsapp_window_summary"
    )
    # R13
    whatsapp_last_message_date = fields.Datetime(
        string="Last WhatsApp", readonly=True, copy=False
    )
    # R15
    whatsapp_from_channel = fields.Boolean(
        string="From WhatsApp",
        compute="_compute_whatsapp_from_channel",
        search="_search_whatsapp_from_channel",
    )
    # R24, used by the ticket limit of step 4 (R54)
    whatsapp_created_by_route = fields.Boolean(
        string="Opened by a WhatsApp message", readonly=True, copy=False
    )
    # R54: the time of the message that opened the ticket
    whatsapp_route_date = fields.Datetime(
        string="Opened by WhatsApp on", readonly=True, copy=False
    )

    # R42: when each update (event and template) was last sent
    whatsapp_update_log = fields.Json(
        string="WhatsApp notices sent", readonly=True, copy=False
    )

    def _whatsapp_ticket_channel(self):
        return self.env.ref(
            "mail_gateway_whatsapp_helpdesk.helpdesk_ticket_channel_whatsapp",
            raise_if_not_found=False,
        )

    @api.depends("channel_id")
    def _compute_whatsapp_from_channel(self):
        channel = self._whatsapp_ticket_channel()
        for ticket in self:
            ticket.whatsapp_from_channel = (
                bool(channel) and ticket.channel_id == channel
            )

    def _search_whatsapp_from_channel(self, operator, value):
        if operator not in ("=", "!="):
            return NotImplemented
        channel = self._whatsapp_ticket_channel()
        positive = (operator == "=") == bool(value)
        return [("channel_id", "in" if positive else "not in", channel.ids)]

    @api.depends("whatsapp_channel_id", "whatsapp_window_end")
    @api.depends_context("uid", "tz")
    def _compute_whatsapp_window_summary(self):
        """R12: until when free messages may be sent, in the user's time zone."""
        now = fields.Datetime.now()
        for ticket in self:
            end = ticket.whatsapp_window_end
            if not ticket.whatsapp_channel_id:
                ticket.whatsapp_window_summary = False
            elif end and now < end:
                local = fields.Datetime.context_timestamp(ticket, end)
                ticket.whatsapp_window_summary = self.env._(
                    "Free messages until %(date)s",
                    date=local.strftime("%d/%m/%Y %H:%M"),
                )
            else:
                ticket.whatsapp_window_summary = self.env._(
                    "Templates only (24-hour window closed)"
                )

    def action_whatsapp_open_composer(self):
        """R61: only on tickets the user can read (OCA's record rules)."""
        self.check_access("read")
        return super().action_whatsapp_open_composer()

    def action_whatsapp_open_conversation(self):
        """R12: the ticket's conversation in Discuss."""
        self.ensure_one()
        self.check_access("read")
        channel = self.whatsapp_channel_id
        return {
            "type": "ir.actions.client",
            "tag": "mail.action_discuss",
            "params": {"active_id": f"discuss.channel_{channel.id}"},
        }

    def _whatsapp_touch(self, date):
        """R13: remember the date of the latest WhatsApp message."""
        for ticket in self.sudo():
            if not ticket.whatsapp_last_message_date or (
                date and date > ticket.whatsapp_last_message_date
            ):
                ticket.whatsapp_last_message_date = date

    def message_post(self, **kwargs):
        whatsapp = kwargs.get("gateway_type") == "whatsapp"
        if whatsapp and kwargs.get("message_type", "notification") == "comment":
            self._whatsapp_follow_assignee(kwargs.get("author_id"))
        message = super().message_post(**kwargs)
        if whatsapp:
            self._whatsapp_touch(message.date)
        return message

    def _whatsapp_follow_assignee(self, author_id):
        """R30: the assigned user is told of every customer message, even when
        removed from the followers by hand."""
        for ticket in self.sudo():
            partner = ticket.user_id.partner_id
            if (
                partner
                and partner.id != author_id
                and partner not in ticket.message_partner_ids
            ):
                ticket.message_subscribe(partner_ids=partner.ids)

    # ------------------------------------------------------------------
    # Messages the module sends by itself (R41, R72)
    # ------------------------------------------------------------------
    def _whatsapp_customer_wrote(self, channel):
        """R70: ``channel`` is this WhatsApp ticket's conversation, and the
        customer wrote there at least once."""
        self.ensure_one()
        ticket = self.sudo()
        if not channel or ticket.whatsapp_channel_id != channel:
            return False
        return bool(
            self.env["mail.message"]
            .sudo()
            .search_count(
                [
                    ("model", "=", "discuss.channel"),
                    ("res_id", "=", channel.id),
                    ("whatsapp_wamid", "!=", False),
                ],
                limit=1,
            )
        )

    def _whatsapp_auto_link(self):
        """The contact link of the ticket's conversation, which a message sent
        from the ticket goes through; None if there is none."""
        self.ensure_one()
        channel = self.sudo().whatsapp_channel_id
        if not channel or channel.gateway_id.gateway_type != "whatsapp":
            return None
        link = (
            self.env["res.partner.gateway.channel"]
            .sudo()
            .search(
                [
                    ("gateway_id", "=", channel.gateway_id.id),
                    ("gateway_token", "=", channel.gateway_channel_token),
                ],
                limit=1,
            )
        )
        return link or None

    @api.model
    def _whatsapp_text_html(self, text):
        """A paragraph per line, so that the text sent keeps its blank lines
        (the base turns the message's HTML back into text)."""
        return Markup("").join(
            Markup("<p>%s</p>") % line if line.strip() else Markup("<p><br/></p>")
            for line in (text or "").split("\n")
        )

    def _whatsapp_auto_send(self, text=None, template=None):
        """R41: a message the module sends by itself, posted on the ticket
        and sent through its conversation and gateway like a message of the
        composer (statuses, failures and retries as in the base). Never raises
        (R43): the user's action must always work. Returns whether it was
        posted."""
        self.ensure_one()
        link = self._whatsapp_auto_link()
        if not link:
            return False
        ticket = self.sudo()
        try:
            with self.env.cr.savepoint():
                if template:
                    lang = link.partner_id.lang
                    rendered = (
                        template.sudo()
                        .with_context(lang=lang or self.env.lang)
                        .with_context(default_res_id=ticket.id)
                        .render_body_message()
                    )
                    body = Markup(plaintext2html(rendered))
                else:
                    body = self._whatsapp_text_html(text)
                context = {
                    key: value
                    for key, value in self.env.context.items()
                    if not key.startswith("default_")
                }
                context.update(
                    whatsapp_document_send=True,
                    res_id=ticket.id,
                    whatsapp_template_id=template.id if template else False,
                    mail_post_autofollow_author_skip=True,
                    # the webhook keeps its own posts from being sent; this
                    # one is meant for the customer
                    no_gateway_notification=False,
                )
                ticket.with_context(**context).message_post(
                    body=body,
                    author_id=self.env.user.partner_id.id,
                    subtype_xmlid="mail.mt_comment",
                    message_type="comment",
                    gateway_type="whatsapp",
                    gateway_notifications=[
                        {
                            "channel_type": "gateway",
                            "gateway_channel_id": link.id,
                            "partner_id": link.partner_id.id,
                        }
                    ],
                )
        except Exception:
            _logger.exception(
                "WhatsApp message of ticket %s could not be sent", ticket.number
            )
            return False
        return True

    # ------------------------------------------------------------------
    # Ticket updates to the customer (R40-R43)
    # ------------------------------------------------------------------
    def write(self, vals):
        before = {}
        if {"user_id", "stage_id"} & set(vals):
            before = {
                ticket.id: (ticket.user_id, ticket.stage_id) for ticket in self.sudo()
            }
        result = super().write(vals)
        if before:
            self._whatsapp_update_events(vals, before)
        return result

    def _whatsapp_update_events(self, vals, before):
        """R40: assigned (to someone, not at creation), solved (from an open
        stage to a solved stage) followed by the rating request, reopened
        (from a closed stage to an open one)."""
        for ticket in self.sudo():
            old_user, old_stage = before[ticket.id]
            gateway = ticket.whatsapp_channel_id.gateway_id
            events = []
            if "user_id" in vals and ticket.user_id and ticket.user_id != old_user:
                events.append("assigned")
            stage = ticket.stage_id
            if "stage_id" in vals and stage != old_stage:
                solved_stages = gateway.whatsapp_solved_stage_ids
                if (
                    not old_stage.closed
                    and stage.closed
                    and (not solved_stages or stage in solved_stages)
                ):
                    events += ["solved", "rating"]
                elif old_stage.closed and not stage.closed:
                    events.append("reopened")
            incoming = self.env.context.get("whatsapp_incoming")
            for event in events:
                if incoming is not None:
                    # a customer's message changed the ticket (R23): the
                    # update waits for the message's automatic texts
                    incoming.events.append(("update", ticket, event))
                else:
                    ticket.sudo(False)._whatsapp_send_update(event)

    def _whatsapp_send_update(self, event):
        """R41-R43: an update goes only to a WhatsApp ticket, through its
        conversation and gateway, once the legal choices are made, not to a
        blocked identity, and not twice within a minute. Returns whether it
        was posted."""
        self.ensure_one()
        ticket = self.sudo()
        channel = ticket.whatsapp_channel_id
        gateway = channel.gateway_id
        if not channel or gateway.gateway_type != "whatsapp":
            return False
        template = gateway._whatsapp_update_template(event)
        if not template or not gateway._whatsapp_legal_ready():
            return False
        phone, bsuid = channel._whatsapp_recipient()
        Service = self.env["mail.gateway.whatsapp"]
        if Service._whatsapp_support_blocked(
            gateway, (phone or "").lstrip("+") or False, bsuid
        ):
            return False
        key = f"{event}:{template.id}"
        now = fields.Datetime.now()
        log = dict(ticket.whatsapp_update_log or {})
        last = log.get(key)
        if last and now - fields.Datetime.to_datetime(last) < UPDATE_REPEAT:
            return False
        if not self._whatsapp_auto_send(template=template):
            return False
        log[key] = fields.Datetime.to_string(now)
        ticket.whatsapp_update_log = log
        return True

    # ------------------------------------------------------------------
    # Blocking (R56)
    # ------------------------------------------------------------------
    def action_whatsapp_support_block(self):
        """R56, R61: the agent gives the reason for blocking the number of
        the ticket's conversation."""
        self.ensure_one()
        if not self.env.user.has_group("mail_gateway.gateway_user"):
            raise AccessError(
                self.env._("Only WhatsApp agents can block a WhatsApp number.")
            )
        self.check_access("read")
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Block number"),
            "res_model": "whatsapp.support.block",
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {"default_ticket_id": self.id},
        }
