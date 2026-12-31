# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Sub-ledger check (R22), holdings (R75), tax summary (R77) and the
accountant's file (R79)."""

import base64
import csv
import datetime
import io

from markupsafe import Markup

from odoo import api, fields, models

from ..models.account_crypto_movement import ACQUISITIONS, GAIN_KINDS, ZERO
from ..models.crypto_tools import (
    format_quantity,
    local_datetime,
    quantity_to_decimal,
    quantize_money,
    share,
    to_decimal,
    utc_naive,
)


class AccountCryptoCheck(models.TransientModel):
    """ "Verificar submayor" (R22)."""

    _name = "account.crypto.check"
    _description = "Check the crypto sub-ledger"

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    result_html = fields.Html(compute="_compute_result_html", sanitize=False)
    difference_count = fields.Integer(compute="_compute_result_html")

    @api.depends("company_id")
    def _compute_result_html(self):
        Movement = self.env["account.crypto.movement"]
        for wizard in self:
            differences = Movement._crypto_check_subledger(wizard.company_id)
            wizard.difference_count = len(differences)
            if not differences:
                wizard.result_html = Markup(
                    "<div class='alert alert-success mb-0'>%s</div>"
                ) % self.env._("The sub-ledger and the ledger agree.")
                continue
            rows = Markup()
            for item in differences:
                rows += Markup(
                    "<tr><td>%s</td><td>%s</td><td class='text-end'>%s</td>"
                    "<td class='text-end'>%s</td></tr>"
                ) % (item["name"], item["what"], item["subledger"], item["ledger"])
            wizard.result_html = Markup(
                "<table class='table table-sm'><thead><tr><th>%s</th><th>%s</th>"
                "<th class='text-end'>%s</th><th class='text-end'>%s</th></tr></thead>"
                "<tbody>%s</tbody></table>"
            ) % (
                self.env._("Place or account"),
                self.env._("Difference"),
                self.env._("Sub-ledger"),
                self.env._("Ledger"),
                rows,
            )


class AccountCryptoHoldingWizard(models.TransientModel):
    """ "Tenencias de criptoactivos" as of a date (R75)."""

    _name = "account.crypto.holding.wizard"
    _description = "Crypto holdings as of a date"

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    date = fields.Date(required=True, default=fields.Date.context_today)

    def _crypto_cutoff(self):
        policy = self.env["account.crypto.policy"]._crypto_policy_at(
            self.company_id, self.date, raise_if_none=False
        )
        hour, minute, second = policy._crypto_cutoff() if policy else (23, 59, 59)
        local = datetime.datetime.combine(
            self.date, datetime.time(hour, minute, second)
        )
        return utc_naive(local, self.company_id._crypto_tz())

    def _crypto_rows(self):
        """Quantities and amounts rebuilt from posted movements up to the end
        of the date, with the latest price at or before the cut-off."""
        self.ensure_one()
        company = self.company_id
        currency = company.currency_id
        Movement = self.env["account.crypto.movement"]
        Price = self.env["account.crypto.price"]
        Place = self.env["account.crypto.place"].with_context(active_test=False)
        places = Place.search(
            [("company_id", "=", company.id)]
        )
        quantities = places._crypto_quantities(until=self.date)
        cutoff = self._crypto_cutoff()
        rows = []
        for place in places:
            movements = Movement.search(
                [
                    ("place_id", "=", place.id),
                    ("state", "=", "posted"),
                    ("date", "<=", self.date),
                ]
            )
            if not movements:
                continue
            qty = quantities.get(place.id, 0)
            cost = sum((to_decimal(m.cost_delta) for m in movements), ZERO)
            carrying = sum((to_decimal(m.carrying_delta) for m in movements), ZERO)
            basis = sum((to_decimal(m.basis_delta) for m in movements), ZERO)
            price = Price._crypto_latest(company, place.coin_id, cutoff)
            fair = (
                Movement._crypto_value(place.coin_id, qty, price, company, self.date)
                if price
                else None
            )
            rows.append(
                {
                    "company_id": company.id,
                    "coin_id": place.coin_id.id,
                    "place_id": place.id,
                    "quantity_text": format_quantity(qty, place.coin_id.decimals),
                    "quantity": float(quantity_to_decimal(qty, place.coin_id.decimals)),
                    "cost": float(quantize_money(cost, currency)),
                    "carrying_amount": float(quantize_money(carrying, currency)),
                    "tax_basis": float(quantize_money(basis, currency)),
                    "price_id": price.id,
                    "price_note": False if price else self.env._("No price"),
                    "fair_value": float(fair) if fair is not None else 0.0,
                    "unrecorded_difference": float(fair - carrying)
                    if fair is not None
                    else 0.0,
                }
            )
        return rows

    def action_show(self):
        self.ensure_one()
        lines = self.env["account.crypto.holding.line"].create(self._crypto_rows())
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Crypto holdings at %s", self.date),
            "res_model": "account.crypto.holding.line",
            "view_mode": "list,pivot",
            "domain": [("id", "in", lines.ids)],
        }


class AccountCryptoHoldingLine(models.TransientModel):
    _name = "account.crypto.holding.line"
    _description = "Crypto holding as of a date"

    company_id = fields.Many2one("res.company", readonly=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    coin_id = fields.Many2one(
        "account.crypto.coin", string="Crypto asset", readonly=True
    )
    place_id = fields.Many2one("account.crypto.place", string="Place", readonly=True)
    quantity_text = fields.Char(string="Quantity", readonly=True)
    quantity = fields.Float(string="Quantity (display)", digits=(36, 18), readonly=True)
    cost = fields.Monetary(readonly=True)
    carrying_amount = fields.Monetary(readonly=True)
    tax_basis = fields.Monetary(readonly=True)
    price_id = fields.Many2one(
        "account.crypto.price", string="Price used", readonly=True
    )
    price_time = fields.Datetime(related="price_id.time", string="Price time")
    price_source = fields.Selection(related="price_id.source", string="Price source")
    price_note = fields.Char(string="Price note", readonly=True)
    fair_value = fields.Monetary(readonly=True)
    unrecorded_difference = fields.Monetary(readonly=True)


class AccountCryptoTaxSummary(models.TransientModel):
    """ "Resumen fiscal de criptoactivos" (R77)."""

    _name = "account.crypto.tax.summary"
    _description = "Crypto tax summary"

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    currency_id = fields.Many2one(related="company_id.currency_id")
    date_from = fields.Date(required=True)
    date_to = fields.Date(required=True)
    summary_html = fields.Html(compute="_compute_summary_html", sanitize=False)

    def _crypto_data(self):
        self.ensure_one()
        Policy = self.env["account.crypto.policy"]
        policy = Policy._crypto_policy_at(
            self.company_id, self.date_to, raise_if_none=False
        )
        allocations = self.env["account.crypto.lot.allocation"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("state", "=", "posted"),
                ("kind", "in", tuple(GAIN_KINDS)),
                ("date", ">=", self.date_from),
                ("date", "<=", self.date_to),
            ]
        )
        totals = {}
        for allocation in allocations.filtered(lambda a: not a.tax_gain_empty):
            key = (allocation.coin_id.code, allocation.term)
            totals.setdefault(key, {"gains": 0.0, "losses": 0.0})
            if allocation.tax_gain >= 0:
                totals[key]["gains"] += allocation.tax_gain
            else:
                totals[key]["losses"] += allocation.tax_gain
        review = allocations.filtered("tax_gain_empty").movement_id
        choices = []
        if policy:
            for name in (
                "cost_method",
                "lot_pooling",
                "tax_gain_timing",
                "tax_gain_class",
            ):
                field = policy._fields[name]
                labels = dict(field._description_selection(self.env))
                choices.append(
                    {
                        "label": field.get_description(self.env)["string"],
                        "value": labels.get(policy[name], ""),
                        "source": policy[f"{name}_source"] or "",
                        "by": policy[f"{name}_chosen_by"].name or "",
                        "at": policy[f"{name}_chosen_at"],
                    }
                )
        Allocation = self.env["account.crypto.lot.allocation"]
        terms = dict(Allocation._fields["term"]._description_selection(self.env))
        return {
            "policy": policy,
            "choices": choices,
            "totals": [
                {
                    "coin": coin,
                    "term": terms.get(term, ""),
                    "gains": values["gains"],
                    "losses": values["losses"],
                }
                for (coin, term), values in sorted(totals.items())
            ],
            "review": review,
        }

    @api.depends("company_id", "date_from", "date_to")
    def _compute_summary_html(self):
        for wizard in self:
            if not (wizard.date_from and wizard.date_to):
                wizard.summary_html = False
                continue
            wizard.summary_html = self.env["ir.qweb"]._render(
                "account_crypto_ledger.tax_summary_body",
                {"data": wizard._crypto_data(), "doc": wizard},
            )

    def action_print(self):
        return self.env.ref(
            "account_crypto_ledger.action_report_crypto_tax_summary"
        ).report_action(self)


class AccountCryptoExport(models.TransientModel):
    """ "Exportar movimientos para el contador" (R79)."""

    _name = "account.crypto.export"
    _description = "Export crypto movements for the accountant"

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    date_from = fields.Date(required=True)
    date_to = fields.Date(required=True)
    file_data = fields.Binary(string="File", readonly=True, attachment=False)
    file_name = fields.Char(readonly=True)

    HEADER = [
        "fecha_hora_utc",
        "fecha_local",
        "empresa",
        "movimiento",
        "tipo",
        "criptoactivo",
        "red",
        "ubicacion",
        "cantidad",
        "precio",
        "moneda_precio",
        "fuente_precio",
        "valor_razonable",
        "moneda_empresa",
        "lote",
        "fecha_adquisicion",
        "costo_liberado",
        "ajuste_liberado",
        "base_fiscal_liberada",
        "ganancia_contable",
        "ganancia_fiscal",
        "dias_tenencia",
        "plazo",
        "comision_cantidad",
        "comision_activo",
        "comision_valor",
        "contraparte",
        "documento",
        "asiento",
        "referencias_externas",
        "version_politica",
    ]

    def _crypto_spanish_env(self):
        lang = self.env["res.lang"].search(
            [("code", "=like", "es%"), ("active", "=", True)], limit=1
        )
        return self.with_context(lang=lang.code or self.env.lang).env

    def _crypto_rows(self):
        self.ensure_one()
        company = self.company_id
        currency = company.currency_id
        es_env = self._crypto_spanish_env()
        Movement = self.env["account.crypto.movement"]
        kinds = dict(Movement._fields["kind"]._description_selection(es_env))
        Price = self.env["account.crypto.price"]
        sources = dict(Price._fields["source"]._description_selection(es_env))
        tz = company._crypto_tz()

        def money(value):
            return f"{quantize_money(value, currency):f}"

        movements = Movement.search(
            [
                ("company_id", "=", company.id),
                ("state", "=", "posted"),
                ("date", ">=", self.date_from),
                ("date", "<=", self.date_to),
            ],
            order="time, id",
        )
        rows = []
        for movement in movements:
            coin = movement.coin_id
            price = movement.price_id
            base = {
                "fecha_hora_utc": movement.time.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "fecha_local": movement.date.isoformat(),
                "empresa": company.name,
                "movimiento": movement.name,
                "tipo": kinds.get(movement.kind, movement.kind),
                "criptoactivo": coin.code,
                "red": movement.place_id.network or "",
                "ubicacion": movement.place_id.name,
                "precio": price.price_text or "",
                "moneda_precio": price.quote_currency_id.name or "",
                "fuente_precio": sources.get(price.source, "") if price else "",
                "moneda_empresa": currency.name,
                "contraparte": movement.partner_id.name or "",
                "documento": movement.document_ref.display_name
                if movement.document_ref
                else "",
                "asiento": movement.move_id.name or "",
                "referencias_externas": movement._crypto_refs_text(),
                "version_politica": movement.policy_id.name or "",
            }
            parts = []
            total_qty = abs(movement._crypto_atomic())
            fair_total = to_decimal(movement.fair_value or movement.cost)
            allocations = movement.allocation_ids.sorted("sequence")
            if allocations:
                given = ZERO
                for index, allocation in enumerate(allocations):
                    qty = int(allocation.quantity_atomic or 0)
                    last = index == len(allocations) - 1
                    if movement.kind == "remeasurement":
                        fair = to_decimal(allocation.proceeds)
                    elif last:
                        fair = fair_total - given
                    else:
                        fair = share(fair_total, qty, total_qty, currency)
                    given += fair
                    gain_kind = movement.kind in GAIN_KINDS
                    acquired = local_datetime(allocation.lot_id.acquired_at, tz).date()
                    parts.append(
                        {
                            "cantidad": format_quantity(-qty, coin.decimals),
                            "valor_razonable": money(fair),
                            "lote": allocation.lot_id.name,
                            "fecha_adquisicion": acquired.isoformat(),
                            "costo_liberado": money(allocation.cost_released),
                            "ajuste_liberado": money(allocation.adjustment_released),
                            "base_fiscal_liberada": money(
                                allocation.tax_basis_released
                            ),
                            "ganancia_contable": money(allocation.book_gain)
                            if gain_kind
                            else "",
                            "ganancia_fiscal": money(allocation.tax_gain)
                            if gain_kind and not allocation.tax_gain_empty
                            else "",
                            "dias_tenencia": str(allocation.holding_days),
                            "plazo": {"short": "corto", "long": "largo"}.get(
                                allocation.term, ""
                            ),
                        }
                    )
            elif movement.kind in ACQUISITIONS and movement.created_lot_ids:
                for lot in movement.created_lot_ids.sorted("id"):
                    acquired = local_datetime(lot.acquired_at, tz).date()
                    qty = int(lot.quantity_atomic or 0)
                    fair = (
                        share(fair_total, qty, total_qty, currency)
                        if movement.fair_value
                        else to_decimal(lot.cost)
                    )
                    parts.append(
                        {
                            "cantidad": format_quantity(qty, coin.decimals),
                            "valor_razonable": money(fair),
                            "lote": lot.name,
                            "fecha_adquisicion": acquired.isoformat(),
                        }
                    )
            else:
                parts.append(
                    {
                        "cantidad": format_quantity(
                            movement._crypto_atomic(), coin.decimals
                        ),
                        "valor_razonable": money(fair_total),
                    }
                )
            for index, part in enumerate(parts):
                row = dict.fromkeys(self.HEADER, "")
                row.update(base)
                row.update(part)
                if index == 0 and movement.fee_quantity_atomic:
                    row["comision_cantidad"] = format_quantity(
                        int(movement.fee_quantity_atomic), coin.decimals
                    )
                    row["comision_activo"] = movement.fee_asset or ""
                if index == 0 and movement.fee_value:
                    row["comision_valor"] = money(movement.fee_value)
                    row["comision_activo"] = movement.fee_asset or ""
                rows.append([row[column] for column in self.HEADER])
        return rows

    def _crypto_csv(self):
        buffer = io.StringIO()
        writer = csv.writer(buffer, delimiter=",", lineterminator="\r\n")
        writer.writerow(self.HEADER)
        writer.writerows(self._crypto_rows())
        return ("\ufeff" + buffer.getvalue()).encode("utf-8")

    def action_export(self):
        self.ensure_one()
        self.write(
            {
                "file_data": base64.b64encode(self._crypto_csv()),
                "file_name": f"criptoactivos_{self.company_id.id}_"
                f"{self.date_from.isoformat()}_{self.date_to.isoformat()}.csv",
            }
        )
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{self._name}/{self.id}/file_data/"
            f"{self.file_name}?download=true",
            "target": "self",
        }

