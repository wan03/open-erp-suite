from odoo import api, models


class _TimeoutSession:
    """R30: a session whose requests use the import's timeout."""

    def __init__(self, session, timeout):
        self._session = session
        self._timeout = timeout

    def request(self, method, url, **kwargs):
        kwargs["timeout"] = self._timeout
        return self._session.request(method, url, **kwargs)

    def __getattr__(self, name):
        return getattr(self._session, name)


class L10nDoEcfClient(models.AbstractModel):
    _inherit = "l10n_do_ecf.client"

    @api.model
    def _get_session(self, company, environment):
        # EXTENDS l10n_do_ecf (R30): each HTTP call to DGII made during an
        # import has a 10-second timeout.
        session = super()._get_session(company, environment)
        timeout = self.env.context.get("l10n_do_ecf_imp_timeout")
        return _TimeoutSession(session, timeout) if timeout else session
