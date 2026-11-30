ARG ODOO_COMMIT=1111111111111111111111111111111111111111
FROM ubuntu:24.04@sha256:eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee AS builder
ARG ODOO_COMMIT
RUN git fetch --depth 1 https://github.com/odoo/odoo "${ODOO_COMMIT}"
FROM ubuntu:24.04@sha256:eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee AS runtime
