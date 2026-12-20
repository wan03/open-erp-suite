from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.fields import Domain

from ..tools.listfile import plain
from ..tools.numbers import KIND_CEDULA, KIND_RNC, KIND_WRONG_LENGTH, normalize
from .l10n_do_rnc_registry import format_date

PARTNER_GROUPS = [
    ("active", "Active"),
    ("inactive", "Inactive"),
    ("closed", "Closed"),
    ("other", "Other status"),
    ("not_listed", "Not in the list"),
    ("not_checked", "Not checked"),
]
BADGES = {
    "active": "success",
    "inactive": "warning",
    "closed": "danger",
    "other": "danger",
}


def _plain_name(name):
    return plain(" ".join((name or "").split()))


class ResPartner(models.Model):
    _inherit = "res.partner"

    l10n_do_rnc_number = fields.Char(
        string="DGII number",
        compute="_compute_l10n_do_rnc",
        help="The Tax ID without anything but digits, for Dominican partners.",
    )
    l10n_do_rnc_entry_id = fields.Many2one(
        "l10n_do_rnc.entry",
        string="DGII taxpayer list entry",
        compute="_compute_l10n_do_rnc",
    )
    l10n_do_rnc_status_group = fields.Selection(
        PARTNER_GROUPS,
        string="DGII status group",
        compute="_compute_l10n_do_rnc",
        search="_search_l10n_do_rnc_status_group",
    )
    l10n_do_rnc_panel = fields.Html(
        string="DGII taxpayer list",
        compute="_compute_l10n_do_rnc",
        sanitize=False,
    )
    l10n_do_rnc_badge = fields.Char(compute="_compute_l10n_do_rnc")
    l10n_do_rnc_name_differs = fields.Boolean(
        string="Registered name differs", compute="_compute_l10n_do_rnc"
    )

    # ------------------------------------------------------------------
    # R7, R12
    # ------------------------------------------------------------------

    def _l10n_do_rnc_partner_number(self):
        """R7: digits of the commercial partner's vat, for a partner whose
        country is the Dominican Republic or empty."""
        self.ensure_one()
        commercial = self.commercial_partner_id or self
        if commercial.country_id and commercial.country_id.code != "DO":
            return ""
        return normalize(commercial.vat)

    def _l10n_do_rnc_checks(self):
        """{partner: registry check} for all partners, with one query."""
        Registry = self.env["l10n_do_rnc.registry"]
        state = Registry._get_state()
        numbers = {p: p._l10n_do_rnc_partner_number() for p in self}
        entries = Registry._lookup(numbers.values()) if state["loaded"] else {}
        return {
            partner: Registry.check(number, state=state, entries=entries)
            for partner, number in numbers.items()
        }

    @api.depends(
        "vat",
        "country_id",
        "name",
        "commercial_partner_id.vat",
        "commercial_partner_id.country_id",
    )
    def _compute_l10n_do_rnc(self):
        checks = self._l10n_do_rnc_checks()
        for partner in self:
            check = checks[partner]
            entry = check["entry"] if check["loaded"] else False
            group = "not_checked"
            if check["loaded"] and check["kind"] in (KIND_RNC, KIND_CEDULA):
                group = check["status_group"] if check["listed"] else "not_listed"
            partner.l10n_do_rnc_number = check["number"] or False
            partner.l10n_do_rnc_entry_id = entry
            partner.l10n_do_rnc_status_group = group
            partner.l10n_do_rnc_badge = (
                BADGES.get(entry.status_group) if entry and entry.listed else False
            )
            partner.l10n_do_rnc_name_differs = bool(
                entry
                and partner.name
                and _plain_name(partner.name)
                not in {_plain_name(entry.legal_name), _plain_name(entry.trade_name)}
            )
            partner.l10n_do_rnc_panel = partner._l10n_do_rnc_panel_html(check)

    def _l10n_do_rnc_panel_html(self, check):
        """R57: what the partner form shows under the Tax ID."""
        if not check["number"] or not check["loaded"]:
            return False
        list_date = format_date(check["list_date"])
        if check["stale"]:
            list_date = self.env._("%(date)s (old list)", date=list_date)
        entry = check["entry"]
        kind = check["kind"]
        if kind == KIND_WRONG_LENGTH:
            return self._l10n_do_rnc_box(
                self.env._("An RNC has 9 digits and a cédula 11.")
            )
        if entry and entry.listed:
            rows = [
                (self.env._("Legal name"), entry.legal_name),
                (self.env._("Trade name"), entry.trade_name),
                (self.env._("Regime"), entry.regime),
                (self.env._("Activity"), entry.activity),
                (self.env._("Start of operations"), format_date(entry.start_date)),
                (self.env._("Status since"), format_date(entry.status_since)),
                (self.env._("List of"), list_date),
            ]
            badge = Markup('<span class="badge rounded-pill text-bg-%s">%s</span>') % (
                BADGES.get(entry.status_group, "danger"),
                entry.status or "",
            )
            body = Markup("<div>%s %s</div>") % (self.env._("DGII status:"), badge)
            if self.l10n_do_rnc_name_differs:
                body += Markup('<div class="text-warning">%s</div>') % self.env._(
                    "The name registered with DGII differs: %(name)s",
                    name=entry.legal_name,
                )
            body += Markup("").join(
                Markup("<div><span class='text-muted'>%s</span> %s</div>")
                % (label, value)
                for label, value in rows
                if value
            )
            return Markup('<div class="o_l10n_do_rnc_panel">%s</div>') % body
        if entry:
            text = self.env._(
                "Not in DGII's current list since %(date)s; last status %(status)s.",
                date=format_date(entry.unlisted_on),
                status=entry.status or "",
            )
            if self.l10n_do_rnc_name_differs:
                text += " " + self.env._(
                    "Registered name: %(name)s.", name=entry.legal_name
                )
            return self._l10n_do_rnc_box(text, "danger")
        if check["check_digit"] == "fail":
            if kind == KIND_RNC:
                return self._l10n_do_rnc_box(
                    self.env._("The check digit of this RNC is wrong.")
                )
            return self._l10n_do_rnc_box(
                self.env._("The check digit of this cédula is wrong.")
            )
        if kind == KIND_RNC:
            return self._l10n_do_rnc_box(
                self.env._("Not in DGII's taxpayer list of %(date)s.", date=list_date)
            )
        return self._l10n_do_rnc_box(
            self.env._(
                "Not in DGII's taxpayer list of %(date)s; the person may be "
                "registered with DGII without being a taxpayer.",
                date=list_date,
            ),
            "info",
        )

    @api.model
    def _l10n_do_rnc_box(self, text, level="warning"):
        return Markup('<div class="o_l10n_do_rnc_panel text-%s">%s</div>') % (
            level,
            escape(text),
        )

    @api.model
    def _search_l10n_do_rnc_status_group(self, operator, value):
        """R58: partners by the status group of their number."""
        if operator not in ("in", "not in", "=", "!="):
            return NotImplemented
        values = {value} if isinstance(value, str) else set(value)
        negate = operator in ("not in", "!=")
        loaded = self.env["l10n_do_rnc.registry"]._get_state()["loaded"]
        matched, checkable = [], []
        if loaded:
            self.env.flush_all()
            self.env.cr.execute(
                """
                WITH p AS (
                    SELECT p.id,
                           regexp_replace(coalesce(cp.vat, ''), '[^0-9]', '', 'g')
                               AS num
                      FROM res_partner p
                      JOIN res_partner cp
                        ON cp.id = coalesce(p.commercial_partner_id, p.id)
                      LEFT JOIN res_country c ON c.id = cp.country_id
                     WHERE cp.country_id IS NULL OR c.code = 'DO'
                )
                SELECT p.id,
                       CASE WHEN e.id IS NULL OR NOT e.listed THEN 'not_listed'
                            ELSE e.status_group END
                  FROM p
                  LEFT JOIN l10n_do_rnc_entry e ON e.number = p.num
                 WHERE length(p.num) IN (9, 11)
                """
            )
            for partner_id, group in self.env.cr.fetchall():
                checkable.append(partner_id)
                if group in values:
                    matched.append(partner_id)
        domain = Domain("id", "in", matched)
        if "not_checked" in values:
            domain |= Domain("id", "not in", checkable)
        return ~domain if negate else domain

    # ------------------------------------------------------------------
    # R54-R56, R59
    # ------------------------------------------------------------------

    @api.onchange("vat")
    def _onchange_l10n_do_rnc_vat(self):
        """R55: fill an empty name from the registry (form only)."""
        for partner in self:
            if partner.name:
                continue
            check = partner._l10n_do_rnc_checks()[partner]
            if check["loaded"] and check["entry"] and check["entry"].legal_name:
                partner.name = check["entry"].legal_name

    def action_l10n_do_rnc_use_registered_name(self):
        """R56: replace the name by the registered legal name."""
        list_date = format_date(
            self.env["l10n_do_rnc.registry"]._get_state()["list_date"]
        )
        for partner in self:
            entry = partner.l10n_do_rnc_entry_id
            if not entry or not entry.legal_name:
                continue
            old_name = partner.name
            partner.name = entry.legal_name
            if partner.id:
                partner.message_post(
                    body=self.env._(
                        "Name replaced by the name registered with DGII (taxpayer "
                        "list of %(date)s). Previous name: %(old)s",
                        date=list_date,
                        old=old_name or "",
                    ),
                    subtype_xmlid="mail.mt_note",
                )
        return True

    # ------------------------------------------------------------------
    # R13: Community's check accepts listed numbers
    # ------------------------------------------------------------------

    def check_vat_do(self, vat):
        if super().check_vat_do(vat):
            return True
        return self.env["l10n_do_rnc.registry"]._is_listed(normalize(vat))
