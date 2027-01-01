# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models

# Legal choice L2 (R104) and L3 (R106). No default: the business chooses.
LOCATION_MODES = [
    ("none", "Do not keep the technician's location"),
    (
        "events",
        "Keep the location when each order is started and completed, if the "
        "phone gives it",
    ),
]
SIGNER_ID_MODES = [
    ("name", "Name only"),
    ("name_id", "Name and identity card or passport number"),
]
# R48: not a legal choice.
DIRECTIONS_APPS = [
    ("google", "Google Maps"),
    ("geo", "The phone's map application (geo:)"),
]


class ResCompany(models.Model):
    _inherit = "res.company"

    fsm_day_location_mode = fields.Selection(
        LOCATION_MODES, string="Technician location"
    )
    fsm_day_signer_id_mode = fields.Selection(
        SIGNER_ID_MODES, string="Data of the on-site signer"
    )
    fsm_day_directions_app = fields.Selection(
        DIRECTIONS_APPS, string="Directions app", default="google", required=True
    )
    fsm_day_signature_statement = fields.Text(
        string="Text with the signature",
        translate=True,
        help="Shown to the customer above the signature pad. Empty: the standard text.",
    )

    def _fsm_signature_statement_text(self):
        """R69: the company's statement, or the standard one."""
        self.ensure_one()
        return self.fsm_day_signature_statement or self.env._(
            "With my signature I confirm that the service described above was done."
        )

    def _fsm_day_setup_complete(self):
        """R43, R107: L1, L2 and L3 are all chosen."""
        self.ensure_one()
        return bool(
            self.fsm_worksheet_retention
            and self.fsm_day_location_mode
            and self.fsm_day_signer_id_mode
        )

    def _fsm_legal_settings(self):
        """R34: changes of L2 and L3 are kept as decisions too."""
        settings = super()._fsm_legal_settings()
        only_needed = self.env._(
            "Law 172-13, art. 5, item 8: only data that are adequate, relevant "
            "and not excessive."
        )
        settings["fsm_day_location_mode"] = {
            "fields": ["fsm_day_location_mode"],
            "sources": {
                "none": only_needed,
                "events": self.env._(
                    "Law 172-13, art. 27, item 4: no consent is needed for data "
                    "of an employment or contractual relationship that are "
                    "necessary for it; art. 5, item 3: duty to inform."
                ),
            },
        }
        settings["fsm_day_signer_id_mode"] = {
            "fields": ["fsm_day_signer_id_mode"],
            "sources": {
                "name": only_needed,
                "name_id": self.env._(
                    "Law 172-13, art. 5, item 2, letter a: data adequate and "
                    "relevant to the purpose; art. 27, item 4: data of a "
                    "commercial or contractual relationship necessary for it."
                ),
            },
        }
        return settings
