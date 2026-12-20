from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError

from .l10n_do_rnc_import import DEFAULT_URLS
from .l10n_do_rnc_registry import DEFAULT_STALE_DAYS, PARAM

TERMS_URL = "https://dgii.gov.do/Paginas/TerminosUso.aspx"


def next_sunday_0800(now=None):
    """R50: the next Sunday at 08:00 UTC, strictly in the future."""
    now = now or fields.Datetime.now()
    candidate = now.replace(hour=8, minute=0, second=0, microsecond=0)
    candidate += timedelta(days=(6 - candidate.weekday()) % 7)
    if candidate <= now:
        candidate += timedelta(days=7)
    return candidate


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    # R51, global settings (administrators only, like this whole page)
    l10n_do_rnc_weekly = fields.Boolean(
        string="Download the DGII taxpayer list every week"
    )
    l10n_do_rnc_terms_read = fields.Boolean(
        string="I have read DGII's terms of use",
        help=f"DGII's terms of use: {TERMS_URL}",
    )
    l10n_do_rnc_terms_info = fields.Char(
        string="Terms confirmed", compute="_compute_l10n_do_rnc_info"
    )
    l10n_do_rnc_source = fields.Selection(
        [("csv", "CSV list"), ("txt", "TXT list (with trade names)")],
        string="Taxpayer list source",
        default="csv",
        config_parameter=PARAM + "source",
    )
    l10n_do_rnc_stale_days = fields.Integer(
        string="Staleness limit (days)",
        default=DEFAULT_STALE_DAYS,
        config_parameter=PARAM + "stale_days",
    )
    l10n_do_rnc_post_policy = fields.Selection(
        related="company_id.l10n_do_rnc_post_policy", readonly=False
    )
    # R45
    l10n_do_rnc_list_date = fields.Date(
        string="List date", compute="_compute_l10n_do_rnc_info"
    )
    l10n_do_rnc_last_checked = fields.Datetime(
        string="Last checked", compute="_compute_l10n_do_rnc_info"
    )
    l10n_do_rnc_listed_count = fields.Integer(
        string="Listed taxpayers", compute="_compute_l10n_do_rnc_info"
    )
    l10n_do_rnc_last_run_id = fields.Many2one(
        "l10n_do_rnc.import", string="Last import", compute="_compute_l10n_do_rnc_info"
    )
    l10n_do_rnc_last_run_state = fields.Selection(
        related="l10n_do_rnc_last_run_id.state", string="Last import state"
    )

    def _compute_l10n_do_rnc_info(self):
        state = self.env["l10n_do_rnc.registry"]._get_state()
        listed = (
            self.env["l10n_do_rnc.entry"].sudo().search_count([("listed", "=", True)])
        )
        last_run = self.env["l10n_do_rnc.import"].sudo().search([], limit=1)
        ICP = self.env["ir.config_parameter"].sudo()
        user_id = ICP.get_param(PARAM + "terms_confirmed_by")
        confirmed_on = ICP.get_param(PARAM + "terms_confirmed_on")
        info = False
        if user_id and confirmed_on:
            user = self.env["res.users"].sudo().browse(int(user_id)).exists()
            info = self.env._(
                "%(user)s, %(date)s", user=user.name or user_id, date=confirmed_on
            )
        for settings in self:
            settings.l10n_do_rnc_list_date = state["list_date"]
            settings.l10n_do_rnc_last_checked = state["last_checked"]
            settings.l10n_do_rnc_listed_count = listed
            settings.l10n_do_rnc_last_run_id = last_run
            settings.l10n_do_rnc_terms_info = info

    def _l10n_do_rnc_cron(self):
        return self.env.ref("l10n_do_rnc_registry.ir_cron_update").sudo()

    @api.model
    def get_values(self):
        values = super().get_values()
        values["l10n_do_rnc_weekly"] = self._l10n_do_rnc_cron().active
        return values

    def set_values(self):
        result = super().set_values()
        cron = self._l10n_do_rnc_cron()
        if self.l10n_do_rnc_weekly and not cron.active:
            if not self.l10n_do_rnc_terms_read:
                raise UserError(
                    self.env._(
                        "Before switching on the weekly download, read DGII's terms "
                        "of use (%s) and confirm it by ticking the box.",
                        TERMS_URL,
                    )
                )
            ICP = self.env["ir.config_parameter"].sudo()
            ICP.set_param(PARAM + "terms_confirmed_by", str(self.env.uid))
            ICP.set_param(
                PARAM + "terms_confirmed_on",
                fields.Datetime.to_string(fields.Datetime.now()),
            )
            cron.write({"active": True, "nextcall": next_sunday_0800()})
        elif not self.l10n_do_rnc_weekly and cron.active:
            cron.active = False
        return result

    def action_l10n_do_rnc_import_now(self):
        return self.env["l10n_do_rnc.import"].action_import_now()

    def action_l10n_do_rnc_upload(self):
        self.env["l10n_do_rnc.import"]._check_manager()
        return self.env["ir.actions.act_window"]._for_xml_id(
            "l10n_do_rnc_registry.action_upload"
        )

    def action_l10n_do_rnc_open_runs(self):
        return self.env["ir.actions.act_window"]._for_xml_id(
            "l10n_do_rnc_registry.action_import"
        )

    @api.model
    def _l10n_do_rnc_default_urls(self):
        return DEFAULT_URLS
