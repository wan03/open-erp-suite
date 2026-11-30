# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Names shared by the server and the form scripts (specs/website_storefront.md B.4)."""

# R78: the honeypot input. The name is ours.
HONEYPOT_FIELD = "website_url_extra"
HONEYPOT_CLASS = "o_lead_capture_hp"
# Off screen, not display:none, so that naive bots still see and fill it.
HONEYPOT_STYLE = (
    "position:absolute;left:-10000px;top:auto;width:1px;height:1px;overflow:hidden;"
)
# R79: the id answered to a submission caught by the honeypot. Record ids are
# positive, so it refers to no record, and the form script treats it as success.
HONEYPOT_FAKE_ID = -1
WEBSITE_FORM_ROUTE = "/website/form/<string:model_name>"

# R73: the path of the page the form was submitted from.
PARAM_FORM_PAGE = "lead_capture_form_page"
# R72: UTM values copied from the page URL at submit time, keyed by the
# utm.mixin field they feed.
PARAM_UTM = {
    "source_id": "lead_capture_utm_source",
    "medium_id": "lead_capture_utm_medium",
    "campaign_id": "lead_capture_utm_campaign",
}
# R74, R75: the consent checkbox, its label as shown, and the list of the form.
PARAM_CONSENT = "lead_capture_consent"
PARAM_CONSENT_TEXT = "lead_capture_consent_text"
PARAM_CONSENT_LIST = "lead_capture_consent_list"
CONSENT_BLOCK_CLASS = "s_lead_capture_consent"
CONSENT_LABEL_CLASS = "s_lead_capture_consent_label"

# Submission parameters that never become record values or custom fields.
PRIVATE_PARAMS = (
    HONEYPOT_FIELD,
    PARAM_FORM_PAGE,
    *PARAM_UTM.values(),
    PARAM_CONSENT,
    PARAM_CONSENT_TEXT,
    PARAM_CONSENT_LIST,
)

# R70: values a lead form signs, so that a visitor cannot alter them.
LEAD_SIGNED_FIELDS = ("tag_ids", "source_id", "campaign_id", PARAM_CONSENT_LIST)

# Key under which the private values travel with the record values from
# extract_data() to insert_record(). Popped before the record is created.
PRIVATE_VALUES_KEY = "__lead_capture__"

FORM_PAGE_SIZE = 512
CONSENT_TEXT_SIZE = 500
UTM_NOTE_VALUE_SIZE = 64
