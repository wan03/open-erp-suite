**Set up a form**

1. Open the page in the website editor and click the form.
2. Set its action to *Create an Opportunity*.
3. In the form options, choose:
   - *Lead tags*: the CRM tags every lead of this form gets, for example "Web: quote";
   - *Lead source* and *Lead campaign*: used when the visitor's own campaign source is
     unknown;
   - *Ask for marketing consent*: the mailing list a visitor joins by ticking the
     consent box. The box appears above the submit button. Click its text to change it,
     and translate it with the website's translation mode.
4. Save.

Leads show the form page and the consent in the *Website form* tab of the lead.

The campaign source of a lead is chosen in this order: the UTM cookies of a visitor who
accepted optional cookies; then the `utm_source`, `utm_medium` and `utm_campaign` of the
page address, when a UTM record of that name exists; then the form's source and
campaign. Values of the address that match no record are listed at the end of the
lead's notes ("Landing page UTM: …"). No UTM record is created from them.

**Follow up leads with emails (OCA automation)**

This module adds no automation engine. To send follow-up emails to the leads of a
tagged form, install OCA `automation_oca` and `automation_oca_mass_mailing`, then:

1. Go to *Marketing > Automation* and create an automation.
2. Set *Model* to *Lead/Opportunity*.
3. Set the domain to the form's tag, for example
   `[("tag_ids.name", "=", "Web: quote")]`. To write only to leads who gave consent,
   add `("marketing_consent", "=", True)`.
4. Add a mail step with the follow-up email, and the later steps you need.
5. Start the automation.

Each new lead of the form is enrolled once and gets the emails of the steps. Leads from
untagged forms are not enrolled.

**Spam protection**

Every form built with the website editor gets a hidden field that people never see. A
submission that fills it creates nothing, sends nothing, and gets the normal success
answer. One INFO line is logged with the model and the form page. reCAPTCHA and
Turnstile keep working as before.

The marketing consent is a single opt-in: the subscription is active at once. Double
opt-in is planned for a later version.
