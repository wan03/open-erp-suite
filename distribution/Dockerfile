# The open-erp-suite image (specs/distribution.md section 3).
#
# Build from the repository root:
#   docker build -f distribution/Dockerfile --build-arg SUITE_COMMIT="$(git rev-parse HEAD)" .
#
# The runtime package list, the wkhtmltopdf build and its sha1 values, and the
# PostgreSQL key fingerprint are those that specs/distribution.md R31 gives, taken there
# from Odoo's official 19.0 Dockerfile (odoo/docker, LGPL-3). See CLEANROOM.md.

# R1: the one place where the Odoo Community commit (branch 19.0) is set.
# TODO(maintainer, open question Q1 of issue #76): pin a 19.0 commit of https://github.com/odoo/odoo here and
# run scripts/lock. This session had no access to GitHub, so the commit is not set yet
# and scripts/check-distribution fails on purpose until it is.
ARG ODOO_COMMIT=44fc5931cb35c33cf742e212345df74c5734a528

# --------------------------------------------------------------------------- builder
# R13: TODO(maintainer, open question Q2 of issue #76) pin ubuntu:24.04 by digest (Renovate's pinDigests does it).
FROM ubuntu:24.04@sha256:562111b88caa79c71391c0c4d3c2114a7d5c35915c20561fd893cb1e07929e6b AS builder
ARG ODOO_COMMIT
ARG SUITE_COMMIT=unknown
ARG RTLCSS_VERSION=4.4.0
ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

# R30: compilers and headers live only in this stage.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        ca-certificates \
        git \
        libjpeg-dev \
        libldap2-dev \
        libpq-dev \
        libsasl2-dev \
        libxml2-dev \
        libxslt1-dev \
        nodejs \
        npm \
        python3.12-dev \
        python3.12-venv \
        zlib1g-dev \
    && rm -rf /var/lib/apt/lists/*

# R1: fetch that commit alone and check it.
RUN git init -q /opt/odoo \
    && git -C /opt/odoo fetch -q --depth 1 https://github.com/odoo/odoo "${ODOO_COMMIT}" \
    && git -C /opt/odoo checkout -q FETCH_HEAD \
    && test "$(git -C /opt/odoo rev-parse HEAD)" = "${ODOO_COMMIT}" \
    || { echo "ODOO_COMMIT ${ODOO_COMMIT} could not be fetched or does not match" >&2; exit 1; }

COPY distribution/ /opt/suite/distribution/
COPY scripts/suitectl/ /opt/suite/scripts/suitectl/
COPY scripts/check-profiles /opt/suite/scripts/check-profiles

# R6: the committed copy of Odoo's requirements is from the same commit.
RUN tail -n +2 /opt/suite/distribution/odoo-requirements.txt \
        | cmp - /opt/odoo/requirements.txt \
    || { echo "distribution/odoo-requirements.txt is not from ODOO_COMMIT; run scripts/lock" >&2; exit 1; }

# R7: the lock with hashes and no dependency resolution, then Odoo editable, then
# the unreleased pins as wheels, then pip check.
RUN python3.12 -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
RUN pip install --require-hashes --no-deps -r /opt/suite/distribution/requirements.txt \
    && pip install --no-deps -e /opt/odoo
RUN sed -e '/^[[:space:]]*#/d' -e '/^[[:space:]]*$/d' \
        /opt/suite/distribution/requirements-unreleased.txt > /tmp/unreleased.txt \
    && if [ -s /tmp/unreleased.txt ]; then \
        pip wheel --no-deps --wheel-dir /tmp/unreleased-wheels -r /tmp/unreleased.txt \
        && pip install --no-deps /tmp/unreleased-wheels/*.whl; \
    fi \
    && rm -rf /tmp/unreleased.txt /tmp/unreleased-wheels \
    && pip check

# R11: the suite modules of this commit (the catalogue's source = "suite").
COPY . /tmp/src
RUN python3.12 -c "import shutil, tomllib; \
mods = tomllib.load(open('/opt/suite/distribution/modules.toml', 'rb'))['module']; \
[shutil.copytree('/tmp/src/' + n, '/opt/suite/addons/' + n, \
  ignore=shutil.ignore_patterns('__pycache__', '*.pyc')) \
 for n, e in sorted(mods.items()) if e['source'] == 'suite']" \
    && rm -rf /tmp/src

# rtlcss for right-to-left languages (R31), at a pinned version.
RUN npm install --prefix /opt/rtlcss --no-audit --no-fund "rtlcss@${RTLCSS_VERSION}"

# R14, R20, R33, R35: pins.json and LICENSES.json, and the catalogue checks; then the
# profile checks of specs/oca-replacements.md R12 and R13.
RUN PYTHONPATH=/opt/suite/scripts python -m suitectl build-metadata \
        --odoo-commit "${ODOO_COMMIT}" --suite-commit "${SUITE_COMMIT}" \
    && python /opt/suite/scripts/check-profiles

# --------------------------------------------------------------------------- runtime
# R13: TODO(maintainer, open question Q2 of issue #76) pin ubuntu:24.04 by digest (same digest as above).
FROM ubuntu:24.04@sha256:562111b88caa79c71391c0c4d3c2114a7d5c35915c20561fd893cb1e07929e6b AS runtime
ARG SUITE_COMMIT=unknown
ARG TARGETARCH=amd64
ARG WKHTMLTOPDF_VERSION=0.12.6.1-3
# R31: the sha1 values are those of Odoo's official 19.0 Dockerfile.
ARG WKHTMLTOPDF_SHA1_AMD64=967390a759707337b46d1c02452e2bb6b2dc6d59
ARG WKHTMLTOPDF_SHA1_ARM64=90f6e69896d51ef77339d3f3a20f8582bdf496cc
# TODO(maintainer, open question Q3 of issue #76): the sha256 of each .deb. This session could not
# download them; the build fails until they are filled in.
ARG WKHTMLTOPDF_SHA256_AMD64=4f723b2691ad8638a9df960e0421d346d7315083e3583a334f33362280ddba15
ARG WKHTMLTOPDF_SHA256_ARM64=2095f20256661ebf0983b9311168596c9d012666e21a94bc24f304db6ac69ec5
ARG PG_REPO_KEY=B97B0AFCAA1A47F044F244A07FCC7D46ACCC4CF8
ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    PATH=/opt/venv/bin:$PATH \
    PIP_DISABLE_PIP_VERSION_CHECK=1

LABEL org.opencontainers.image.title="open-erp-suite" \
      org.opencontainers.image.source="https://github.com/wan03/open-erp-suite" \
      org.opencontainers.image.licenses="LGPL-3.0-only AND AGPL-3.0-only" \
      org.opencontainers.image.revision="${SUITE_COMMIT}"

# R31: runtime libraries, fonts, less, tini; no compilers.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
        dirmngr \
        fonts-dejavu-core \
        fonts-font-awesome \
        fonts-inconsolata \
        fonts-noto-cjk \
        fonts-roboto-unhinted \
        git \
        gnupg \
        gsfonts \
        libjpeg8 \
        libldap2 \
        libpq5 \
        libsasl2-2 \
        libxml2 \
        libxslt1.1 \
        node-less \
        nodejs \
        python3.12 \
        tini \
        zlib1g \
    && rm -rf /var/lib/apt/lists/*

# R31: wkhtmltopdf 0.12.6.1 with patched qt, checked by sha1 and sha256.
RUN set -eu; \
    case "${TARGETARCH}" in \
        amd64) sha1="${WKHTMLTOPDF_SHA1_AMD64}"; sha256="${WKHTMLTOPDF_SHA256_AMD64}" ;; \
        arm64) sha1="${WKHTMLTOPDF_SHA1_ARM64}"; sha256="${WKHTMLTOPDF_SHA256_ARM64}" ;; \
        *) echo "unsupported architecture ${TARGETARCH}" >&2; exit 1 ;; \
    esac; \
    if [ -z "${sha256}" ]; then \
        echo "WKHTMLTOPDF_SHA256_$(echo "${TARGETARCH}" | tr a-z A-Z) is not set (R31)" >&2; exit 1; \
    fi; \
    curl -fsSL -o /tmp/wkhtmltox.deb \
        "https://github.com/wkhtmltopdf/packaging/releases/download/${WKHTMLTOPDF_VERSION}/wkhtmltox_${WKHTMLTOPDF_VERSION}.jammy_${TARGETARCH}.deb"; \
    echo "${sha1}  /tmp/wkhtmltox.deb" | sha1sum -c -; \
    echo "${sha256}  /tmp/wkhtmltox.deb" | sha256sum -c -; \
    apt-get update; \
    apt-get install -y --no-install-recommends /tmp/wkhtmltox.deb; \
    rm -rf /var/lib/apt/lists/* /tmp/wkhtmltox.deb

# R31: postgresql-client-17 from the PostgreSQL project's repository, its key
# checked by fingerprint.
RUN set -eu; \
    export GNUPGHOME="$(mktemp -d)"; \
    gpg --batch --keyserver keyserver.ubuntu.com --recv-keys "${PG_REPO_KEY}"; \
    gpg --batch --with-colons --fingerprint "${PG_REPO_KEY}" | grep -q "^fpr:::::::::${PG_REPO_KEY}:"; \
    install -d -m 0755 /etc/apt/keyrings; \
    gpg --batch --export "${PG_REPO_KEY}" > /etc/apt/keyrings/pgdg.gpg; \
    rm -rf "${GNUPGHOME}"; \
    echo "deb [signed-by=/etc/apt/keyrings/pgdg.gpg] https://apt.postgresql.org/pub/repos/apt noble-pgdg main" \
        > /etc/apt/sources.list.d/pgdg.list; \
    apt-get update; \
    apt-get install -y --no-install-recommends postgresql-client-17; \
    rm -rf /var/lib/apt/lists/*

# R32: user odoo, uid and gid 1001.
RUN groupadd --gid 1001 odoo \
    && useradd --uid 1001 --gid 1001 --home-dir /var/lib/odoo --no-create-home \
        --shell /usr/sbin/nologin odoo \
    && install -d -o odoo -g odoo -m 0750 /var/lib/odoo /etc/suite /backups

COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /opt/odoo /opt/odoo
COPY --from=builder /opt/suite /opt/suite
COPY --from=builder /opt/rtlcss /opt/rtlcss

# R40: the operator command. PYTHONPATH rather than `cd`, so that relative paths
# given to suitectl keep their meaning.
RUN ln -s /opt/rtlcss/node_modules/.bin/rtlcss /usr/local/bin/rtlcss \
    && printf '%s\n' '#!/bin/sh' \
        'PYTHONPATH=/opt/suite/scripts${PYTHONPATH:+:$PYTHONPATH}' \
        'export PYTHONPATH' \
        'exec /opt/venv/bin/python -m suitectl "$@"' \
        > /usr/local/bin/suitectl \
    && chmod 0755 /usr/local/bin/suitectl \
    && git config --system --add safe.directory /opt/odoo

USER odoo
WORKDIR /var/lib/odoo
VOLUME ["/var/lib/odoo"]
EXPOSE 8069 8072
ENTRYPOINT ["tini", "--", "suitectl"]
CMD ["serve"]
