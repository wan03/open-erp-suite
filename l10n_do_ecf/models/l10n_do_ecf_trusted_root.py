"""Certification-authority roots trusted for buyer responses (spec R70a.2-R70a.6).

The list is empty by default: an administrator adds the roots of the Dominican
accredited certification authorities. A root without a company applies to every
company of the database; a root with a company applies to that company only. A buyer
response's signer that names the buyer's RNC is trusted only when its certificate
chains, valid at the signing and at the receipt time, to a root that applies to the
e-CF's company.
"""

import base64

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import SQL, format_date

from ..tools import pki, xmldsig


class L10nDoEcfTrustedRoot(models.Model):
    _name = "l10n_do_ecf.trusted.root"
    _description = "Certification authority trusted for e-CF buyer responses"
    _order = "name, id"

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company",
        index=True,
        help="Leave empty to trust this root for every company of the database.",
    )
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
    # specs/l10n_do_ecf_revocation.md RV19: the root's revocation lists.
    revocation_source_ids = fields.One2many(
        "l10n_do_ecf.revocation.source",
        "root_id",
        string="Revocation lists",
        context={"active_test": False},
    )

    # R70a.6: the same fingerprint once per company, and once without a company
    # (a plain UNIQUE treats every empty company as different).
    _unique_fingerprint = models.Constraint(
        "UNIQUE(fingerprint, company_id)",
        "This certification authority is already trusted for this company.",
    )
    _unique_fingerprint_shared = models.UniqueIndex(
        "(fingerprint) WHERE company_id IS NULL",
        "This certification authority is already trusted for every company.",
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
            date_start, date_end = pki.validity(certificate)
            root.update(
                {
                    "subject": xmldsig.certificate_subject(certificate),
                    "fingerprint": xmldsig.certificate_fingerprint(certificate),
                    "date_start": date_start,
                    "date_end": date_end,
                }
            )

    @api.constrains("content")
    def _check_content(self):
        """R70a.6: refuse a file that is not one certificate, and a certificate
        that is expired at upload time, not self-issued or not a CA (R70a.3)."""
        now = fields.Datetime.now()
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
            subject = xmldsig.certificate_subject(certificate)
            _date_start, date_end = pki.validity(certificate)
            if date_end < now:
                raise ValidationError(
                    self.env._(
                        "The certificate %(subject)s cannot be trusted: it expired "
                        "on %(date)s.",
                        subject=subject,
                        date=format_date(self.env, date_end),
                    )
                )
            if not pki.is_self_issued(certificate):
                raise ValidationError(
                    self.env._(
                        "The certificate %s cannot be trusted as a root: it is not "
                        "self-issued (its issuer is another certificate). Add the "
                        "root of its certification authority instead.",
                        subject,
                    )
                )
            if not pki.is_ca(certificate):
                raise ValidationError(
                    self.env._(
                        "The certificate %s cannot be trusted as a root: it is not "
                        "a certification authority (basicConstraints must mark it "
                        "as a CA allowed to sign certificates).",
                        subject,
                    )
                )

    @api.constrains("content", "company_id")
    def _check_unique(self):
        """R70a.6: the same fingerprint cannot be added twice for the same company,
        or twice without a company. This gives a readable message; the SQL
        constraint and index above remain the guarantee. The query is raw SQL so
        that it does not flush the new fingerprint first (which would hit the
        index before the message)."""
        for root in self:
            if not root.fingerprint:
                continue
            self.env.cr.execute(
                SQL(
                    "SELECT 1 FROM l10n_do_ecf_trusted_root WHERE fingerprint = %s "
                    "AND company_id IS NOT DISTINCT FROM %s AND id != %s LIMIT 1",
                    root.fingerprint,
                    root.company_id.id or None,
                    root.id,
                )
            )
            if self.env.cr.fetchone():
                raise ValidationError(
                    self.env._(
                        "The certificate %(subject)s is already trusted for %(scope)s.",
                        subject=root.subject,
                        scope=root.company_id.name or self.env._("every company"),
                    )
                )

    # ------------------------------------------------------------------
    # Revocation sources (specs/l10n_do_ecf_revocation.md RV5.1, RV19, RV27)
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        roots = super().create(vals_list)
        roots._l10n_do_ecf_create_root_sources()
        return roots

    def write(self, vals):
        result = super().write(vals)
        if "content" in vals:
            self._l10n_do_ecf_create_root_sources()
        return result

    def unlink(self):
        """RV19: deleting a root deletes its sources and their cached lists."""
        self.env["l10n_do_ecf.revocation.source"].sudo().with_context(
            active_test=False
        ).search([("root_id", "in", self.ids)]).unlink()
        return super().unlink()

    def _l10n_do_ecf_create_root_sources(self):
        """RV5.1: one source per usable distribution point of the root's own
        certificate, signed by the root itself, with a download requested at
        once (RV19). Points that a source of the root already has are skipped,
        so this can run again (RV27)."""
        Sources = (
            self.env["l10n_do_ecf.revocation.source"]
            .sudo()
            .with_context(active_test=False)
        )
        created = Sources.browse()
        for root in self:
            try:
                certificate = root._load(root.with_context(bin_size=False).content)
            except pki.CertificateLoadError:
                continue
            signer = Sources._signer_values(certificate)
            existing = Sources.search(
                [
                    ("root_id", "=", root.id),
                    ("signer_key_hash", "=", signer["signer_key_hash"]),
                ]
            )
            for urls, ignored in pki.distribution_points(certificate):
                if not urls or existing.filtered(
                    lambda s, u=urls: set(u) & set(s._urls())
                ):
                    continue
                source = Sources.create(
                    {
                        "root_id": root.id,
                        "origin": "root",
                        "urls": "\n".join(urls + ignored),
                        "refresh_requested": True,
                        **signer,
                    }
                )
                existing |= source
                created |= source
        if created:
            Sources._wake_cron()
        return created

    @api.model
    def _l10n_do_ecf_certificates(self, company):
        """R70a.2, R70a.3: the x509 certificates of the active roots that apply to
        `company` (its own and those without a company) and are self-issued CAs.
        Never the roots of another company."""
        certificates = []
        roots = self.sudo().search(
            [("active", "=", True), ("company_id", "in", [False, company.id])]
        )
        for root in roots:
            try:
                certificate = root._load(root.with_context(bin_size=False).content)
            except pki.CertificateLoadError:
                continue
            if pki.is_ca_root(certificate):
                certificates.append(certificate)
        return certificates
