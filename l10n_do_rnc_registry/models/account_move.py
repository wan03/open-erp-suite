from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..tools.numbers import KIND_CEDULA, KIND_RNC
from .l10n_do_rnc_registry import format_date

VENDOR_TYPES = ("in_invoice", "in_refund", "in_receipt")
CUSTOMER_TYPES = ("out_invoice", "out_refund")


class AccountMove(models.Model):
    _inherit = "account.move"

    l10n_do_rnc_banner = fields.Text(
        string="DGII taxpayer list warning", compute="_compute_l10n_do_rnc_banner"
    )
    l10n_do_rnc_banner_level = fields.Selection(
        [("warning", "Warning"), ("danger", "Danger")],
        compute="_compute_l10n_do_rnc_banner",
    )
    l10n_do_rnc_entry_id = fields.Many2one(
        "l10n_do_rnc.entry",
        string="DGII taxpayer list entry",
        compute="_compute_l10n_do_rnc_banner",
    )

    @api.depends(
        "move_type",
        "company_id",
        "partner_id",
        "commercial_partner_id",
        "invoice_date",
    )
    def _compute_l10n_do_rnc_banner(self):
        infos = self._l10n_do_rnc_infos()
        for move in self:
            info = infos.get(move) or {}
            move.l10n_do_rnc_banner = info.get("text", False)
            move.l10n_do_rnc_banner_level = info.get("level", False)
            move.l10n_do_rnc_entry_id = info.get("entry", False)

    def _l10n_do_rnc_infos(self):
        """R61-R65, R68: {move: banner info} with one registry query."""
        Registry = self.env["l10n_do_rnc.registry"]
        state = Registry._get_state()
        if not state["loaded"]:  # R53
            return {}
        moves = self.filtered(
            lambda m: m.move_type in VENDOR_TYPES + CUSTOMER_TYPES
            and m.company_id.country_id.code == "DO"
            and (m.commercial_partner_id or m.partner_id)
        )
        numbers = {
            move: (
                move.commercial_partner_id or move.partner_id
            )._l10n_do_rnc_partner_number()
            for move in moves
        }
        entries = Registry._lookup(numbers.values())
        infos = {}
        for move, number in numbers.items():
            check = Registry.check(number, state=state, entries=entries)
            info = move._l10n_do_rnc_info(check)
            if info:
                infos[move] = info
        return infos

    def _l10n_do_rnc_info(self, check):
        self.ensure_one()
        if check["kind"] not in (KIND_RNC, KIND_CEDULA):  # R64
            return None
        vendor = self.move_type in VENDOR_TYPES
        partner = (self.commercial_partner_id or self.partner_id).display_name
        number = check["number"]
        list_date = format_date(check["list_date"])
        entry = check["entry"]
        level = "warning"
        if entry and entry.listed:
            group = entry.status_group
            if group == "active":
                return None
            params = {
                "partner": partner,
                "number": number,
                "status": entry.status,
                "date": list_date,
            }
            if vendor:
                text = self.env._(
                    "The supplier %(partner)s (%(number)s) is %(status)s in DGII's "
                    "taxpayer list of %(date)s.",
                    **params,
                )
            else:
                text = self.env._(
                    "The customer %(partner)s (%(number)s) is %(status)s in DGII's "
                    "taxpayer list of %(date)s.",
                    **params,
                )
            if entry.status == "CESE TEMPORAL":
                text += " " + self.env._(
                    "A taxpayer in temporary cessation may not issue NCF."
                )
            elif entry.status == "DADO DE BAJA":
                text += " " + self.env._("A deregistered taxpayer may not issue NCF.")
            if group == "closed":
                level = "danger"
            if (
                entry.status_since
                and self.invoice_date
                and entry.status_since > self.invoice_date
            ):  # R68
                text += " " + self.env._(
                    "This status appeared in the list of %(since)s, after the "
                    "document's date.",
                    since=format_date(entry.status_since),
                )
        elif entry:
            role = self.env._("supplier") if vendor else self.env._("customer")
            text = self.env._(
                "The %(role)s %(partner)s (%(number)s) is no longer in DGII's "
                "taxpayer list (since %(since)s; last status %(status)s).",
                role=role,
                partner=partner,
                number=number,
                since=format_date(entry.unlisted_on),
                status=entry.status or "",
            )
            group = "not_listed"
        elif check["kind"] == KIND_RNC:
            role = self.env._("supplier") if vendor else self.env._("customer")
            text = self.env._(
                "The %(role)s's RNC %(number)s (%(partner)s) is not in DGII's list "
                "of %(date)s.",
                role=role,
                number=number,
                partner=partner,
                date=list_date,
            )
            group = "no_entry"
        elif vendor:
            text = self.env._(
                "The supplier's cédula %(number)s (%(partner)s) is not in DGII's "
                "taxpayer list of %(date)s; the person may be registered with DGII "
                "without being a taxpayer.",
                number=number,
                partner=partner,
                date=list_date,
            )
            group = "no_entry"
        else:
            return None  # R63: a customer's cédula with no entry
        if check["stale"]:  # R64
            text += " " + self.env._(
                "The list of %(date)s is old (more than %(days)s days).",
                date=list_date,
                days=self.env["l10n_do_rnc.registry"]._get_state()["stale_days"],
            )
        return {
            "text": text,
            "level": level,
            "entry": entry,
            "group": group,
            "status": entry.status if entry else False,
            "listed": bool(entry and entry.listed),
            "list_date": list_date,
            "number": number,
        }

    def action_l10n_do_rnc_open_entry(self):
        """R65: open the registry entry of the banner."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "l10n_do_rnc.entry",
            "res_id": self.l10n_do_rnc_entry_id.id,
            "view_mode": "form",
            "target": "current",
        }

    # ------------------------------------------------------------------
    # R66, R67: at posting
    # ------------------------------------------------------------------

    def _post(self, soft=True):
        infos = self._l10n_do_rnc_infos()
        refused = []
        for move, info in infos.items():
            if move.move_type not in VENDOR_TYPES or not info["listed"]:
                continue
            policy = move.company_id.l10n_do_rnc_post_policy
            group = info["group"]
            if (policy == "refuse_closed" and group == "closed") or (
                policy == "refuse_inactive" and group in ("closed", "inactive", "other")
            ):
                refused.append(
                    self.env._(
                        "%(move)s: %(partner)s, %(number)s, %(status)s",
                        move=move.display_name,
                        partner=(
                            move.commercial_partner_id or move.partner_id
                        ).display_name,
                        number=info["number"],
                        status=info["status"],
                    )
                )
        if refused:
            raise UserError(
                self.env._(
                    "These documents cannot be posted: their supplier's status in "
                    "DGII's taxpayer list is refused by the company's posting "
                    "policy.\n%s",
                    "\n".join(refused),
                )
            )
        posted = super()._post(soft=soft)
        for move in posted:
            info = infos.get(move)
            if info and move.move_type in VENDOR_TYPES:
                move.message_post(
                    body=Markup("<p>%s</p><p>%s</p>")
                    % (
                        self.env._("Posted with this DGII taxpayer list warning:"),
                        info["text"],
                    ),
                    subtype_xmlid="mail.mt_note",
                )
        return posted
