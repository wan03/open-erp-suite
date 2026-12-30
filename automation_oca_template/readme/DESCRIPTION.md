This module adds campaign templates to OCA automations: stored descriptions of an
automation (its filter, steps, messages, goal, A/B tests and sending windows) from which
new automations are made.

- **Save as template.** Any automation can be saved as a template, with a name, a
  description and a category (Leads, Contacts, Customers or Other). The template records
  the modules its content needs, for example the A/B test module when a step has an A/B
  test. The automation itself is not changed.
- **Start from a template.** _New_ on the automations offers a blank automation or the
  gallery of templates, grouped by category. Picking a template asks for a name and
  creates an automation in draft. Every email template, SMS template and server action
  of the new automation is a fresh copy, named after the automation, so two automations
  made from the same template never share a message. Activity types are shared.
- **Availability.** A template whose model does not exist in the database, or whose
  modules are not installed, is not offered in the gallery. The template list still
  shows it, greyed, with the reason.
- **Files.** A template can be downloaded as a JSON file and uploaded into another
  database.
- **Built-in templates.** Three examples come with the module, in English and Spanish:
  _New lead follow-up_ (leads: a welcome email in office hours, a text reminder, a higher
  priority for those who click, with a "won lead" goal), _Bring back quiet contacts_
  (contacts: an email with two subjects tested against each other, and a call for those
  who reply) and _Quotation follow-up_ (sent quotations: an email after two days and a
  call when there is no reply, with a "confirmed order" goal; it needs the Sales app).
  Built-in templates cannot be changed or deleted, but they can be archived or
  duplicated.
