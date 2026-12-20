from datetime import timedelta

from odoo import api, fields, models

from ..tools.numbers import check_digit_passes, normalize, number_kind

PARAM = "l10n_do_rnc_registry."
DEFAULT_STALE_DAYS = 14
ENTRY_FIELDS = [
    "number",
    "legal_name",
    "trade_name",
    "activity",
    "start_date",
    "status",
    "status_group",
    "regime",
    "listed",
    "unlisted_on",
    "status_since",
    "previous_status",
]


def format_date(value):
    """Dates in messages are written DD/MM/AAAA, as DGII does."""
    return value.strftime("%d/%m/%Y") if value else ""


class L10nDoRncRegistry(models.AbstractModel):
    """R12, R53: the one entry point for lookups in the registry."""

    _name = "l10n_do_rnc.registry"
    _description = "DGII taxpayer list lookups"

    @api.model
    def _param(self, key, default=None):
        return self.env["ir.config_parameter"].sudo().get_param(PARAM + key, default)

    @api.model
    def _set_param(self, key, value):
        self.env["ir.config_parameter"].sudo().set_param(PARAM + key, value)

    @api.model
    def _get_state(self):
        """List date, last check, staleness (R53). Read from system parameters
        (cached), so no query once warm."""
        list_date = fields.Date.to_date(self._param("list_date") or False)
        last_checked = fields.Datetime.to_datetime(self._param("last_checked") or False)
        try:
            stale_days = int(self._param("stale_days", DEFAULT_STALE_DAYS))
        except ValueError:
            stale_days = DEFAULT_STALE_DAYS
        today = fields.Date.context_today(self)
        stale = bool(list_date and list_date < today - timedelta(days=stale_days))
        return {
            "list_date": list_date,
            "last_checked": last_checked,
            "loaded": bool(list_date),
            "stale": stale,
            "stale_days": stale_days,
        }

    @api.model
    def _lookup(self, numbers):
        """One query for many normalised numbers: {number: entry} (R76)."""
        numbers = list({n for n in numbers if n})
        if not numbers:
            return {}
        entries = (
            self.env["l10n_do_rnc.entry"]
            .sudo()
            .search_fetch([("number", "in", numbers)], ENTRY_FIELDS)
        )
        return {entry.number: entry.sudo(False) for entry in entries}

    @api.model
    def check(self, text, state=None, entries=None):
        """R12: the registry check of any text.

        Returns a dict: number, kind (rnc, cedula, none, wrong_length),
        check_digit (pass, fail, na), entry (a record, possibly empty), listed,
        status_group (of the entry), list_date, stale, loaded.

        ``state`` and ``entries`` (from :meth:`_get_state` and :meth:`_lookup`)
        let callers check many numbers with one query."""
        state = state or self._get_state()
        number = normalize(text)
        kind = number_kind(number)
        entry = self.env["l10n_do_rnc.entry"]
        if number and len(number) <= 11:
            if entries is None:
                entries = self._lookup([number])
            entry = entries.get(number, entry)
        passes = check_digit_passes(number)
        if passes is None:
            check_digit = "na"
        elif passes or (entry and entry.listed):
            check_digit = "pass"  # R11
        else:
            check_digit = "fail"
        return {
            "number": number,
            "kind": kind,
            "check_digit": check_digit,
            "entry": entry,
            "listed": bool(entry and entry.listed),
            "status_group": entry.status_group if entry else False,
            "list_date": state["list_date"],
            "stale": state["stale"],
            "loaded": state["loaded"],
        }

    @api.model
    def _is_listed(self, number):
        """R11, R13: is the normalised number listed?"""
        return bool(
            number
            and self.env["l10n_do_rnc.entry"]
            .sudo()
            .search_count([("number", "=", number), ("listed", "=", True)], limit=1)
        )
