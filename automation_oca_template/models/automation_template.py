# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import base64
import copy
import json
import uuid

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.translate import code_translations

from .automation_configuration import GRANTED, TRUSTED_CONTENT, XMLID_AS_SUPERUSER
from .builtin_content import BUILTIN_CONTENTS, MODULE, plain

# R75: the file of a downloaded template.
FILE_FORMAT = "automation_template"
FILE_VERSION = 1
CATEGORIES = [
    ("leads", "Leads"),
    ("contacts", "Contacts"),
    ("customers", "Customers"),
    ("other", "Other"),
]
# R73: the records a content describes, and the step (or A/B version) keys
# that point at them. Each gets a new copy per automation.
COPIED_RECORDS = (
    ("mail_templates", "mail_template_id"),
    ("sms_templates", "sms_template_id"),
    ("server_actions", "server_action_id"),
)
# The translated values of those records (a dict per language in the export).
TRANSLATED_VALUES = {
    "mail_templates": ("name", "subject", "body_html"),
    "sms_templates": ("name", "body"),
    "server_actions": ("name",),
}
# Step texts of a built-in template, given in the user's language.
TRANSLATED_STEP_VALUES = ("name", "activity_summary")
# Context key that lets the module's data write the built-in templates.
BUILTIN_LOAD = "automation_template_builtin_load"


class AutomationTemplate(models.Model):
    _name = "automation.template"
    _description = "Automation Campaign Template"
    _order = "category, is_builtin desc, name, id"

    name = fields.Char(required=True, translate=True)
    description = fields.Text(translate=True)
    category = fields.Selection(CATEGORIES, required=True, default="other")
    model = fields.Char(
        string="Target Model",
        required=True,
        help="Technical name of the model the automations made from this template "
        "run on.",
    )
    model_name = fields.Char(string="Runs On", compute="_compute_model_name")
    module_names = fields.Char(
        string="Needed Modules",
        help="Technical names of the modules the content needs, separated by commas.",
    )
    content = fields.Json(
        help="The automation, as the JSON export of automation_oca with the "
        "settings of the installed modules."
    )
    step_count = fields.Integer(string="Steps", compute="_compute_step_count")
    is_builtin = fields.Boolean(
        string="Built-in",
        readonly=True,
        copy=False,
        help="Shipped with the module: it cannot be changed or deleted, but it can "
        "be archived or duplicated.",
    )
    company_id = fields.Many2one("res.company")
    active = fields.Boolean(default=True)
    available = fields.Boolean(
        compute="_compute_available",
        search="_search_available",
        help="Offered in the gallery: its model exists and the modules it needs are "
        "installed.",
    )
    unavailable_reason = fields.Char(
        string="Why Not Offered", compute="_compute_available"
    )

    # ------------------------------------------------------------
    # Computes (R70, R71)
    # ------------------------------------------------------------

    def _get_module_list(self):
        self.ensure_one()
        names = [name.strip() for name in (self.module_names or "").split(",")]
        return list(dict.fromkeys(name for name in names if name))

    @api.depends("model")
    def _compute_model_name(self):
        for template in self:
            model = template.model and self.env["ir.model"]._get(template.model)
            template.model_name = model.name if model else template.model

    @api.depends("content")
    def _compute_step_count(self):
        def count(steps):
            return sum(1 + count(step.get("steps") or []) for step in steps)

        for template in self:
            template.step_count = count((template.content or {}).get("steps") or [])

    @api.depends("model", "module_names")
    def _compute_available(self):
        wanted = set()
        for template in self:
            wanted.update(template._get_module_list())
        installed = set(
            self.env["ir.module.module"]
            .sudo()
            .search([("name", "in", list(wanted)), ("state", "=", "installed")])
            .mapped("name")
        )
        for template in self:
            reasons = []
            missing = [m for m in template._get_module_list() if m not in installed]
            if missing:
                reasons.append(
                    self.env._(
                        "It needs modules that are not installed: %(modules)s.",
                        modules=", ".join(missing),
                    )
                )
            if not template.model or template.model not in self.env:
                reasons.append(
                    self.env._(
                        "Its model %(model)s does not exist in this database.",
                        model=template.model or "-",
                    )
                )
            template.available = not reasons
            template.unavailable_reason = " ".join(reasons)

    def _search_available(self, operator, value):
        if operator in ("=", "!="):
            values, positive = {bool(value)}, operator == "="
        elif operator in ("in", "not in"):
            values, positive = {bool(item) for item in value}, operator == "in"
        else:
            return NotImplemented
        # Campaign templates are few, and availability is not stored.
        templates = self.with_context(active_test=False).search([])  # pylint: disable=no-search-all
        ids = [t.id for t in templates if t.available in values]
        return [("id", "in" if positive else "not in", ids)]

    # ------------------------------------------------------------
    # Built-in templates (R74)
    # ------------------------------------------------------------

    def _check_builtin_edit(self, vals=None):
        # Only as superuser, as module data is loaded: a client chooses the
        # context of its calls.
        context = self.env.context
        if self.env.su and (context.get(BUILTIN_LOAD) or context.get("install_mode")):
            return
        if vals is not None and vals.get("is_builtin"):
            raise UserError(
                self.env._("Only the module's own data can make a built-in template.")
            )
        builtin = self.filtered("is_builtin")
        if builtin:
            raise UserError(
                self.env._(
                    "The built-in template %(name)s cannot be changed or deleted. "
                    "Duplicate it to make a version of your own, or archive it.",
                    name=builtin[0].name,
                )
            )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self.browse()._check_builtin_edit(vals)
        return super().create(vals_list)

    def write(self, vals):
        if set(vals) - {"active"}:
            self._check_builtin_edit(vals)
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_builtin(self):
        self._check_builtin_edit()

    def copy_data(self, default=None):
        vals_list = super().copy_data(default=default)
        if "name" not in (default or {}):
            for template, vals in zip(self, vals_list, strict=True):
                vals["name"] = self.env._("%(name)s (copy)", name=template.name)
        return vals_list

    @api.model
    def _load_builtin_contents(self):
        """R74: give the built-in templates of the module's data their content
        (called once, at installation)."""
        for xmlid, content in BUILTIN_CONTENTS.items():
            template = self.env.ref(xmlid, raise_if_not_found=False)
            if template:
                template.with_context(**{BUILTIN_LOAD: True}).write(
                    {"content": plain(content)}
                )

    @api.model
    def _translate_builtin_text(self, text, lang):
        """The module's own translation of a text of a built-in template."""
        if not isinstance(text, str) or not text or not lang or lang == "en_US":
            return text
        return code_translations.get_python_translations(MODULE, lang).get(text, text)

    # ------------------------------------------------------------
    # Content
    # ------------------------------------------------------------

    @api.model
    def _iter_steps(self, steps):
        for step in steps or []:
            yield step
            yield from self._iter_steps(step.get("steps"))

    @api.model
    def _iter_references(self, content):
        """Every place of the content's steps that points at a record that is
        copied for each automation (R73): (holder, key in the holder, kind)."""
        for step in self._iter_steps(content.get("steps")):
            holders = [step, *((step.get("ab_test") or {}).get("variants") or [])]
            for holder in holders:
                for kind, key in COPIED_RECORDS:
                    if holder.get(key):
                        yield holder, key, kind

    def _get_full_content(self):
        """The content, complete: a record a step points at but the content
        does not describe is described from the database, and the messages of
        a built-in template have their texts in every installed language."""
        self.ensure_one()
        content = copy.deepcopy(self.content or {})
        Step = self.env["automation.configuration.step"].with_context(
            **{XMLID_AS_SUPERUSER: GRANTED}
        )
        exporters = {
            "mail_templates": Step._export_mail_template_values,
            "sms_templates": Step._export_sms_template_values,
            "server_actions": Step._export_server_action_values,
        }
        for holder, key, kind in list(self._iter_references(content)):
            described = content.setdefault(kind, {})
            xmlid = holder[key]
            if xmlid not in described:
                record = self.env.ref(xmlid, raise_if_not_found=False)
                if record:
                    described[xmlid] = exporters[kind](record)
        if self.is_builtin:
            langs = [code for code, _name in self.env["res.lang"].get_installed()]
            for kind, keys in TRANSLATED_VALUES.items():
                for values in (content.get(kind) or {}).values():
                    for key in keys:
                        texts = values.get(key)
                        if isinstance(texts, dict) and texts.get("en_US"):
                            for lang in langs:
                                texts.setdefault(
                                    lang,
                                    self._translate_builtin_text(texts["en_US"], lang),
                                )
        return content

    def _prepare_content_for_use(self, name):
        """R73: the content for a new automation named ``name``, where every
        mail template, SMS template and server action has a new external id,
        so that it is created again, and the name "<name> (<automation>)"."""
        self.ensure_one()
        content = self._get_full_content()
        content["name"] = name
        content.pop("id", None)
        new_ids = {}
        for kind, _key in COPIED_RECORDS:
            renamed = {}
            for xmlid, values in (content.get(kind) or {}).items():
                new_xmlid = f"__export__.automation_template_{uuid.uuid4().hex}"
                new_ids[(kind, xmlid)] = new_xmlid
                values = dict(values)
                names = values.get("name")
                if isinstance(names, dict):
                    values["name"] = {
                        lang: f"{text} ({name})" for lang, text in names.items()
                    }
                renamed[new_xmlid] = values
            content[kind] = renamed
        for holder, key, kind in list(self._iter_references(content)):
            # A record the content cannot describe is left out: the step
            # shows that it has none, as an import without it would.
            holder[key] = new_ids.get((kind, holder[key]), False)
        # automation_oca requires an author on every step, and its import
        # takes the one of the file: a step without one, or with one this
        # database does not have, gets the current user (our design).
        author = False
        for step in self._iter_steps(content.get("steps")):
            xmlid = step.get("mail_author_id")
            if not xmlid or not self.env.ref(xmlid, raise_if_not_found=False):
                author = author or self.env["automation.configuration"].with_context(
                    **{XMLID_AS_SUPERUSER: GRANTED}
                )._get_external_xmlid(self.env.user.partner_id)
                step["mail_author_id"] = author
        if self.is_builtin:
            lang = self.env.lang or "en_US"
            for step in self._iter_steps(content.get("steps")):
                for key in TRANSLATED_STEP_VALUES:
                    step[key] = self._translate_builtin_text(step.get(key), lang)
        return content

    def _create_automation(self, name):
        """R73: a new automation in draft made from the template."""
        self.ensure_one()
        self.env["automation.configuration"].check_access("create")
        if not self.available:
            raise UserError(self.unavailable_reason)
        content = self._prepare_content_for_use(name)
        context = {XMLID_AS_SUPERUSER: GRANTED}
        if self._is_unchanged_builtin():
            context[TRUSTED_CONTENT] = GRANTED
        automation = (
            self.env["automation.configuration"]
            .with_context(**context)
            ._create_document_from_data(content)
            .with_env(self.env)
        )
        if self.company_id:
            automation.company_id = self.company_id
        return automation

    def _is_unchanged_builtin(self):
        """A built-in template whose content is still the module's own."""
        self.ensure_one()
        if not self.is_builtin:
            return False
        xmlid = self.get_external_id().get(self.id)
        shipped = BUILTIN_CONTENTS.get(xmlid)
        return shipped is not None and self.content == plain(shipped)

    # ------------------------------------------------------------
    # Files (R75)
    # ------------------------------------------------------------

    def _get_file_data(self):
        self.ensure_one()
        return {
            "format": FILE_FORMAT,
            "version": FILE_VERSION,
            "name": self.name,
            "description": self.description or "",
            "category": self.category,
            "model": self.model,
            "modules": self._get_module_list(),
            "content": self._get_full_content(),
        }

    @api.model
    def _create_from_file_data(self, data):
        if (
            not isinstance(data, dict)
            or data.get("format") != FILE_FORMAT
            or data.get("version") != FILE_VERSION
        ):
            raise UserError(
                self.env._(
                    "This file is not a campaign template this database can read: "
                    'it needs "format" "%(format)s" and "version" %(version)s.',
                    format=FILE_FORMAT,
                    version=FILE_VERSION,
                )
            )
        content = data.get("content")
        if not isinstance(content, dict) or not data.get("model"):
            raise UserError(
                self.env._("The campaign template file has no model or no content.")
            )
        categories = dict(CATEGORIES)
        modules = data.get("modules") or []
        if isinstance(modules, str):
            modules = modules.split(",")
        return self.create(
            {
                "name": data.get("name") or content.get("name") or data["model"],
                "description": data.get("description") or False,
                "category": data.get("category")
                if data.get("category") in categories
                else "other",
                "model": data["model"],
                "module_names": ",".join(str(module) for module in modules),
                "content": content,
            }
        )

    @api.model
    def _create_from_file(self, b64_data):
        try:
            data = json.loads(base64.b64decode(b64_data))
        except ValueError as error:
            raise UserError(
                self.env._("The campaign template file is not a JSON file.")
            ) from error
        return self._create_from_file_data(data)

    # ------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------

    def action_use_template(self):
        """R73: ask for the new automation's name."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Start from a template"),
            "res_model": "automation.template.use",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_template_id": self.id,
                "default_name": self.name,
            },
        }

    def action_download(self):
        """R75: the template as a JSON file."""
        self.ensure_one()
        data = self._get_file_data()
        wizard = self.env["automation.template.file"].create(
            {
                "template_id": self.id,
                "file_name": f"automation_template_{self.name}.json",
                "file_content": base64.b64encode(
                    json.dumps(data, indent=2).encode()
                ).decode(),
            }
        )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Download the template"),
            "res_model": "automation.template.file",
            "res_id": wizard.id,
            "view_mode": "form",
            "views": [
                (
                    self.env.ref(
                        "automation_oca_template.automation_template_file_download_form"
                    ).id,
                    "form",
                )
            ],
            "target": "new",
        }
