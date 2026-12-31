import polib

from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import TranslationModuleReader

from . import import_fixtures as imp
from .common import F31_NAME, ImportCommon

MODULE = "l10n_do_ecf_receiver_import"


@tagged("post_install_l10n", "post_install", "-at_install")
class TestSpanish(ImportCommon):
    """Acceptance test 29 and the issue's rule: every user-visible string has
    its Spanish translation, with the texts table's wording."""

    def test_every_term_has_spanish(self):
        """Every term the module exports (fields, selections, views, menus,
        code messages) is translated in es.po."""
        po = polib.pofile(file_path(f"{MODULE}/i18n/es.po"))
        spanish = {entry.msgid: entry.msgstr for entry in po}
        sources = {
            source
            for module, _type, _name, _res_id, source, _value, _comments in (
                TranslationModuleReader(self.env.cr, modules=[MODULE])
            )
            if module == MODULE and source.strip()
        }
        self.assertGreater(len(sources), 100)
        # Other installed modules add fields to the models we inherit from (a
        # chatter's ratings, for example) and the export counts them as ours.
        # Our own terms are those of the template that ships with the module.
        template = polib.pofile(file_path(f"{MODULE}/i18n/{MODULE}.pot"))
        ours = {entry.msgid for entry in template}
        missing = sorted(source for source in ours if not spanish.get(source))
        self.assertEqual(missing, [], "template terms without a Spanish translation")
        foreign = {
            field.string
            for model in self.env.registry.values()
            for field in model._fields.values()
            if field._modules and MODULE not in field._modules
        }
        missing = sorted(
            source
            for source in sources - foreign
            if not spanish.get(source) and source not in ours
        )
        self.assertEqual(missing, [], "terms without a Spanish translation")

    def test_29_batch_and_banner_in_spanish(self):
        """Test 29: a reader in es_DO sees the texts table in Spanish."""
        self.luis.lang = "es_DO"
        unsafe = b'<!DOCTYPE ECF [<!ENTITY x "y">]><ECF>&x;</ECF>'
        nested = imp.make_zip([("interno.zip", imp.make_zip([("a.xml", b"<a/>")]))])
        action, _batch = self.upload([(F31_NAME, self.f31())])
        bill = self.bills_of(action)
        _action, batch = self.upload(
            [("entidad.xml", unsafe), ("lote.zip", nested), ("copia.xml", self.f31())]
        )
        # As Luis's session reads them: his user and his language.
        lines = self.lines(batch).with_user(self.luis).with_context(lang="es_DO")
        self.assertEqual(
            lines.mapped("reason_message"),
            [
                "El XML contiene una declaración DOCTYPE o entidades, que no se "
                "aceptan.",
                "No se abre un ZIP que está dentro de otro ZIP.",
                "Este e-CF ya se había recibido; no se creó otra factura.",
            ],
        )
        states = dict(lines._fields["state"]._description_selection(lines.env))
        self.assertEqual(states["queued"], "En cola")
        self.assertEqual(states["passed_on"], "Enviado a la importación estándar")
        self.assertEqual(states["failed"], "No se pudo crear la factura")
        banner = (
            bill.with_user(self.luis).with_context(lang="es_DO").l10n_do_ecf_imp_banner
        )
        self.assertIn(
            "Importado desde un archivo: no se envió acuse de recibo (ARECF) al "
            "proveedor.",
            banner,
        )

    def test_29b_menus_and_settings(self):
        """Menus, the channel column and the settings in Spanish."""
        env = self.env(context={"lang": "es_DO"})
        menu = env.ref(f"{MODULE}.menu_l10n_do_ecf_import_batch")
        self.assertEqual(menu.name, "Importaciones de e-CF")
        channels = dict(
            env["l10n_do_ecf.received"]
            ._fields["l10n_do_ecf_imp_channel"]
            ._description_selection(env)
        )
        self.assertEqual(
            list(channels.values()),
            [
                "Servicio de recepción",
                "Carga de archivo",
                "Correo",
                "Mensaje en la factura",
            ],
        )
        wizard = env["l10n_do_ecf.import.settings"].with_user(self.marta).create({})
        wizard = wizard.with_context(lang="es_DO")
        self.assertEqual(wizard.type32_info, "Aún no elegido")
        self.assertIn(
            "valor del módulo (Ley 32-23, art. 20)", wizard.dgii_rejected_info
        )
        labels = env["l10n_do_ecf.import.settings"].fields_get(["enabled", "type32"])
        self.assertEqual(
            labels["enabled"]["string"],
            "Importar e-CF de proveedores desde archivos y correo",
        )
        self.assertEqual(
            dict(labels["type32"]["selection"])["cost"], "Llevar el ITBIS al costo"
        )
