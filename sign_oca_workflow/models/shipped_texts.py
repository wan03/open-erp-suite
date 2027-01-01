# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Texts shipped as data, in Spanish (specs/sign_oca_workflow.md R36, R110).

They are the business's statements to its signers and are shipped in Spanish
whatever the installing user's language; the business reviews and edits them as
records (consent texts, certificate statements), with every version kept.
"""

# R36: the draft consent text. Placeholders of R32 are replaced at display time.
CONSENT_TITLE = "Acuerdo para firmar por medios electrónicos"
CONSENT_BODY = """<h4>Acuerdo para firmar por medios electrónicos</h4>
<p>{empresa} le pide firmar «{documento}» ({referencia}) en esta página.</p>
<p>Al marcar la casilla y continuar, usted declara y acepta lo siguiente:</p>
<ol>
<li>Usted es {firmante}, la persona a quien se dirigió esta solicitud, o actúa con su
autorización.</li>
<li>Acepta firmar este documento por medios electrónicos y que la firma que dibuje,
escriba o cargue en esta página, junto con este registro, lo identifique como
firmante.</li>
<li>Acepta recibir por correo electrónico el documento firmado y el certificado que
describe cómo se firmó.</li>
<li>Sabe que {empresa} guardará un registro del proceso: fechas y horas,
{datos_tecnicos}, el medio por el que recibió el código de verificación, si se usó, y
las huellas digitales del documento antes y después de cada firma. {empresa} usará
ese registro para mostrar cómo y cuándo se firmó el documento y lo conservará
{conservacion}.</li>
<li>El documento firmado y un certificado con ese registro se enviarán a todos los
firmantes de esta solicitud.</li>
<li>Puede rechazar la firma desde esta página e indicar el motivo. Si prefiere no
firmar por medios electrónicos, no continúe y comuníquese con {empresa} en
{correo_empresa}.</li>
</ol>
<p>Responsable de los datos: {empresa}, {direccion_empresa}, {correo_empresa}. Puede
pedir acceso a sus datos, su corrección o su eliminación escribiendo a esa dirección;
los datos que la ley obligue a conservar se conservarán durante ese plazo.</p>"""

# R110: the certificate statement, active at installation (open question Q3).
STATEMENT_BODY = """<p>Este certificado describe cómo se firmó el documento indicado.
Cada firmante abrió un enlace personal enviado a su correo electrónico, aceptó el texto
de consentimiento indicado, verificó un código de un solo uso cuando así se indica, y
firmó con una imagen dibujada, escrita o cargada. No se usó un certificado de firma
digital emitido por una entidad de certificación autorizada por el INDOTEL. Las
huellas SHA-256 permiten comprobar que el documento no cambió después de
firmarse.</p>
<p>Referencias: Ley 126-02, artículos 9 y 10 (valor probatorio de los documentos
digitales); Decreto 335-03, artículo 1, numeral 17 (firma electrónica); Resolución
067-2025 del INDOTEL, artículo 8 (firma electrónica simple).</p>
<p>Este certificado no es una opinión legal.</p>"""
