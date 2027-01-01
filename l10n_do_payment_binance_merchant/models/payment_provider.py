# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import SQL

from odoo.addons.payment_binance_merchant import const as binance_const

from .. import const

# Context key: the DGII check waits until a write has set the new journal.
DEFER_DGII_CHECK = "l10n_do_binance_defer_dgii_check"


class PaymentProvider(models.Model):
    _inherit = "payment.provider"

    # R112: the Dominican notice. Every Binance provider holds it (so copies made
    # for later companies have it too); the form shows it for DO companies only.
    l10n_do_binance_notice = fields.Html(
        string="Dominican Republic Notice", translate=True, sanitize=True
    )
    l10n_do_binance_is_do = fields.Boolean(
        string="Dominican Company", compute="_compute_l10n_do_binance_is_do"
    )
    # R110, R111: the decision in force for the provider's current journal.
    l10n_do_binance_dgii_decided = fields.Boolean(
        string="DGII Column Chosen", compute="_compute_l10n_do_binance_dgii"
    )
    l10n_do_binance_dgii_choice = fields.Char(
        string="Reported to DGII As", compute="_compute_l10n_do_binance_dgii"
    )

    @api.depends("code", "company_id.country_id")
    def _compute_l10n_do_binance_is_do(self):
        for provider in self:
            provider.l10n_do_binance_is_do = (
                provider.code == binance_const.PROVIDER_CODE
                and provider.company_id.country_id.code == "DO"
            )

    @api.depends("journal_id", "binance_decision_ids")
    def _compute_l10n_do_binance_dgii(self):
        for provider in self:
            decision = provider._l10n_do_binance_dgii_decision()
            provider.l10n_do_binance_dgii_decided = bool(decision)
            provider.l10n_do_binance_dgii_choice = decision.option_label

    def _l10n_do_binance_dgii_decision(self, journal=None):
        """R111: the DGII decision in force for ``journal`` (by default, the
        provider's current journal), if any."""
        self.ensure_one()
        # The journal is read as superuser: administrators without accounting
        # rights also enable providers, and Community's compute of the journal
        # searches the company's bank journals.
        journal = self.sudo().journal_id if journal is None else journal
        if not self.id or not journal:
            return self.env["payment.provider.decision"]
        return (
            self.env["payment.provider.decision"]
            .sudo()
            .search(
                [
                    ("provider_id", "=", self.id),
                    ("topic", "=", const.DGII_TOPIC),
                    ("journal_id", "=", journal.id),
                    ("superseded_by_id", "=", False),
                ],
                limit=1,
            )
        )

    # === CRUD === #

    @api.model_create_multi
    def create(self, vals_list):
        providers = super().create(vals_list)
        providers._l10n_do_binance_fill_notice()
        return providers

    def write(self, vals):
        """R111: the DGII choice is checked against the journal the provider has
        once the write is done, so that a new journal and the move to enabled
        can be saved together."""
        to_check = self.browse()
        if vals.get("state") == "enabled":
            to_check |= self.filtered(lambda p: p.state != "enabled")
        if "journal_id" in vals:
            # Our design: an enabled provider cannot move to an undecided
            # journal either ("changing the provider's journal asks again").
            to_check |= self
        result = super(
            PaymentProvider, self.with_context(**{DEFER_DGII_CHECK: True})
        ).write(vals)
        to_check.filtered(lambda p: p.state == "enabled")._l10n_do_binance_check_dgii()
        return result

    def _binance_check_can_enable(self, code=None):
        """R111 (Q6, default: block): extends R12's check of the move to
        enabled."""
        result = super()._binance_check_can_enable(code=code)
        if not self.env.context.get(DEFER_DGII_CHECK):
            self._l10n_do_binance_check_dgii(code=code)
        return result

    def _l10n_do_binance_check_dgii(self, code=None):
        """R111: for a DO company, no enabled Binance provider without a DGII
        decision for its current journal (M21). Test state is not checked."""
        for provider in self:
            if (code or provider.code) != binance_const.PROVIDER_CODE:
                continue
            if provider.company_id.country_id.code != "DO":
                continue
            if not provider._l10n_do_binance_dgii_decision():
                # M21
                raise UserError(
                    self.env._(
                        "Choose how this journal is reported to DGII before you "
                        "enable Binance Pay."
                    )
                )

    # === SETUP DECISIONS (R110) === #

    def _get_decision_topics(self):
        """R110: the DGII topic, for Binance providers of DO companies only."""
        topics = super()._get_decision_topics()
        if (
            self.code == binance_const.PROVIDER_CODE
            and self.company_id.country_id.code == "DO"
        ):
            letters = self.env._(
                "DGII letters of 10 October 2023 and 16 September 2024: crypto is "
                "not legal tender and is not a currency under the exchange regime."
            )
            # The options are neutral, in the spec's order; their keys are the
            # values of the journal's DGII payment method (l10n_do_dgii_formats
            # R41), which the choice writes.
            topics[const.DGII_TOPIC] = {
                "title": self.env._("How this journal is reported to DGII"),
                "options": [
                    (
                        "other",
                        self.env._("Other forms of sale"),
                        "\n".join(
                            (
                                self.env._(
                                    "Reads crypto as a means of payment that DGII's "
                                    "columns do not list."
                                ),
                                self.env._(
                                    "- DGII's 607 format, field 23, as recorded in "
                                    "specs/l10n_do_dgii_formats.md, Appendix B."
                                ),
                                "- " + letters,
                            )
                        ),
                    ),
                    (
                        "barter",
                        self.env._("Barter"),
                        "\n".join(
                            (
                                self.env._(
                                    "Reads goods exchanged for an asset that is not "
                                    "money as a barter."
                                ),
                                self.env._("- DGII's 607 format, field 22."),
                                "- " + letters,
                            )
                        ),
                    ),
                    (
                        "bank",
                        self.env._("Cheque/transfer/deposit"),
                        "\n".join(
                            (
                                self.env._(
                                    "Reads the Binance balance as an account the "
                                    "money is deposited into."
                                ),
                                self.env._("- DGII's 607 format, field 18."),
                                self.env._(
                                    "- l10n_do_dgii_formats R41, which gives every "
                                    "bank journal this default: a design choice of "
                                    "that module, not an official rule."
                                ),
                            )
                        ),
                    ),
                ],
            }
        return topics

    # === DOMINICAN NOTICE (R112) === #

    def _l10n_do_binance_fill_notice(self):
        """R112: give the notice of the installed provider (in every language
        it has) to the Binance providers in ``self`` that have none. Copies get
        it from ``copy``; this covers providers made from scratch and those that
        existed when the module was installed."""
        template = self.env.ref(const.TEMPLATE_PROVIDER, raise_if_not_found=False)
        if not template:
            return
        targets = (self - template).filtered(
            lambda p: p.code == binance_const.PROVIDER_CODE
            and not p.l10n_do_binance_notice
        )
        if not targets:
            return
        # A translated Html field keeps one value per language; copying the
        # column copies them all at once.
        self.env.flush_all()
        self.env.cr.execute(
            SQL(
                "UPDATE payment_provider SET l10n_do_binance_notice = "
                "(SELECT l10n_do_binance_notice FROM payment_provider WHERE id = %s) "
                "WHERE id IN %s",
                template.id,
                tuple(targets.ids),
            )
        )
        targets.invalidate_recordset(["l10n_do_binance_notice"])
