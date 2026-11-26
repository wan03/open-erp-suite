# DGII's "Herramienta de Pre-Validación de Envío de Datos" (606/607/608/609/612/613), run headless.
# The tool is DGII's ("Todos los Derechos Reservados"): it is downloaded from dgii.gov.do at
# build time and checked against a known hash. It is never committed to this repository.
FROM ubuntu:22.04
RUN apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -qq -y --no-install-recommends \
      mono-complete libmono-microsoft-visualbasic10.0-cil xvfb xauth curl ca-certificates unzip msitools >/dev/null \
 && rm -rf /var/lib/apt/lists/*
ARG PREVALIDATOR_URL="https://dgii.gov.do/herramientas/formularios/pre-validacion/Documents/Pre_Validado.zip"
ARG PREVALIDATOR_SHA256="130affffbdb3f2f3a6e344564d47f88f1d7381436e7ed8c57cba299504a091e6"
RUN mkdir -p /opt/dgii /tmp/pv && cd /tmp/pv \
 && curl -fsSL -A "Mozilla/5.0" -o pv.zip "$PREVALIDATOR_URL" \
 && echo "$PREVALIDATOR_SHA256  pv.zip" | sha256sum -c - \
 && unzip -q pv.zip && cd /opt/dgii && msiextract /tmp/pv/*/Setup_Pre-validado.msi >/dev/null \
 && find /opt/dgii -name 'DGII.PreValidado.exe*' -exec mv {} /opt/dgii/ \; \
 && find /opt/dgii -name '*.dll' -exec mv {} /opt/dgii/ \; ; rm -rf /tmp/pv \
 && sed -i 's#<startup>#<runtime><assemblyBinding xmlns="urn:schemas-microsoft-com:asm.v1"><dependentAssembly><assemblyIdentity name="Microsoft.VisualBasic" publicKeyToken="b03f5f7f11d50a3a" culture="neutral"/><bindingRedirect oldVersion="0.0.0.0-10.0.0.0" newVersion="10.0.0.0"/></dependentAssembly></assemblyBinding></runtime><startup>#' /opt/dgii/DGII.PreValidado.exe.config
COPY Prevalidate.cs prevalidate /opt/dgii/
RUN cd /opt/dgii && mcs -nowarn:all -r:System.Windows.Forms.dll -out:Prevalidate.exe Prevalidate.cs \
 && cp DGII.PreValidado.exe.config Prevalidate.exe.config && chmod 755 prevalidate
ENTRYPOINT ["/opt/dgii/prevalidate"]
