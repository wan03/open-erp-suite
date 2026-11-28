# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tools import SQL, sql


def _fill_missing_campaigns(env):
    """Give each automation without a campaign a new one, titled after it
    (R10, R43). Plain SQL: it also runs before the field is loaded."""
    env.cr.execute(
        "SELECT id, name FROM automation_configuration WHERE campaign_id IS NULL "
        "ORDER BY id"
    )
    rows = env.cr.fetchall()
    if not rows:
        return
    campaigns = env["utm.campaign"].create([{"title": name} for _id, name in rows])
    for (configuration_id, _name), campaign in zip(rows, campaigns, strict=True):
        env.cr.execute(
            SQL(
                "UPDATE automation_configuration SET campaign_id = %s WHERE id = %s",
                campaign.id,
                configuration_id,
            )
        )


def pre_init_hook(env):
    """Create and fill the campaign column before the ORM makes it required,
    so that installing on a database with automations logs no error."""
    if not sql.column_exists(env.cr, "automation_configuration", "campaign_id"):
        sql.create_column(env.cr, "automation_configuration", "campaign_id", "int4")
    _fill_missing_campaigns(env)


def post_init_hook(env):
    """R43: campaigns for automations that have none, and step mailings for
    existing email steps. Emails sent before installation get no trace."""
    _fill_missing_campaigns(env)
    env["automation.configuration"].invalidate_model(["campaign_id"])
    env["automation.configuration.step"].with_context(active_test=False).search(
        [("step_type", "in", ["mail", "sms"]), ("mailing_id", "=", False)]
    )._create_step_mailings()
