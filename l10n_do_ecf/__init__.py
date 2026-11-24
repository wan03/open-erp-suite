from . import controllers
from . import models
from . import wizard


def _post_init_hook(env):
    """R77: preset the e-CF fields of the taxes of existing Dominican companies."""
    for company in env["res.company"].search([("chart_template", "=", "do")]):
        Template = env["account.chart.template"].with_company(company)
        tax_data = {
            xmlid: values
            for xmlid, values in Template._get_do_ecf_account_tax().items()
            if Template.ref(xmlid, raise_if_not_found=False)
        }
        if tax_data:
            Template._load_data({"account.tax": tax_data})
