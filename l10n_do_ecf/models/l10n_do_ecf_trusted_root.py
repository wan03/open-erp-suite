"""Certification-authority roots trusted for buyer responses (spec R70a).

The list is the database's, for every company, and empty by default: an administrator
adds the roots of the Dominican accredited certification authorities. A buyer
response's signer whose subject serialNumber is the e-CF's RNCComprador is trusted only
when its certificate chains, valid at the signing time, to one of these roots.
"""

import base64

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from ..tools import pki, xmldsig


class L10nDoEcfTrustedRoot(models.Model):
    _name = "l10n_do_ecf.trusted.root"
    _description = "Certification authority trusted for e-CF buyer responses"
    _order = "name, id"

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    content = fields.Binary(
        string="Root certificate",
        required=True,
        attachment=False,
        help="The CA's self-signed root certificate, PEM or DER.",
    )
    content_filename = fields.Char()
    subject = fields.Char(compute="_compute_certificate", store=True)
    fingerprint = fields.Char(
        string="SHA-256 fingerprint", compute="_compute_certificate", store=True
    )
    date_start = fields.Datetime(
        string="Valid from", compute="_compute_certificate", store=True
    )
    date_end = fields.Datetime(
        string="Valid until", compute="_compute_certificate", store=True
    )

    _unique_fingerprint = models.Constraint(
        "UNIQUE(fingerprint)",
        "This certification authority is already trusted.",
    )

    @api.model
    def _load(self, content):
        """The x509 certificate of a `content` value (base64), or raise."""
        try:
            data = base64.b64decode(content or b"")
        except (ValueError, TypeError) as error:
            raise pki.CertificateLoadError(str(error)) from error
        return pki.load_certificate(data)

    @api.depends("content")
    def _compute_certificate(self):
        for root in self:
            try:
                certificate = root._load(root.with_context(bin_size=False).content)
            except pki.CertificateLoadError:
                certificate = None
            if certificate is None:
                root.update(
                    {
                        "subject": False,
                        "fingerprint": False,
                        "date_start": False,
                        "date_end": False,
                    }
                )
                continue
            root.update(
                {
                    "subject": xmldsig.certificate_subject(certificate),
                    "fingerprint": xmldsig.certificate_fingerprint(certificate),
                    "date_start": certificate.not_valid_before,
                    "date_end": certificate.not_valid_after,
                }
            )

    @api.constrains("content")
    def _check_content(self):
        for root in self:
            try:
                certificate = root._load(root.with_context(bin_size=False).content)
            except pki.CertificateLoadError as error:
                raise ValidationError(
                    self.env._(
                        "%(name)s: the file is not one X.509 certificate (%(error)s).",
                        name=root.name,
                        error=error,
                    )
                ) from error
            if not pki.is_ca_root(certificate):
                raise ValidationError(
                    self.env._(
                        "%s: the certificate is not a root certification authority "
                        "(it must be self-issued and marked as a CA).",
                        root.name,
                    )
                )

    @api.model
    def _l10n_do_ecf_certificates(self):
        """R70a: the x509 certificates of the active trusted roots."""
        certificates = []
        for root in self.sudo().search([("active", "=", True)]):
            try:
                certificates.append(
                    root._load(root.with_context(bin_size=False).content)
                )
            except pki.CertificateLoadError:
                continue
        return certificates
