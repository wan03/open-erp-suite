# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R74: the content of the three built-in campaign templates.

The content has the shape of automation_oca's JSON export as extended by
automation_oca_mass_mailing, automation_oca_goal, automation_oca_ab_test and
automation_oca_send_time (R4). Its texts are ours, in English; they are marked
for translation here, so that ``i18n/es.po`` carries their Spanish versions and
a new automation gets its step names and its messages in every installed
language (``AutomationTemplate._get_full_content``).

Message bodies use QWeb's ``t-out``, because Community renders the body of a
mail template with QWeb (``mail.template.body_html``).
"""

# These texts are constants of the module: no environment exists yet to
# translate them with.
# pylint: disable=prefer-env-translation

from odoo.tools.translate import LazyGettext, LazyTranslate

_lt = LazyTranslate(__name__)

MODULE = "automation_oca_template"

WEEKDAYS = {
    "send_monday": True,
    "send_tuesday": True,
    "send_wednesday": True,
    "send_thursday": True,
    "send_friday": True,
    "send_saturday": False,
    "send_sunday": False,
}


def _step(name, step_type, trigger_type, interval, interval_type, **values):
    """A step as automation_oca exports it, with automation_oca's defaults."""
    step = {
        "name": name,
        "domain": "[]",
        "apply_parent_domain": True,
        "step_type": step_type,
        "trigger_interval": interval,
        "trigger_interval_type": interval_type,
        "expiry": False,
        "expiry_interval": 0,
        "trigger_type": trigger_type,
        "mail_author_id": False,
        "mail_template_id": False,
        "server_action_id": False,
        "server_context": "{}",
        "activity_type_id": False,
        "activity_summary": False,
        "activity_note": False,
        "activity_date_deadline_range": 0,
        "activity_date_deadline_range_type": False,
        "activity_user_type": False,
        "activity_user_id": False,
        "activity_user_field_id": False,
        "sms_allow_unsubscribe": True,
        "sms_template_id": False,
        "send_time_mode": "any",
        "steps": [],
    }
    step.update(values)
    return step


def _mail_template(name, body, model_id):
    return {
        "name": {"en_US": name},
        "subject": {"en_US": name},
        "body_html": {"en_US": body},
        "model_id": model_id,
        "auto_delete": True,
        "lang": False,
        "email_from": False,
        "email_to": False,
        "partner_to": False,
        "reply_to": False,
    }


def _call_activity_type():
    """Community's "Call" activity type, reused when it exists (R73)."""
    return {
        "name": {"en_US": "Call"},
        "summary": {},
        "sequence": 3,
        "delay_count": 2,
        "delay_unit": "days",
        "delay_from": "previous_activity",
        "icon": "fa-phone",
        "decoration_type": False,
        "res_model": False,
        "triggered_next_type_id": False,
        "chaining_type": "suggest",
        "category": "phonecall",
        "default_note": False,
    }


def _goal(domain, date_field_id, amount_field_id, days):
    return {
        "kind": "document",
        "domain": domain,
        "model_id": False,
        "related_domain": "[]",
        "link_field_id": False,
        "date_field_id": date_field_id,
        "amount_field_id": amount_field_id,
        "stop": True,
        "attribution_days": days,
        "attribution_basis": "sent",
    }


# 1. "New lead follow-up" (Leads, crm.lead)
LEAD_MAIL = f"{MODULE}.builtin_lead_thanks_mail_template"
LEAD_SMS = f"{MODULE}.builtin_lead_reminder_sms_template"
LEAD_ACTION = f"{MODULE}.builtin_lead_priority_server_action"

NEW_LEAD_FOLLOW_UP = {
    "name": _lt("New lead follow-up"),
    "domain": "[('type', '=', 'lead')]",
    "model_id": "crm.model_crm_lead",
    "field_id": False,
    "is_periodic": False,
    "steps": [
        _step(
            _lt("Thanks for your interest"),
            "mail",
            "start",
            0,
            "hours",
            mail_template_id=LEAD_MAIL,
            send_time_mode="window",
            send_hour_from=9.0,
            send_hour_to=17.0,
            send_tz_source="recipient",
            steps=[
                _step(
                    _lt("Quick reminder"),
                    "sms",
                    "mail_not_open",
                    3,
                    "days",
                    sms_template_id=LEAD_SMS,
                ),
                _step(
                    _lt("Raise priority"),
                    "action",
                    "mail_click",
                    0,
                    "hours",
                    server_action_id=LEAD_ACTION,
                ),
            ],
            **WEEKDAYS,
        ),
    ],
    "activity_types": {},
    "mail_templates": {
        LEAD_MAIL: _mail_template(
            _lt("Thanks for your interest"),
            _lt(
                '<p>Hello <t t-out="object.contact_name or object.partner_name '
                "or ''\"/>,</p><p>Thank you for getting in touch. Reply to this email "
                "if you would like us to call you.</p>"
            ),
            "crm.model_crm_lead",
        ),
    },
    "sms_templates": {
        LEAD_SMS: {
            "name": {"en_US": _lt("Quick reminder")},
            "body": {
                "en_US": _lt(
                    "Hello, we wrote to you a few days ago. Reply here or call us if "
                    "you have any questions."
                )
            },
            "model_id": "crm.model_crm_lead",
            "lang": False,
        },
    },
    "server_actions": {
        LEAD_ACTION: {
            "name": {"en_US": _lt("Raise priority")},
            "state": "code",
            "model_id": "crm.model_crm_lead",
            "binding_model_id": False,
            "binding_type": "action",
            "code": "records.write({'priority': '2'})",
        },
    },
    "goal": _goal(
        "[('won_status', '=', 'won')]",
        "crm.field_crm_lead__date_closed",
        "crm.field_crm_lead__expected_revenue",
        30,
    ),
}

# 2. "Bring back quiet contacts" (Contacts, res.partner)
QUIET_MAIL_A = f"{MODULE}.builtin_quiet_miss_you_mail_template"
QUIET_MAIL_B = f"{MODULE}.builtin_quiet_news_mail_template"

BRING_BACK_QUIET_CONTACTS = {
    "name": _lt("Bring back quiet contacts"),
    "domain": "[('email', '!=', False)]",
    "model_id": "base.model_res_partner",
    "field_id": False,
    "is_periodic": False,
    "steps": [
        _step(
            _lt("We miss you"),
            "mail",
            "start",
            0,
            "hours",
            mail_template_id=QUIET_MAIL_A,
            ab_test={
                "enabled": True,
                "mode": "winner",
                "test_share": 20,
                "decision": "auto",
                "period": 2,
                "period_type": "days",
                "metric": "click_rate",
                "variants": [
                    {
                        "code": "A",
                        "share": 50,
                        "mail_template_id": False,
                        "sms_template_id": False,
                    },
                    {
                        "code": "B",
                        "share": 50,
                        "mail_template_id": QUIET_MAIL_B,
                        "sms_template_id": False,
                    },
                ],
            },
            steps=[
                _step(
                    _lt("Call the contact"),
                    "activity",
                    "mail_reply",
                    0,
                    "hours",
                    activity_type_id="mail.mail_activity_data_call",
                    activity_summary=_lt("Call the contact"),
                    activity_date_deadline_range_type="days",
                    activity_user_type="generic",
                    activity_user_field_id="base.field_res_partner__user_id",
                ),
            ],
        ),
    ],
    "activity_types": {"mail.mail_activity_data_call": _call_activity_type()},
    "mail_templates": {
        QUIET_MAIL_A: _mail_template(
            _lt("We miss you"),
            _lt(
                '<p>Hello <t t-out="object.name"/>,</p><p>It has been a while. Here '
                "is what is new with us.</p>"
            ),
            "base.model_res_partner",
        ),
        QUIET_MAIL_B: _mail_template(
            _lt("Something new for you"),
            _lt(
                '<p>Hello <t t-out="object.name"/>,</p><p>We have news we think you '
                "will like.</p>"
            ),
            "base.model_res_partner",
        ),
    },
    "sms_templates": {},
    "server_actions": {},
}

# 3. "Quotation follow-up" (Customers, sale.order; needs sale)
QUOTATION_MAIL = f"{MODULE}.builtin_quotation_question_mail_template"

QUOTATION_FOLLOW_UP = {
    "name": _lt("Quotation follow-up"),
    "domain": "[('state', '=', 'sent')]",
    "model_id": "sale.model_sale_order",
    "field_id": False,
    "is_periodic": False,
    "steps": [
        _step(
            _lt("About your quotation"),
            "mail",
            "start",
            2,
            "days",
            mail_template_id=QUOTATION_MAIL,
            steps=[
                _step(
                    _lt("Call about the quotation"),
                    "activity",
                    "mail_not_reply",
                    3,
                    "days",
                    activity_type_id="mail.mail_activity_data_call",
                    activity_summary=_lt("Call about the quotation"),
                    activity_date_deadline_range_type="days",
                    activity_user_type="generic",
                    activity_user_field_id="sale.field_sale_order__user_id",
                ),
            ],
        ),
    ],
    "activity_types": {"mail.mail_activity_data_call": _call_activity_type()},
    "mail_templates": {
        QUOTATION_MAIL: _mail_template(
            _lt("About your quotation"),
            _lt(
                '<p>Hello <t t-out="object.partner_id.name"/>,</p><p>Do you have any '
                'questions about quotation <t t-out="object.name"/>? Just reply to '
                "this email.</p>"
            ),
            "sale.model_sale_order",
        ),
    },
    "sms_templates": {},
    "server_actions": {},
    "goal": _goal(
        "[('state', '=', 'sale')]",
        False,
        "sale.field_sale_order__amount_untaxed",
        14,
    ),
}

# The built-in templates of data/automation_template_data.xml, by external id.
BUILTIN_CONTENTS = {
    f"{MODULE}.template_new_lead_follow_up": NEW_LEAD_FOLLOW_UP,
    f"{MODULE}.template_bring_back_quiet_contacts": BRING_BACK_QUIET_CONTACTS,
    f"{MODULE}.template_quotation_follow_up": QUOTATION_FOLLOW_UP,
}


def plain(value):
    """The content with its marked texts as their English sources (JSON)."""
    if isinstance(value, LazyGettext):
        return value._source
    if isinstance(value, dict):
        return {key: plain(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [plain(item) for item in value]
    return value
