Glue between `mail_gateway_whatsapp_document` and Odoo's CRM, Sales and Invoicing:

- a **WhatsApp** button on leads and opportunities, quotations and sales orders, and
  customer invoices and credit notes;
- sending from a lead without contact creates the contact from the lead first (Odoo's
  own contact creation), so the template can use its name;
- optionally, a sales team per WhatsApp gateway: with the route _Create or continue a
  lead_, a message from a new conversation goes to the open lead of its contact, or
  creates a lead with the medium _WhatsApp_;
- the `/ventas` command, which links a WhatsApp conversation to a lead;
- demo templates (in draft) for leads, quotations and invoices; quotation and invoice
  templates can include the link to the document on the customer portal.
