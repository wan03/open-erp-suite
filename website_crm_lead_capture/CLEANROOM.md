# Clean-room record: website_crm_lead_capture

- Spec: specs/website_storefront.md @ e3d77049d59374102eeb28ac2516d70a984edfa5 (section
  B.4, R70–R84, and acceptance tests 44–55)
- Spec sources: specs/\_sources/website_storefront.md @
  e3d77049d59374102eeb28ac2516d70a984edfa5 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 95ff0fb5-312a-4ded-a525-6e0010d029af, 2026-11-30
- Implementation session(s): cbe5f7f7-47bb-45a1-b02a-09528e02c4ab, 2026-11-30
- Reused code: none copied. The module extends Odoo Community 19.0 (LGPL-3) by
  inheritance: the website form controller of `website` and `website_crm`
  (`extract_data`, `insert_record`), `ir.http._dispatch`, `ir.qweb._get_template`,
  `ir.qweb.field.html.value_to_html`, `website._get_website_form_signature_fields`,
  `crm.lead._merge_get_fields_specific`, and the form interaction and form options of
  the website builder (`Form.send`, the `create_lead` entry of
  `website.form_editor_actions`, the `website.s_website_form_form_action_fields_option`
  template). The honeypot is added to forms where and how Community adds its form
  signature (`website/models/ir_qweb.py`, `website/models/ir_qweb_fields.py`), written
  anew.
- Licence: LGPL-3. Dependencies `website_crm` and `mass_mailing` are Odoo Community,
  LGPL-3.
- Encountered forbidden material: none
