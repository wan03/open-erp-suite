Website forms that create leads do more with this module:

- **Tags, source and campaign per form.** A form whose action is "Create an
  Opportunity" can set CRM tags, a UTM source and a UTM campaign on every lead it
  creates. The values are signed, so visitors cannot change them.
- **Campaign source kept without cookies.** When a visitor refuses optional cookies,
  the `utm_source`, `utm_medium` and `utm_campaign` of the page address are still sent
  with the form, matched to existing UTM records, and noted on the lead when they match
  none. Nothing is stored in the browser.
- **Form page.** The lead records the page the form was sent from.
- **Marketing consent.** A form can ask for consent to marketing emails. A ticked box
  subscribes the visitor to a mailing list and records on the lead when, on which
  list, and with which words consent was given.
- **Spam trap.** Every website form gets a hidden honeypot field. Submissions that fill
  it are dropped quietly, before any captcha check.

Leads from tagged forms can then be followed up by an `automation_oca` automation that
selects them by tag (see Usage).
