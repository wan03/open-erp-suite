---
module: distribution
status: ready
spec_session: 05c659cf-3615-4f64-abf6-4a9117a3404d
date: 2026-11-30
---

# The open-erp-suite distribution: pins, profiles, image, operations and CI

## Purpose

This spec turns the repository into something a person can install. It covers how the
suite is put together and run. It does not add business features. Three layers make up
the suite: stock Odoo Community 19.0, a pinned set of OCA modules, and our own modules.
The spec defines how each layer is pinned and updated. It defines named **profiles**,
which are sets of modules to install. It defines one container image, a `docker compose`
deployment with PostgreSQL and a TLS reverse proxy, and the operator's commands to
install, upgrade, back up, restore and check an instance. It also defines the CI job
that proves every profile installs and upgrades cleanly, and the self-hoster's guide.

Three groups use it. A **self-hoster** runs the suite for one company on one Ubuntu
server, following `distribution/README.md`. The **maintainer** reviews pin updates that
Renovate proposes. **Implementers** of other specs add their modules to the catalogue
and to profiles. The OCA-replacements survey, a separate spec issue, fills the profiles
with OCA modules.

"(our design)" marks behaviour that no source prescribes and that this spec chose. Facts
about Odoo Community come from its 19.0 source. Facts about the official image come from
`odoo/docker`. Facts about the tools come from their published documentation. Every
source is listed in `specs/_sources/distribution.md`.

### Terms used in this spec

| Term           | Meaning                                                                                                                                                                                    |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Suite image    | The one container image built from `distribution/Dockerfile`. It holds Odoo Community, every catalogue module and the operator commands.                                                   |
| Instance       | One running deployment: one `docker compose` project with its database, filestore and backups. An instance serves one Odoo database (R64).                                                 |
| Catalogue      | `distribution/modules.toml`: every addon the suite ships beyond Community's own addons, with where it comes from and its licence. Community addons named in profiles are listed there too. |
| Profile        | One file `distribution/profiles/<name>.toml`: a named set of modules to install, plus the other profiles it requires.                                                                      |
| Lock           | `distribution/requirements.txt`: every Python distribution installed into the image's virtualenv apart from `odoo` itself, with an exact version and sha256 hashes.                        |
| Unreleased pin | One line of `distribution/requirements-unreleased.txt`: an OCA addon that has no 19.0 release yet, pinned to one full commit.                                                              |
| Pin change     | A commit that changes the Odoo commit, the lock, an unreleased pin, a base image digest, a catalogue or profile file, or the code of one of our modules.                                   |
| `suitectl`     | The operator command in the suite image (R40). Every operation in this spec is a subcommand of it.                                                                                         |
| Suite module   | A module of this repository (today `l10n_do_ecf`, `l10n_do_ecf_receiver`, `l10n_do_dgii_formats`, `automation_oca_mass_mailing`).                                                          |

### Files this spec creates

All paths are relative to the repository root (our design).

| Path                                       | What it is                                                                                                    |
| ------------------------------------------ | ------------------------------------------------------------------------------------------------------------- |
| `distribution/README.md`                   | The self-hoster's guide (section 7).                                                                          |
| `distribution/CLEANROOM.md`                | Provenance record, as for modules (R111).                                                                     |
| `distribution/modules.toml`                | The catalogue (R20).                                                                                          |
| `distribution/profiles/*.toml`             | One file per profile (R21).                                                                                   |
| `distribution/requirements.in`             | Input of the lock, generated from the catalogue (R4).                                                         |
| `distribution/requirements.txt`            | The lock (R5).                                                                                                |
| `distribution/requirements-unreleased.txt` | Unreleased pins (R8).                                                                                         |
| `distribution/Dockerfile`                  | The suite image (section 3).                                                                                  |
| `distribution/compose.yaml`                | The deployment (section 4).                                                                                   |
| `distribution/Caddyfile`                   | Reverse proxy configuration (R55).                                                                            |
| `distribution/db-init/10-suite-role.sh`    | Creates the non-superuser database role on first start (R52).                                                 |
| `distribution/.env.example`                | Every setting of section 3.4 with its default and a comment.                                                  |
| `scripts/suitectl/`                        | The operator command, a Python 3.12 package using only the standard library and the image's virtualenv (R40). |
| `scripts/lock`                             | Regenerates `requirements.in` and the lock (R4, R5).                                                          |
| `scripts/check-distribution`               | Static checks run by CI and by pre-commit (R100).                                                             |
| `scripts/smoke-test`                       | The smoke test of R104.                                                                                       |
| `scripts/tests/`                           | pytest tests of `suitectl`, `lock` and `check-distribution` logic (R110).                                     |
| `.github/workflows/distribution.yml`       | The CI workflow (section 6).                                                                                  |
| `renovate.json`                            | Extended as in R12 (existing file).                                                                           |

---

## Behaviour

### 1. Pinning

#### 1.1 Comparison of the options (informative)

The issue asks to compare three ways of pinning OCA code. The comparison below is ours.
The facts come from the tools' documentation, as listed in the sources file.

| Criterion                          | (a) git-aggregator, `repos.yaml` with exact commits                               | (b) released `odoo-addon-*` wheels from PyPI, one hash-checked lock                                 | (c) one `requirements.txt` per profile                                                                    |
| ---------------------------------- | --------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| Unit of pinning                    | A whole OCA repository at one commit. Every addon in it lands on the addons path. | One addon at one released version.                                                                  | As (b), but once for each profile.                                                                        |
| Dependencies between addons        | Manual. You must list every repository that a dependency lives in.                | Resolved from the wheels' metadata (`odoo-addon-date_range==19.0.*` and so on).                     | As (b), once for each profile.                                                                            |
| External Python dependencies       | Not handled. They need a separate file.                                           | Resolved and locked with the addons.                                                                | As (b).                                                                                                   |
| Integrity                          | A git commit SHA.                                                                 | sha256 of every file, checked by pip (`--require-hashes`).                                          | As (b).                                                                                                   |
| Unreleased code (open PRs)         | Native: you merge `refs/pull/N/head` into the branch.                             | Not native. A git URL at a commit works, but pip cannot hash-check it.                              | As (b).                                                                                                   |
| Combining profiles in one database | Fine. Everything is on one addons path.                                           | Fine. There is one consistent set.                                                                  | **Unsafe.** Two profiles can pin different versions of a shared addon, and one database cannot hold both. |
| Renovate support                   | No manager. It would need a custom regex manager per repository.                  | Native: the `pip-compile` manager, with lock file maintenance.                                      | Native, but N lock files to keep consistent.                                                              |
| Licence of the tool                | AGPL-3 (git-aggregator).                                                          | pip-tools or uv (BSD-3 / MIT, Apache-2.0).                                                          | Same as (b).                                                                                              |
| Matches OCA's own practice         | Used by some integrators.                                                         | OCA's bots publish every merged 19.0 addon to PyPI. OCA CI installs addons as Python distributions. | No.                                                                                                       |

**Decision (our design):** option (b), one lock for all profiles. Released OCA addons
come only from PyPI wheels. Unreleased addons are the exception of R8, built from a full
commit. Option (c) is rejected because profiles must combine (R24). Option (a) is
rejected for released code because it pins whole repositories, has no Python dependency
resolution and no file hashes.

#### 1.2 Requirements

- **R1. Odoo Community commit.** Odoo Community MUST be pinned to one full 40-hex commit
  of branch `19.0` of `https://github.com/odoo/odoo`. The commit is set in exactly one
  place, the line `ARG ODOO_COMMIT=<sha>` of `distribution/Dockerfile`. The build
  fetches that commit alone (shallow fetch by SHA) and checks that `git rev-parse HEAD`
  equals it. If they differ, the build MUST fail.
- **R2. No Enterprise, no other Odoo source.** The image MUST NOT contain code from any
  source other than: the pinned Odoo Community commit, wheels named in the lock,
  unreleased pins, suite modules, and the system packages of R31.
  `scripts/check-distribution` MUST fail if any file of `distribution/` names a URL
  containing `odoo/enterprise` or a host other than those in the allow-list of R100.
- **R3. Released OCA addons come from PyPI.** An addon whose catalogue `source` is `oca`
  MUST be installed from its `odoo-addon-<name>` wheel on PyPI, at the version in the
  lock. Installing it from a git clone, the OCA wheelhouse or a copy in this repository
  is not allowed. Note: OCA's wheels name their dependencies with underscores
  (`odoo-addon-date_range`), and PyPI normalises them. The lock uses PyPI's normalised
  form.
- **R4. Lock input.** `distribution/requirements.in` MUST be generated by `scripts/lock`
  from the catalogue. Its lines are, in this order:
  1. `-c <path to Odoo's requirements.txt at ODOO_COMMIT>`, so that Odoo's own pins win;
  2. one line `odoo-addon-<name>==19.0.*` for each catalogue entry with
     `source = "oca"`, sorted by name;
  3. one path line for each suite module directory (`./l10n_do_ecf` and so on), so that
     their dependencies are resolved;
  4. `-r requirements-unreleased.txt`;
  5. `click-odoo-contrib` at an exact version (R80).

  `scripts/check-distribution` MUST fail if `requirements.in` differs from what
  `scripts/lock --dry-run` would write.

- **R5. The lock.** `distribution/requirements.txt` MUST be produced by `scripts/lock`,
  which runs `uv pip compile` (version pinned in the script). It runs with
  `--generate-hashes`, `--python-version 3.12`, a `--python-platform` value for x86_64
  Linux with glibc 2.39 (Ubuntu 24.04), and `--no-emit-package` for `odoo`, each suite
  module and each unreleased pin. It runs against Odoo's source at `ODOO_COMMIT`, which
  the script fetches. The file MUST keep the tool's default header naming the command,
  because Renovate's `pip-compile` manager reads it. Every non-comment, non-option line
  MUST be `<name>==<version>`, followed by at least one `--hash=sha256:<64 hex>`. No
  name appears twice. `odoo`, suite modules and unreleased packages MUST NOT appear in
  it.
- **R6. 19.0 only.** Every `odoo-addon-*` line of the lock MUST have a version that
  starts with `19.0.` (PyPI also carries 20.0 releases of the same names). Every Python
  package that Odoo's `requirements.txt` at `ODOO_COMMIT` pins with `==` for Python 3.12
  on Linux MUST have that same version in the lock. The lock may only add packages that
  Odoo does not pin.
- **R7. Installing the lock.** The image build MUST install in this order. First the
  lock, with `pip install --require-hashes --no-deps -r requirements.txt`. Then Odoo
  from `/opt/odoo`, editable and with `--no-deps`, as the OCA CI image does. Then the
  unreleased wheels (R8), with `--no-deps`. After that, `pip check` MUST report no
  broken requirement, or the build fails. So a wheel that needs a package missing from
  the lock fails the build. It is never fetched silently.
- **R8. Unreleased pins.** Each non-comment line of
  `distribution/requirements-unreleased.txt` MUST match
  `^odoo-addon-([a-z0-9_]+) @ git\+https://github\.com/OCA/[A-Za-z0-9_.-]+@[0-9a-f]{40}#subdirectory=\1$`.
  The comment block right above each line MUST contain an upstream pull request URL
  (`https://github.com/OCA/<repo>/pull/<n>`) and the words "remove when released". The
  build turns each line into a wheel in a builder stage (`pip wheel --no-deps`) and
  installs it with `--no-deps`. Its dependencies are in the lock, through R4 item 4.
  Branch names, tags and short SHAs MUST be rejected by `scripts/check-distribution`.
- **R9. Same unreleased pins for tests and distribution.** For every package in both
  `distribution/requirements-unreleased.txt` and `test-requirements-unreleased.txt`, the
  line MUST be the same, so module CI and the image test the same commit. A difference
  fails `scripts/check-distribution`. Today's only entry is `odoo-addon-automation_oca`
  at `050bdd1dbf24dd07ba8b0382182dd88e3ad8e210` (OCA/automation PR #58).
- **R10. Released at last.** The weekly CI run (R107) MUST query PyPI's JSON API for
  every unreleased pin. If a version starting with `19.0.` exists, the job MUST fail and
  name the package and the version. The fix is a commit that turns the catalogue entry
  into `source = "oca"`, deletes the unreleased line and re-runs `scripts/lock`. That
  commit is a pin change.
- **R11. Suite modules come from this repository.** Suite modules MUST be copied into
  the image from the same commit the image is built from, into `/opt/suite/addons`. They
  are never installed from PyPI. The image label `org.opencontainers.image.revision`
  MUST be that commit.
- **R12. Renovate.** `renovate.json` MUST keep the `copier` manager and add the
  following (our design):
  - `pip-compile` with `managerFilePatterns` matching only
    `distribution/requirements.txt`, and `lockFileMaintenance` enabled weekly;
  - `dockerfile` for `distribution/Dockerfile`, and `docker-compose` for
    `distribution/compose.yaml`, with `pinDigests: true`;
  - `github-actions`;
  - one `customManagers` entry of type `regex` on `distribution/Dockerfile`. It matches
    `ARG ODOO_COMMIT=(?<currentDigest>[0-9a-f]{40})`, with `currentValueTemplate`
    `19.0`, `datasourceTemplate` `git-refs` and `packageNameTemplate`
    `https://github.com/odoo/odoo`, on a weekly schedule;
  - `packageRules`: `allowedVersions` `/^19\.0\./` for packages matching `odoo-addon-*`.
    PostgreSQL may change minor versions only: `allowedVersions` `/^17\./` for the
    `postgres` image, because a major upgrade needs a dump and restore (R92). Updates to
    `odoo-addon-*` and `ODOO_COMMIT` are grouped into one weekly pull request called
    "distribution pins".

  The `pip_requirements` manager stays disabled. Unreleased pins are changed by hand,
  under R8.

- **R13. Base images are pinned by digest.** Every image reference must be
  `<name>:<tag>@sha256:<64 hex>`. That covers `FROM` lines in `distribution/Dockerfile`
  and `image:` lines in `distribution/compose.yaml`, apart from the suite image itself.
  `scripts/check-distribution` fails on any other form.
- **R14. Pins recorded in the image.** The build MUST write `/opt/suite/pins.json` with
  these keys: `odoo_commit`; `suite_commit`; `lock_sha256`, the sha256 of
  `distribution/requirements.txt`; `unreleased_sha256`; `addons`, a map from addon name
  to its version for every addon in the image that is not a Community addon; `python`,
  the `X.Y.Z` version; and `built_at`, the UTC time in ISO 8601. `suitectl version`
  prints it.

### 2. Profiles

- **R20. Catalogue.** `distribution/modules.toml` holds one table per addon,
  `[module.<technical_name>]`, with these keys:

  | Key               | Required                    | Meaning                                                                                                                                                                                     |
  | ----------------- | --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
  | `source`          | yes                         | `community` (an addon of the pinned Odoo commit), `oca` (released wheel, R3), `oca-unreleased` (R8), or `suite` (R11).                                                                      |
  | `repo`            | for `oca`, `oca-unreleased` | `OCA/<repository>`, for example `OCA/account-financial-reporting`.                                                                                                                          |
  | `licence`         | yes                         | The manifest's `license` value: `LGPL-3`, `AGPL-3`, `MIT`, `BSD-2-Clause`, `BSD-3-Clause`, `Apache-2.0`, `ISC`, `0BSD` or `PSF-2.0`. Any other value is an error (`standards/licences.md`). |
  | `covers`          | no                          | One line in our words: the need this addon meets. The OCA-replacements survey fills it.                                                                                                     |
  | `dependency_only` | no (default `false`)        | `true` for an OCA addon that is in the image only because another addon depends on it, and that no profile names.                                                                           |

  Every OCA addon in the lock, including indirect dependencies such as `date_range`,
  MUST have a catalogue entry, so its licence is recorded. `scripts/check-distribution`
  fails on a missing entry. The build fails if the `license` in an addon's
  `__manifest__.py` differs from its catalogue `licence`.

- **R21. Profile files.** A profile is the file `distribution/profiles/<name>.toml`. Its
  name MUST match `^[a-z][a-z0-9-]{1,30}$` and equal the `name` key in the file. The
  keys are:

  | Key           | Required | Meaning                                                                                                                                             |
  | ------------- | -------- | --------------------------------------------------------------------------------------------------------------------------------------------------- |
  | `name`        | yes      | As above.                                                                                                                                           |
  | `title`       | yes      | A short label for people.                                                                                                                           |
  | `description` | yes      | One or two sentences.                                                                                                                               |
  | `requires`    | no       | Other profile names. `base` is always implied and need not be listed.                                                                               |
  | `modules`     | yes      | Technical names. Each MUST have a catalogue entry that is not `dependency_only`. An empty list is allowed only for `base`.                          |
  | `country`     | no       | An ISO 3166-1 alpha-2 code. When a new database is created with this profile and no `--country` is given, the main company gets this country (R71). |

- **R22. Resolution.** Resolving a list of profiles gives the closure of those profiles
  under `requires`, plus `base`. The module set is the union of their `modules`, sorted
  by name. Resolution MUST fail with exit code 2 and a message naming the problem in
  these cases:
  - a profile name is unknown;
  - `requires` has a cycle (the message names the cycle in order, for example
    `cycle: sales -> inventory -> sales`);
  - a module has no catalogue entry;
  - two profiles in the closure set different `country` values;
  - a module is in the catalogue but not in the image (R33).
- **R23. `suitectl profiles`.** `suitectl profiles list` prints one line per profile,
  `<name>\t<title>`, sorted by name. `--json` prints a JSON array of names, which CI
  uses for its matrix. `suitectl profiles show <name>...` prints the resolved module
  set, one module per line.
- **R24. Profiles combine.** Any combination of profiles MUST install into one database
  (CI checks the combination of all of them, R103). A profile MUST NOT list a module
  that conflicts with a module of another profile. When the survey finds two OCA addons
  that cannot be installed together, at most one of them may be in the catalogue as a
  profile module.
- **R25. Seed profiles.** The first implementation MUST ship these six profiles. Their
  OCA contents are a **seed**: every OCA addon listed here had a 19.0 wheel on PyPI on
  2026-11-30. The OCA-replacements survey replaces the OCA part through later pin
  changes. The Community and suite parts are fixed by this spec.

  | Profile         | `requires` | Community modules                                             | Suite modules                                                 | OCA modules (seed)                                                                                                  | `country` |
  | --------------- | ---------- | ------------------------------------------------------------- | ------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------- | --------- |
  | `base`          | —          | `base`, `web`, `mail`, `contacts`                             | —                                                             | —                                                                                                                   | —         |
  | `do-accounting` | —          | `account`, `l10n_do`                                          | `l10n_do_ecf`, `l10n_do_ecf_receiver`, `l10n_do_dgii_formats` | `account_financial_report`, `mis_builder`, `account_reconcile_oca`, `account_asset_management`, `partner_statement` | `DO`      |
  | `crm-marketing` | —          | `crm`, `mass_mailing`, `mass_mailing_sms`, `mass_mailing_crm` | `automation_oca_mass_mailing`                                 | `mass_mailing_partner`; `automation_oca` (oca-unreleased)                                                           | —         |
  | `inventory`     | —          | `stock`                                                       | —                                                             | `stock_picking_batch_extended`                                                                                      | —         |
  | `sales`         | —          | `sale_management`                                             | —                                                             | `sale_order_type`                                                                                                   | —         |
  | `website`       | —          | `website`                                                     | —                                                             | —                                                                                                                   | —         |

  Their indirect OCA dependencies get `dependency_only = true` entries (R20), for
  example `date_range` and `report_xlsx`.

- **R26. Installed profiles are remembered.** After a successful `suitectl install`, the
  database MUST hold the system parameter `suite.profiles`: the sorted, comma-separated
  names of every profile ever installed in it, including `base` (our design). Upgrades
  read it (R81).

### 3. The suite image

#### 3.1 Official image or build from source (informative)

| Criterion                | Official `odoo:19.0-<date>` image (`odoo/docker`)                                                                                                                       | Build from source at an `odoo/odoo` commit                                                                                               |
| ------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| Odoo code identity       | A dated nightly `.deb` (for example `ODOO_RELEASE=20261123`), checked by sha1. The commit is not named in the image.                                                    | One commit SHA (R1), the same one Renovate tracks.                                                                                       |
| Python and its libraries | Ubuntu Noble's system Python 3.12, with libraries from `apt` (`python3-*` packages listed in Odoo's `debian/control`).                                                  | A virtualenv with the versions Odoo's `requirements.txt` pins for 3.12, hash-locked (R5–R7).                                             |
| Adding OCA wheels        | `pip` into an apt-managed system Python. Ubuntu 24.04 marks it externally managed (PEP 668), so this needs `--break-system-packages`. pip can then replace apt's files. | Normal `pip install` into the virtualenv. This is how the OCA CI image installs addons.                                                  |
| Reproducibility          | Tag plus digest. The deb is fetched over plain `http://nightly.odoo.com`, protected by a sha1 check.                                                                    | Base image digest, commit SHA and file hashes.                                                                                           |
| Maintenance cost         | Low. Odoo S.A. maintains it for amd64, arm64 and ppc64le.                                                                                                               | Ours: the system package list, wkhtmltopdf and rtlcss. The official Dockerfile (LGPL-3) is a reference we may adapt, keeping its notice. |
| Licence                  | The repository `odoo/docker` is LGPL-3. The Docker Hub page points to Odoo's LGPL-3 licence for the software in the image. Ubuntu's packages keep their own licences.   | Odoo Community LGPL-3. Our Dockerfile follows the repository's licence (LGPL-3). Ubuntu's packages keep their own licences.              |

**Decision (our design):** build from source. The deciding reasons: one commit identity
shared by CI, Renovate and the image; OCA wheels go into a virtualenv rather than an
apt-managed Python; and Python libraries are hash-locked. The official image's package
list and wkhtmltopdf choice serve as the reference for system packages (R31).

#### 3.2 Build

- **R30. Stages.** `distribution/Dockerfile` MUST be a multi-stage build on
  `ubuntu:24.04@sha256:…` (R13). It has three stages:
  1. a **builder** stage with compilers and `-dev` headers (`build-essential`,
     `python3.12-dev`, `python3.12-venv`, `libpq-dev`, `libldap2-dev`, `libsasl2-dev`,
     `libxml2-dev`, `libxslt1-dev`, `libjpeg-dev`, `zlib1g-dev`, `git`). It creates
     `/opt/venv` and installs R7 into it;
  2. a **runtime** stage without compilers, which copies `/opt/venv`, `/opt/odoo` (with
     its shallow `.git`, used by R34) and `/opt/suite`;
  3. nothing else. Test tools such as Chrome are not in the image.
- **R31. Runtime system packages.** The runtime stage MUST contain:
  - `python3.12`;
  - the shared libraries the virtualenv's compiled packages need (`libpq5`, `libldap2`,
    `libsasl2-2`, `libxml2`, `libxslt1.1`, `libjpeg8`, `zlib1g`);
  - `postgresql-client-17` from the PostgreSQL project's apt repository. The repository
    key is checked by fingerprint `B97B0AFCAA1A47F044F244A07FCC7D46ACCC4CF8`, as the
    official image does. The `pg_dump` major version must match the server (R54);
  - wkhtmltopdf `0.12.6.1-3` (the `jammy` build, `wkhtmltox_0.12.6.1-3.jammy_<arch>.deb`
    from `github.com/wkhtmltopdf/packaging` releases), checked by sha256. The
    implementer records the sha256 in the Dockerfile and checks that the file's sha1
    also equals the one in the official 19.0 Dockerfile:
    `967390a759707337b46d1c02452e2bb6b2dc6d59` for amd64 and
    `90f6e69896d51ef77339d3f3a20f8582bdf496cc` for arm64. A mismatch fails the build;
  - `fonts-noto-cjk`, `fonts-dejavu-core`, `fonts-inconsolata`, `fonts-font-awesome`,
    `fonts-roboto-unhinted` and `gsfonts`;
  - `node-less`, and `rtlcss` at a pinned npm version, for right-to-left languages;
  - `ca-certificates`, `curl` and `tini`.
- **R32. User.** Odoo and every `suitectl` command MUST run as user `odoo`, uid 1001 and
  gid 1001 (our design), never as root. `/var/lib/odoo` (data dir: filestore and
  sessions) is owned by 1001 and declared as a `VOLUME`.
- **R33. Every catalogue module is present.** During the build, after R7, a step MUST
  resolve every catalogue module with Odoo's module lookup over the image's addons path,
  and fail if one is missing. The addons path is `/opt/suite/addons,/opt/odoo/addons`.
  Wheel-installed OCA addons are found through the `odoo.addons` namespace, as in OCA
  CI. The same step MUST fail if the image contains a non-Community addon with no
  catalogue entry.
- **R34. Image self-check.** `suitectl doctor` MUST exit 0 in a freshly built image
  without a database, and print one `ok <check>` line for each of:
  - `odoo --version` prints `Odoo Server 19.0`;
  - `wkhtmltopdf --version` contains `0.12.6.1 (with patched qt)`;
  - `pg_dump --version` major is `17`;
  - `rtlcss --version` succeeds;
  - `pip check` succeeds;
  - `/opt/suite/pins.json` parses and its `odoo_commit` equals
    `git -C /opt/odoo rev-parse HEAD`;
  - R33 holds.

  Any failed check prints `FAIL <check>: <detail>` and the exit code is 1. The CI build
  job runs it (R102).

- **R35. Licence inventory.** The build MUST write `/opt/suite/LICENSES.json`. It lists
  every addon in the image that is not a Community addon (name, version, licence, source
  URL) and every Python distribution in `/opt/venv` (name, version, licence metadata as
  declared). An addon whose licence is not allowed by `standards/licences.md` fails the
  build. Python distributions are listed for review and do not fail the build (our
  design; see Open questions).

#### 3.3 Entrypoint and server

- **R40. `suitectl`.** `/usr/local/bin/suitectl` runs `python -m suitectl` from
  `/opt/suite/scripts` with the image's virtualenv. The image's `ENTRYPOINT` is
  `["tini", "--", "suitectl"]` and the `CMD` is `["serve"]`. Running the image with any
  other subcommand runs that subcommand and exits. Exit codes are the same for all
  subcommands (our design):

  | Code | Meaning                                                                                  |
  | ---- | ---------------------------------------------------------------------------------------- |
  | 0    | Success.                                                                                 |
  | 1    | Odoo or PostgreSQL reported an error during the operation (R73).                         |
  | 2    | Bad usage or configuration: unknown option or profile, a missing required setting (R44). |
  | 3    | A module that should be installed is not installed afterwards (R72).                     |
  | 4    | Backup integrity failure: missing file or sha256 mismatch (R88).                         |
  | 5    | Backup from an incompatible Odoo major version (R89).                                    |
  | 6    | Backup needs modules that the image does not have (R90).                                 |
  | 7    | The target database already exists and `--force` was not given.                          |
  | 8    | The database does not exist.                                                             |
  | 9    | PostgreSQL was not reachable within `SUITE_DB_WAIT` seconds.                             |

- **R41. Configuration file.** Every subcommand that runs Odoo first renders an Odoo
  configuration file from the environment (section 3.4). It goes to
  `/etc/suite/odoo.conf`, mode 0600, owner `odoo`, inside the container's writable
  layer, never on a volume. It sets `ODOO_RC` to that path. `suitectl config` prints the
  rendered file with every password value replaced by `***`.
- **R42. Fixed settings.** The rendered file MUST always contain:
  - `proxy_mode = True`;
  - `list_db = False`;
  - `data_dir = /var/lib/odoo`;
  - `addons_path = /opt/suite/addons,/opt/odoo/addons`;
  - `http_interface = 0.0.0.0`, `http_port = 8069`, `gevent_port = 8072`;
  - `db_name = <SUITE_DB_NAME>` and `dbfilter = ^<SUITE_DB_NAME>$`, with the name
    regex-escaped;
  - `with_demo = False` (Odoo 19.0's key in configuration files; it also accepts the
    older `without_demo`).

  Only `serve` runs the server with this file. One-off operator commands (`install`,
  `backup`, `restore`) MUST run Odoo's CLI with a separate temporary file that sets
  `list_db = True`. Odoo's database functions (`db init`, dump, restore, drop) refuse to
  run when `list_db` is false. That temporary file lives only for the one command, and
  no HTTP server runs with it (`--no-http` or a CLI subcommand).

- **R43. `suitectl serve`.** It performs these steps:
  1. render R41;
  2. wait for PostgreSQL (exit 9 on timeout);
  3. if the database does not exist, print
     `database <name> does not exist; run: suitectl install --profile <name>` and exit
     8;
  4. if `SUITE_AUTO_UPGRADE` is true (the default), run `suitectl upgrade` (R81). If it
     fails, exit with its code without starting the server;
  5. `exec` the Odoo server in multi-process mode with `SUITE_WORKERS` HTTP workers.
     That starts the separate gevent worker on port 8072, which serves `/websocket`. The
     server is PID 2 under `tini`.

#### 3.4 Settings through environment variables

- **R44. Settings.** The following environment variables MUST be read, with these
  defaults. "required" means `suitectl` exits 2 with `missing required setting <NAME>`
  when the variable is unset or empty. Every password setting `X` can also be given as
  `X_FILE`, a path whose content, with trailing newlines removed, is the value. If both
  `X` and `X_FILE` are set, exit 2 (our design).

  | Variable                         | Odoo option / use                              | Default                    | Notes                                                                                                                                                                                           |
  | -------------------------------- | ---------------------------------------------- | -------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
  | `PGHOST`                         | `db_host`                                      | `db`                       | Odoo 19.0 reads `PGHOST`, `PGPORT`, `PGUSER` and `PGPASSWORD` itself. We also write them so the file is complete.                                                                               |
  | `PGPORT`                         | `db_port`                                      | `5432`                     |                                                                                                                                                                                                 |
  | `PGUSER`                         | `db_user`                                      | `odoo`                     | MUST NOT be `postgres`: exit 2. Odoo refuses that user.                                                                                                                                         |
  | `PGPASSWORD` / `_FILE`           | `db_password`                                  | required                   |                                                                                                                                                                                                 |
  | `PGSSLMODE`                      | `db_sslmode`                                   | `prefer`                   |                                                                                                                                                                                                 |
  | `SUITE_DB_NAME`                  | `db_name`, `dbfilter`                          | required                   | MUST match `^[A-Za-z0-9][A-Za-z0-9_.-]{0,62}$`.                                                                                                                                                 |
  | `SUITE_ADMIN_PASSWD` / `_FILE`   | `admin_passwd` (the database-manager password) | required                   | At least 16 characters (our design).                                                                                                                                                            |
  | `SUITE_DOMAIN`                   | system parameters of R74, Caddy site address   | required                   | A host name, no scheme, for example `erp.example.com`.                                                                                                                                          |
  | `SUITE_WORKERS`                  | `workers`                                      | `auto`                     | `auto` = 2 × CPUs available to the process + 1, at most 16. An integer from 2 to 64 otherwise. Values 0 and 1 exit 2, because `/websocket` needs the gevent worker of multi-process mode (R56). |
  | `SUITE_MAX_CRON_THREADS`         | `max_cron_threads`                             | `1`                        |                                                                                                                                                                                                 |
  | `SUITE_LIMIT_MEMORY_SOFT`        | `limit_memory_soft`                            | `2147483648`               | Bytes; Odoo's default.                                                                                                                                                                          |
  | `SUITE_LIMIT_MEMORY_HARD`        | `limit_memory_hard`                            | `2684354560`               | Bytes; Odoo's default.                                                                                                                                                                          |
  | `SUITE_LIMIT_TIME_CPU`           | `limit_time_cpu`                               | `600`                      | Seconds (our design: e-CF batches and large reports).                                                                                                                                           |
  | `SUITE_LIMIT_TIME_REAL`          | `limit_time_real`                              | `1200`                     | Seconds.                                                                                                                                                                                        |
  | `SUITE_LIMIT_REQUEST`            | `limit_request`                                | `65536`                    | Odoo's default.                                                                                                                                                                                 |
  | `SUITE_DB_MAXCONN`               | `db_maxconn`                                   | `64`                       | Odoo's default.                                                                                                                                                                                 |
  | `SUITE_LOG_LEVEL`                | `log_level`                                    | `info`                     | One of `debug`, `info`, `warn`, `error`, `critical`.                                                                                                                                            |
  | `SMTP_HOST`                      | `smtp_server`                                  | unset                      | If unset, no SMTP keys are written.                                                                                                                                                             |
  | `SMTP_PORT`                      | `smtp_port`                                    | `587`                      |                                                                                                                                                                                                 |
  | `SMTP_SSL`                       | `smtp_ssl`                                     | `false`                    |                                                                                                                                                                                                 |
  | `SMTP_USER`                      | `smtp_user`                                    | unset                      |                                                                                                                                                                                                 |
  | `SMTP_PASSWORD` / `_FILE`        | `smtp_password`                                | unset                      |                                                                                                                                                                                                 |
  | `SUITE_EMAIL_FROM`               | `email_from`                                   | unset                      |                                                                                                                                                                                                 |
  | `SUITE_EXTRA_OPTIONS_FILE`       | merged last into `[options]`                   | unset                      | An escape hatch for other Odoo options. Keys listed in R42 MUST NOT be overridden: exit 2 naming the key.                                                                                       |
  | `SUITE_AUTO_UPGRADE`             | R43 step 4                                     | `true`                     |                                                                                                                                                                                                 |
  | `SUITE_BACKUP_BEFORE_UPGRADE`    | R81 step 1                                     | `true`                     |                                                                                                                                                                                                 |
  | `SUITE_BACKUP_DIR`               | R84                                            | `/backups`                 | Inside the container.                                                                                                                                                                           |
  | `SUITE_BACKUP_TIME`              | R87                                            | `02:30`                    | `HH:MM`, UTC.                                                                                                                                                                                   |
  | `SUITE_BACKUP_KEEP`              | R86                                            | `14`                       | An integer, at least 1.                                                                                                                                                                         |
  | `SUITE_DB_WAIT`                  | R43 step 2                                     | `60`                       | Seconds.                                                                                                                                                                                        |
  | `SUITE_ADMIN_LOGIN`              | R71                                            | required by `install` only |                                                                                                                                                                                                 |
  | `SUITE_ADMIN_PASSWORD` / `_FILE` | R71                                            | required by `install` only | At least 12 characters. Not equal to the login, and not `admin` (our design).                                                                                                                   |

  Booleans accept `true`, `false`, `1` and `0`, in any case. Anything else exits 2.

### 4. Deployment with `docker compose`

- **R50. Services.** `distribution/compose.yaml` MUST define exactly these services:

  | Service  | Image                                                                                                          | Role                                                    |
  | -------- | -------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------- |
  | `db`     | `postgres:17.<minor>-bookworm@sha256:…`                                                                        | PostgreSQL.                                             |
  | `odoo`   | `${SUITE_IMAGE:-open-erp-suite:local}`, with a `build:` section (context `..`, file `distribution/Dockerfile`) | The suite server (`serve`).                             |
  | `proxy`  | `caddy:2.<minor>@sha256:…`                                                                                     | TLS termination and routing (R55).                      |
  | `backup` | the same image as `odoo`                                                                                       | The backup scheduler (R87), command `backup-scheduler`. |

  No other service publishes a port to the host. Only `proxy` publishes ports, `80:80`,
  `443:443` and `443:443/udp`. Odoo's ports 8069 and 8072 and PostgreSQL's 5432 stay on
  internal networks. Docker's published ports bypass host firewalls such as `ufw`, so
  this rule is what keeps them private.

- **R51. Networks.** There are two networks, `backend` (db, odoo, backup) and `frontend`
  (odoo, proxy). `backend` MUST be declared `internal: true`.
- **R52. Database roles.** The `db` service runs with `POSTGRES_USER=postgres`,
  `POSTGRES_PASSWORD_FILE=/run/secrets/pg_superuser_password` and
  `POSTGRES_DB=postgres`. `distribution/db-init/10-suite-role.sh` is mounted read-only
  into `/docker-entrypoint-initdb.d/`. On the first start of an empty data volume, it
  creates the role `odoo` with `LOGIN NOSUPERUSER NOCREATEROLE CREATEDB` and the
  password from `/run/secrets/pg_odoo_password`. The `odoo` and `backup` services
  connect as `odoo`. The superuser password is not given to them.
- **R53. Volumes.**

  | Volume                                     | Mounted at                                              | Used by                                                                  |
  | ------------------------------------------ | ------------------------------------------------------- | ------------------------------------------------------------------------ |
  | `pgdata`                                   | `/var/lib/postgresql/data` (PostgreSQL 17 image layout) | `db`                                                                     |
  | `odoo-data`                                | `/var/lib/odoo` (filestore and sessions)                | `odoo` (read-write), `backup` (read-only)                                |
  | `caddy-data`                               | `/data` (certificates and ACME account)                 | `proxy`                                                                  |
  | `caddy-config`                             | `/config`                                               | `proxy`                                                                  |
  | bind `${SUITE_BACKUP_HOST_DIR:-./backups}` | `/backups`                                              | `backup` (read-write), `odoo` (read-write, for pre-upgrade backups, R81) |

  `docker compose down` without `-v` MUST keep all data. That is the default behaviour
  of named volumes. The README warns against `-v`.

- **R54. Health and ordering.** `db` has a healthcheck
  `pg_isready -U postgres -d postgres` (interval 10 s, retries 10). `odoo` and `backup`
  declare `depends_on: db: condition: service_healthy`. `odoo` has the healthcheck
  `suitectl health --local` (interval 30 s, timeout 10 s, retries 3, `start_period` 600
  s, so that an automatic upgrade can finish). Every service has
  `restart: unless-stopped`. `suitectl backup` MUST refuse to run with exit 2 if the
  major version of `pg_dump` is lower than the server's.
- **R55. Reverse proxy.** `distribution/Caddyfile` MUST configure the site
  `{$SUITE_DOMAIN}` as follows:
  - `tls {$SUITE_TLS}`. `SUITE_TLS` is either an email address, for automatic
    certificates from a public ACME CA, or `internal`, for Caddy's local CA. CI and LAN
    tests use `internal`;
  - requests whose path is `/websocket` or starts with `/websocket/` go to `odoo:8072`;
  - all other requests go to `odoo:8069`;
  - requests whose path starts with `/web/database/` get `404` without reaching Odoo
    (our design: defence in depth on top of `list_db = False`, because Community 19.0
    still renders the manager page when listing is off);
  - the header `Strict-Transport-Security: max-age=31536000; includeSubDomains` on every
    HTTPS response;
  - response compression (`encode zstd gzip`);
  - a request body limit of `SUITE_MAX_UPLOAD` (default `128MB`).

  Caddy sets `X-Forwarded-For`, `X-Forwarded-Proto` and `X-Forwarded-Host` by default.
  Odoo 19.0 applies its proxy fix only when `X-Forwarded-Host` is present, so that
  header MUST NOT be removed. HTTP on port 80 redirects to HTTPS. Caddy does that by
  default.

- **R56. Websocket.** Through the proxy, a websocket upgrade request to
  `wss://<domain>/websocket` MUST get `101 Switching Protocols` from Odoo's gevent
  worker. `GET https://<domain>/websocket/health` MUST return `200` with JSON
  `{"status": "pass"}`.
- **R57. Secrets.** `compose.yaml` declares the file secrets `pg_superuser_password`,
  `pg_odoo_password`, `admin_passwd` and `admin_password`, plus `smtp_password`, which
  is optional and can be an empty file. They are read from
  `distribution/secrets/<name>`. Services get them through `*_FILE` variables (R44).
  `distribution/secrets/` is listed in `.gitignore` with only a `README` kept. Settings
  that are not secret are read from `distribution/.env` (`env_file`), which is also
  ignored by git. `.env.example` is committed.

### 5. Operations

#### 5.1 Install a new database

- **R70. `suitectl install`.** The form is
  `suitectl install --profile <name> [--profile <name>...] [--country CC] [--lang ll_CC] [--with-demo]`.
  The database is `SUITE_DB_NAME`. `--lang` defaults to `en_US`. It MUST resolve the
  profiles (R22) **before** touching PostgreSQL. A resolution error exits 2 and creates
  nothing.
- **R71. New database.** If the database does not exist, `install` creates it with
  Odoo's `db init`. It uses the language, the country (`--country`, else the closure's
  `country`, else none) and the admin login and password from `SUITE_ADMIN_LOGIN` and
  `SUITE_ADMIN_PASSWORD`. Without `--with-demo`, no demo data is loaded. `--with-demo`
  is accepted only when the database is new. On an existing database it exits 2.
- **R72. Modules.** `install` installs every module of the resolved set whose state is
  not already `installed`, in one Odoo `module install` run. Community 19.0's
  `module install` silently skips names it cannot find. So afterwards `install` MUST
  read `ir_module_module` and check that every module of the set has state `installed`.
  Otherwise it prints `not installed: <names>` and exits 3.
- **R73. Errors in the log.** Every Odoo run started by `install`, `upgrade` and
  `restore` is logged to the container's output and also checked line by line. A log
  record at level `ERROR` or `CRITICAL` makes the command exit 1 after Odoo stops, even
  if Odoo itself exited 0 (our design). `WARNING` records are counted and summarised but
  do not fail the command. CI is stricter (R103).
- **R74. Instance parameters.** After a successful module install, `install` MUST set
  these system parameters (our design):
  - `web.base.url` to `https://<SUITE_DOMAIN>`;
  - `web.base.url.freeze` to `True`, so links in mail and documents keep the public URL;
  - `report.url` to `http://127.0.0.1:8069`, so wkhtmltopdf fetches report assets from
    inside the container and not through the public proxy. Community 19.0 reads
    `report.url` before the base URL;
  - `suite.profiles` (R26).
- **R75. Baseline checksums.** As the last step, `install` MUST run
  `click-odoo-update --only-compute-hashes`, so that the first later `upgrade` only
  updates modules whose files changed.
- **R76. Idempotent.** Running the same `install` again on the same database installs
  nothing and exits 0. Running it with an extra profile installs only the new profile's
  missing modules, and `suite.profiles` then holds both.

#### 5.2 Upgrade after a pin change

- **R80. Tool.** Upgrades MUST use `click-odoo-update` from `click-odoo-contrib`
  (LGPL-3, pinned in the lock; version 1.22 or later adds Odoo 19 support). Community
  19.0's `module upgrade --outdated` is not enough. It compares manifest versions, but
  OCA wheels change code without changing the manifest version (the
  setuptools-odoo/whool `.N` post-version: `19.0.1.0.4` becomes `19.0.1.0.4.1`).
  `click-odoo-update` compares a hash of each addon's files with hashes stored in the
  database.
- **R81. `suitectl upgrade`.** The form is
  `suitectl upgrade [--no-backup] [--all] [--list-only]`. It performs these steps:
  1. unless `--no-backup` or `SUITE_BACKUP_BEFORE_UPGRADE=false`, run `suitectl backup`
     with the tag `pre-upgrade` (R84). If the backup fails, stop with its exit code and
     change nothing;
  2. run `click-odoo-update`, with `--update-all` if `--all` is given. Core addons are
     **not** ignored (our design: a Community commit bump must apply its data and view
     changes);
  3. install modules that the recorded profiles (`suite.profiles`) now include but that
     are not installed, as in R72;
  4. report, as `WARNING`, installed modules that no recorded profile includes any more.
     They are **not** uninstalled (our design: uninstalling deletes data);
  5. apply R73. On failure, print `upgrade failed; the pre-upgrade backup is <path>` and
     exit 1.

  When nothing changed, `upgrade` exits 0 within the time it takes to compute the
  hashes, and the Odoo registry is not reloaded. With `--list-only`, it prints the
  modules that would be updated and changes nothing (no backup either).

- **R82. Rollback.** A failed upgrade is undone by restoring its `pre-upgrade` backup
  with the **previous** image (R88). The README describes this procedure (R120 item 13).

#### 5.3 Backup and restore

- **R84. `suitectl backup`.** The form is `suitectl backup [--tag <word>]`. It writes
  one directory,
  `<SUITE_BACKUP_DIR>/<SUITE_DB_NAME>/<UTC time as YYYYMMDDTHHMMSSZ>[-<tag>]/`, which
  contains:
  - `db.dump`: `pg_dump --format=custom --no-owner --no-acl` of the database;
  - `filestore.tar.gz`: a gzip tar of `/var/lib/odoo/filestore/<db>`, with paths
    relative to that directory. It is an empty archive if the directory does not exist;
  - `manifest.json`, with these keys: `format` (`"suite-backup-1"`), `db_name`,
    `created_at` (ISO 8601 UTC), `odoo_major_version` (`"19.0"`), `pins` (the content of
    `/opt/suite/pins.json`), `profiles` (from `suite.profiles`), `modules` (installed
    module names mapped to their `latest_version`, as Odoo's own dump manifest does),
    `pg_server_version`, and `files`, a map from file name to
    `{"sha256": …, "bytes": …}`.

  The database is dumped first and the filestore second (our design). Files created
  during the backup then appear as harmless extras, and no file the dump refers to is
  missing.

- **R85. Atomic.** The backup is written into `.<name>.partial/` in the same parent
  directory and renamed to its final name only after every file is written and hashed. A
  failed backup removes its partial directory and exits non-zero. Directories whose name
  starts with `.` are never treated as backups.
- **R86. Retention.** After a successful backup, `backup` deletes the oldest complete
  backups of the same database beyond `SUITE_BACKUP_KEEP`. A backup counts as complete
  when its directory name matches `^\d{8}T\d{6}Z(-[a-z0-9-]+)?$` and it has a
  `manifest.json`. Backups tagged `pre-upgrade` are counted separately and keep their
  own newest 3 (our design). Nothing else in the directory is touched.
- **R87. Schedule.** `suitectl backup-scheduler` (the `backup` service) runs one backup
  a day at `SUITE_BACKUP_TIME` UTC. It logs `next backup at <ISO time>` after each run.
  When a run fails, it logs the error and keeps the schedule. It also writes the result
  to `<SUITE_BACKUP_DIR>/<db>/last-run.json` as
  `{"finished_at": …, "ok": true|false, "path": …, "error": …}`.
- **R88. `suitectl restore`.** The form is
  `suitectl restore <backup-dir-or-zip> [--force] [--copy] [--neutralize] [--no-upgrade]`.
  The target is `SUITE_DB_NAME`. Steps:
  1. **Verify** before any change. Every file in `manifest.files` must exist and match
     its sha256 and size, else exit 4.
  2. If the database exists and `--force` is not given, exit 7. With `--force`, drop it
     only after step 1 passed.
  3. Create the database owned by `PGUSER`. Restore with
     `pg_restore --no-owner --no-acl --exit-on-error --jobs=<CPUs>`.
  4. Extract `filestore.tar.gz` into `/var/lib/odoo/filestore/<SUITE_DB_NAME>`. An
     existing directory there is renamed to `<name>.replaced-<UTC time>` first and is
     not deleted (our design).
  5. With `--copy`, give the database a new identity, as Odoo's own copy-restore does
     (it re-initialises the `database.uuid` and `database.secret` parameters). Without
     it, the identity is kept: a disaster-recovery restore is a move.
  6. With `--neutralize`, run Odoo's `neutralize` command on the database. It turns off
     outgoing mail servers, scheduled actions and similar external effects; it is meant
     for test copies.
  7. Unless `--no-upgrade`, run `suitectl upgrade --no-backup`, so that the restored
     database matches the image.
  8. Apply R73.
- **R89. Version guard.** A backup whose `odoo_major_version` is not `19.0` is refused
  with exit 5 before any change.
- **R90. Module guard.** A backup whose `modules` include a module that is missing from
  the image is refused with exit 6 before any change. The message lists the missing
  modules, sorted. Odoo-format zips get the same check from their own `manifest.json`.
  This is our design: it stops restores of databases built on modules we do not ship,
  including databases from another edition. Migrating such databases is out of scope.
- **R91. Odoo-format zips.** If the argument is a `.zip` file holding `dump.sql` and a
  `manifest.json` with `odoo_dump: "1"` (the format of Odoo's own database manager and
  `odoo db dump`), `restore` checks R89 and R90 against that manifest. It then restores
  with Odoo's `db load`, run with the temporary configuration of R42 and with
  `--neutralize` if given, and continues with step 7. Such zips carry no hashes, so step
  1 only checks that the zip is readable.
- **R92. PostgreSQL major upgrades** are not automatic (R12). The README describes the
  procedure: back up, stop, start a new `db` with the new major and an empty new volume,
  restore, and check (R120 item 14).

#### 5.4 Health and status

- **R95. `suitectl health`.** With `--local`, it requests
  `http://127.0.0.1:8069/web/health?db_server_status=1` and
  `http://127.0.0.1:8072/websocket/health`, each with a 5-second timeout. It exits 0
  only if the first returns 200 with `status` `pass` and `db_server_status` `true`, and
  the second returns 200 with `status` `pass`. Otherwise it exits 1 and prints which
  check failed. With `--url https://<domain>`, it runs the same two checks through the
  proxy. These routes exist in Community 19.0 and need no login.
- **R96. `suitectl status`.** It prints one JSON object with these keys: `pins` (R14),
  `db_name`, `db_exists`, `profiles`, `pending_updates` (the output of
  `click-odoo-update --list-only` as a list of names), `last_backup` (the newest
  complete backup's `created_at`, or `null`), and `last_backup_ok` (from
  `last-run.json`, or `null`). It exits 0 whatever the content. `--check` makes it exit
  1 in these cases: `pending_updates` is not empty, the last backup is older than 26
  hours, or the last run failed (our design: something external monitoring can call).

### 6. Continuous integration

- **R100. `scripts/check-distribution`.** It runs without network and without Docker,
  and exits 0 only if all of these hold:
  - R4: the lock input is fresh;
  - R5 and R6: the lock's format, hashes and 19.0 versions;
  - R8 and R9: the format of unreleased pins and their consistency with test pins;
  - R13: images are pinned by digest;
  - R20 to R22: the catalogue and profiles are valid, every profile resolves, no cycles;
  - every OCA catalogue entry that is not `dependency_only` appears in the lock;
  - R2: URLs in `distribution/` stay within the allow-list `github.com/odoo/odoo`,
    `github.com/OCA/`, `pypi.org`, `files.pythonhosted.org`, `apt.postgresql.org`,
    `keyserver.ubuntu.com`, `github.com/wkhtmltopdf/packaging`, `registry.npmjs.org`,
    `docs.docker.com`, `caddyserver.com`, and `github.com/wan03/open-erp-suite`.

  For each failure it prints the file, the line where there is one, and the rule
  (`R6: odoo-addon-mis_builder==20.0.1.0.0 is not a 19.0 version`). A pre-commit hook
  (`language: system`, `files: ^(distribution|scripts)/`) runs it too.

- **R101. Workflow.** `.github/workflows/distribution.yml` runs on every pull request to
  `19.0*`, on push to `19.0`, weekly (Monday 05:00 UTC) and on manual dispatch. It needs
  no repository secrets, so pull requests from forks run it too. It MUST NOT push images
  or publish anything (publishing is the maintainer's step, AGENTS.md rule 3). Actions
  are pinned by commit SHA, as in the existing workflows. Its permissions are
  `contents: read`.
- **R102. Jobs `check` and `build`.** `check` runs `scripts/check-distribution` and
  `pytest scripts/tests`. `build` builds the suite image for `linux/amd64` with Buildx,
  runs `suitectl doctor` in it (R34), and hands the image to later jobs as an artifact
  (`docker save`). A build failure or a `doctor` failure fails the workflow.
- **R103. Job `install` (matrix).** The matrix is `suitectl profiles list --json` plus
  one entry, `all`, that installs every profile together (R24). `fail-fast: false`. For
  each entry, on a runner with Docker:
  1. start the compose project (`db`, `odoo` not yet serving, `proxy` with
     `SUITE_DOMAIN=suite.test` and `SUITE_TLS=internal`) with generated random secrets;
  2. run `suitectl install --profile <entry>` into an empty database `ci`. It must exit
     0;
  3. pipe the full log of step 2 through `checklog-odoo` with the repository's
     `checklog-odoo.cfg`. Any `WARNING` or higher record not on its ignore list fails
     the job (stricter than R73);
  4. start `odoo` serving and wait for its healthcheck;
  5. run `scripts/smoke-test` (R104).
- **R104. Smoke test.**
  `scripts/smoke-test --url https://suite.test --db ci --login <login> --password <password> --profile <entry>`
  resolves `suite.test` to the proxy with `curl --resolve`, trusts Caddy's internal root
  certificate, and checks in this order. The first failure exits 1 and names the check.
  1. `GET /web/health?db_server_status=1` returns 200, with `status` `pass` and
     `db_server_status` `true`;
  2. `GET /websocket/health` returns 200 with `status` `pass`;
  3. JSON-RPC `POST /web/session/authenticate` with `{db, login, password}` returns a
     `result.uid` that is an integer of at least 2. The `session_id` cookie is kept;
  4. the same call with password `wrong-password` returns no `uid` or a JSON-RPC error;
  5. JSON-RPC `POST /web/session/modules` with the cookie returns a list that contains
     every module of the resolved profile set;
  6. `GET /odoo` with the cookie returns 200 with an HTML body;
  7. `GET /report/pdf/base.report_irmodulereference/<id of the base module>` with the
     cookie returns 200, `Content-Type: application/pdf` and a body that starts with
     `%PDF-`. That shows wkhtmltopdf and `report.url` work (R74);
  8. a websocket upgrade to `wss://suite.test/websocket` returns status 101 (R56);
  9. `GET /web/database/manager` through the proxy returns 404 (R55);
  10. `GET http://suite.test/web/login` (port 80) returns a redirect to
      `https://suite.test/web/login`.
- **R105. Job `upgrade` (matrix, same entries).** It builds a second image from the pull
  request's base commit (on push: the previous commit of `19.0`) and installs the entry
  with it. Then it runs `suitectl upgrade` with the new image on the same volumes. It
  applies R103 step 3 to the upgrade log and runs the smoke test. If the base commit has
  no `distribution/Dockerfile`, or lacks the profile, the job prints
  `skipped: no base image for <entry>` and ends **neutral (skipped)**, never "passed"
  (AGENTS.md rule 20).
- **R106. Job `backup-restore`.** It runs with profile `base`:
  1. install;
  2. by JSON-RPC, create a partner named `Backup Probe 7731`, and an attachment
     `probe.txt` on it with content `hello suite` (base64 `aGVsbG8gc3VpdGU=`);
  3. run `suitectl backup`;
  4. drop the database and delete `/var/lib/odoo/filestore/ci`;
  5. run `suitectl restore <that backup>`;
  6. serve, and by JSON-RPC check that the partner exists and that the attachment's raw
     content equals `hello suite`;
  7. run `suitectl restore` of the same backup again without `--force`. It must exit 7.
- **R107. Weekly extras.** On the schedule only, run R10 (released unreleased pins).
  Also build without the Buildx cache, so that a vanished upstream file (a deleted
  commit, a removed wheel) shows up within a week.
- **R108. No weakening.** No step may use `continue-on-error`, `|| true` on a check, or
  a retry loop around a check. A flaky step goes to an issue (`standards/testing.md`
  §5).

### 7. Documentation and provenance

- **R110. Tests of the scripts.** `scripts/tests/` MUST have pytest tests, each citing
  its R-number in the docstring, for: profile resolution (R22, acceptance tests 1–4),
  configuration rendering (R41–R44, tests 5–8), lock and unreleased checks (R5, R6, R8,
  R9, tests 9–12), backup retention (R86, test 17), backup verification (R88 step 1,
  test 19), and the version and module guards (R89, R90, tests 20 and 21), and the
  released-pin check (R10, test 28). They run without Docker or PostgreSQL.
  `standards/testing.md` names `TransactionCase` and tours for modules. The distribution
  is not an Odoo module, so its behaviour is tested by these unit tests and the CI jobs
  of section 6.
- **R111. `distribution/CLEANROOM.md`** follows the template in
  `standards/clean-room.md` §5. It names this spec and its sources at their commit, the
  spec session, and the implementation sessions. Under "Reused code" it names any lines
  adapted from `odoo/docker` (LGPL-3, keeping its notice).
- **R120. `distribution/README.md`** is a guide for a person who has a fresh Ubuntu
  server and a domain name, and nothing else. It is written in our own words and MUST
  cover, in this order:
  1. **What you get.** The three layers, the profiles (generated from the profile files'
     `title` and `description`), and what is out of scope (no migration from other
     editions).
  2. **Requirements.** Ubuntu Server 24.04 LTS or 26.04 LTS, 64-bit x86. At least 2
     vCPU, 4 GB RAM and 40 GB disk for up to 10 users (our design). A DNS A/AAAA record
     for the domain pointing at the server. Inbound ports 80 and 443 open.
  3. **Install Docker Engine** from Docker's own apt repository, with a link to Docker's
     page. It says that published ports bypass `ufw`, and that only the proxy publishes
     any.
  4. **Get the suite:** `git clone`, then `git checkout` of a named commit or tag of
     `19.0`.
  5. **Create secrets:** one command per file in `distribution/secrets/`, using
     `openssl rand -base64 33`, then `chmod 600`.
  6. **Configure** `distribution/.env` from `.env.example`. At least `SUITE_DOMAIN`,
     `SUITE_TLS`, `SUITE_DB_NAME` and `SUITE_ADMIN_LOGIN` must be set.
  7. **Build and initialise:** `docker compose build`, `docker compose up -d db`,
     `docker compose run --rm odoo install --profile <name>...`.
  8. **Start:** `docker compose up -d`, then the login URL and
     `docker compose exec odoo suitectl health --url https://<domain>`.
  9. **Mail:** the SMTP settings.
  10. **Backups:** where they are; copying `./backups` off the server (an example with
      `rsync` to another host); a restore drill into a second, throw-away project with
      `--copy --neutralize`.
  11. **Updating:** `git pull` to a newer commit or tag, `docker compose build`,
      `docker compose up -d`. The automatic pre-upgrade backup and the upgrade happen on
      start. Read `docker compose logs odoo` to follow them.
  12. **Adding a profile later:**
      `docker compose run --rm odoo install --profile <name>`.
  13. **Rolling back a failed update** (R82).
  14. **PostgreSQL major upgrade** (R92).
  15. **Security checklist**, in our words, from the facts in the sources. Strong unique
      passwords, never `admin`. No demo data on an internet-facing server. Database
      listing is off, and the manager is blocked at the proxy. The database role is not
      a superuser. Keep the host updated. Restrict SSH.
  16. **Troubleshooting:** what each `suitectl` exit code means (R40), and where the
      logs are.
  17. **Licences:** the suite is LGPL-3 and includes AGPL-3 OCA modules. AGPL-3 §13
      applies when users reach a modified AGPL module over a network. The image carries
      the source of every module, and `/opt/suite/LICENSES.json` lists them.

  Every command in the README MUST be copy-pasteable. Placeholders are written
  `<like-this>`, and the text says what to put in each.

---

## Data

The distribution stores no new Odoo models. It keeps:

- **System parameters** (`ir.config_parameter`, Community):
  - `suite.profiles`: comma-separated profile names (R26);
  - `web.base.url`, `web.base.url.freeze` and `report.url` (R74);
  - the checksums that `click-odoo-update` stores (R75, R80). The tool owns their key.
- **Files in the image:** `/opt/suite/pins.json` (R14), `/opt/suite/LICENSES.json`
  (R35), `/etc/suite/odoo.conf` (R41, generated at start, not persisted).
- **Backups:** a directory per backup with `db.dump`, `filestore.tar.gz` and
  `manifest.json` (R84), and `last-run.json` for each database (R87).
- **Repository files:** the catalogue, profiles, lock, unreleased pins and the files of
  the "Files this spec creates" table.

Example catalogue entries (TOML):

```toml
[module.l10n_do_ecf]
source = "suite"
licence = "LGPL-3"
covers = "Issue Dominican e-CF to DGII"

[module.account_financial_report]
source = "oca"
repo = "OCA/account-financial-reporting"
licence = "AGPL-3"

[module.date_range]
source = "oca"
repo = "OCA/server-ux"
licence = "LGPL-3"
dependency_only = true

[module.automation_oca]
source = "oca-unreleased"
repo = "OCA/automation"
licence = "AGPL-3"
```

Example profile:

```toml
name = "do-accounting"
title = "Dominican accounting"
description = "Accounting for a Dominican company: e-CF issuing and receiving, DGII 606/607 files, and OCA financial reports."
country = "DO"
modules = ["account", "l10n_do", "l10n_do_ecf", "l10n_do_ecf_receiver", "l10n_do_dgii_formats",
           "account_financial_report", "mis_builder", "account_reconcile_oca",
           "account_asset_management", "partner_statement"]
```

(The OCA addon `date_range` lives in `OCA/server-ux` and is LGPL-3 according to its PyPI
metadata. The implementer confirms each `repo` and `licence` from the wheel's metadata
and manifest.)

---

## Acceptance tests

Tests 1–12, 17, 19–21 and 28 are pytest tests on fixture files (R110). The others run in
CI (section 6) or by hand, as stated. Fixture profiles and catalogues live in
`scripts/tests/fixtures/`.

1. **(R21, R22, R23) Resolution and order.** Fixture: `base` (modules `base`, `web`),
   `sales` (`requires = ["inventory"]`, modules `sale_management`), `inventory` (modules
   `stock`), all in the catalogue as `community`. `suitectl profiles show sales` prints
   exactly `base`, `sale_management`, `stock`, `web`, one per line, and exits 0.
2. **(R22) Cycle.** As test 1, but `inventory` gets `requires = ["sales"]`.
   `suitectl profiles show sales` exits 2, and its stderr contains
   `cycle: sales -> inventory -> sales`.
3. **(R22) Unknown module and conflicting country.** Profile `x` lists `no_such_module`:
   `profiles show x` exits 2 with `no catalogue entry: no_such_module`. Profile `a` has
   `country = "DO"` and `b` has `country = "MX"`: `profiles show a b` exits 2 with
   `conflicting country: a=DO, b=MX`.
4. **(R23) JSON list.** For the fixture of test 1, `suitectl profiles list --json`
   prints `["base","inventory","sales"]`.
5. **(R42, R44) Rendered configuration.** Environment: `PGPASSWORD=pg-secret-1`,
   `SUITE_DB_NAME=acme.prod`, `SUITE_ADMIN_PASSWD=master-pass-123456`,
   `SUITE_DOMAIN=erp.example.com`, `SUITE_WORKERS=3`. The rendered file contains
   `db_password = pg-secret-1`, `db_name = acme.prod`, `dbfilter = ^acme\.prod$`,
   `workers = 3`, `proxy_mode = True`, `list_db = False`, `gevent_port = 8072` and
   `with_demo = False`. Its mode is `0600`. `suitectl config` shows `db_password = ***`
   and `admin_passwd = ***`.
6. **(R44) Workers.** With `SUITE_WORKERS=auto` and 2 available CPUs (mocked),
   `workers = 5`. With 12 CPUs, `workers = 16`. With `SUITE_WORKERS=1`, exit 2 and
   `SUITE_WORKERS must be at least 2`.
7. **(R44) Secrets from files.** `PGPASSWORD_FILE` points to a file containing
   `from-file\n`: the file gets `db_password = from-file`. With both `PGPASSWORD=x` and
   `PGPASSWORD_FILE` set, exit 2 and `set only one of PGPASSWORD and PGPASSWORD_FILE`.
   With `PGUSER=postgres`, exit 2.
8. **(R44) Escape hatch.** `SUITE_EXTRA_OPTIONS_FILE` with `[options]\nlist_db = True\n`
   exits 2 with `SUITE_EXTRA_OPTIONS_FILE may not set list_db`. With
   `[options]\nlimit_time_real_cron = 3600\n`, the rendered file contains
   `limit_time_real_cron = 3600`.
9. **(R5) Missing hash.** A fixture lock where `odoo-addon-mis-builder==19.0.1.2.2.3`
   has no `--hash` line: `check-distribution` exits 1 and prints
   `distribution/requirements.txt:<line>: R5: odoo-addon-mis-builder has no sha256 hash`.
10. **(R6) Wrong series.** A fixture lock line `odoo-addon-queue-job==20.0.1.0.0.5` with
    a hash: exit 1 with `R6: odoo-addon-queue-job==20.0.1.0.0.5 is not a 19.0 version`.
    A fixture where Odoo's requirements pin `lxml==5.2.1` for Python 3.12 and the lock
    has `lxml==6.1.3`: exit 1 with `R6: lxml==6.1.3 differs from Odoo's pin 5.2.1`.
11. **(R8) Unreleased format.** The line
    `odoo-addon-automation_oca @ git+https://github.com/OCA/automation@19.0#subdirectory=automation_oca`
    exits 1 with `R8: not a full commit`. The line with
    `@050bdd1dbf24dd07ba8b0382182dd88e3ad8e210` and a comment above it holding
    `https://github.com/OCA/automation/pull/58` and `remove when released` passes. The
    same line without the comment exits 1 with `R8: no upstream pull request named`.
12. **(R9) Consistency.** The distribution file pins `automation_oca` at `050bdd1d…e210`
    and `test-requirements-unreleased.txt` pins it at
    `0000000000000000000000000000000000000001`: exit 1 with
    `R9: odoo-addon-automation_oca pinned differently for tests and distribution`.
13. **(R30–R35, R102) Image.** CI `build`: the image builds from a clean checkout, and
    `docker run --rm <image> doctor` prints seven `ok` lines and exits 0.
    `docker run --rm <image> version` prints JSON whose `odoo_commit` equals the
    Dockerfile's `ODOO_COMMIT`. `docker run --rm --entrypoint id <image>` prints
    `uid=1001(odoo) gid=1001(odoo)`.
14. **(R70–R76, R103, R104) Install each profile.** CI `install`, for each profile and
    for `all`: install exits 0, checklog passes, and the smoke test passes all 10
    checks. Then
    `psql -tAc "select value from ir_config_parameter where key='suite.profiles'"`
    prints, for entry `do-accounting`, `base,do-accounting`. For
    `select value … key='web.base.url'` it prints `https://suite.test`.
15. **(R72) Silent skip caught.** Hand or integration test: in a test image whose
    catalogue lists `broken_probe`, an addon whose manifest says `"installable": False`,
    `install --profile probe` exits 3 and prints `not installed: broken_probe`.
16. **(R76, R26) Idempotent and additive.** On the database from test 14 (entry `base`):
    `install --profile base` exits 0 and the log shows no module being installed. Then
    `install --profile website` exits 0, `website` is `installed`, and `suite.profiles`
    is `base,website`.
17. **(R85, R86) Retention.** Fixture directory `acme/` holds 16 complete backups
    `20261101T023000Z` … `20261116T023000Z`, 4 backups `…-pre-upgrade`, one
    `.20261117T023000Z.partial/`, and a file `notes.txt`. A new backup at
    `20261117T023000Z` with `SUITE_BACKUP_KEEP=14` leaves the 14 newest untagged backups
    (`20261104…` to `20261117…`), the 3 newest `pre-upgrade` backups, the partial
    directory and `notes.txt`.
18. **(R84, R88, R106) Round trip.** CI `backup-restore` as in R106. The partner
    `Backup Probe 7731` and the attachment content `hello suite` survive. The second
    restore without `--force` exits 7.
19. **(R88 step 1) Tampered backup.** Fixture backup whose `db.dump` has one byte
    changed: `restore` exits 4, prints `sha256 mismatch: db.dump`, and runs no
    PostgreSQL command (the test asserts that no subprocess is started).
20. **(R89) Version guard.** Fixture manifest with `"odoo_major_version": "18.0"`: exit
    5 with `backup is from 18.0; this image runs 19.0`.
21. **(R90) Module guard.** Fixture manifest whose `modules` include `zz_missing_one`
    and `aa_missing_two`, neither in the image: exit 6 with
    `modules missing from this image: aa_missing_two, zz_missing_one`.
22. **(R80, R81, R105) Upgrade after a pin change.** CI `upgrade`: the base image
    installs each entry, the new image's `upgrade` exits 0, checklog passes, and the
    smoke test passes. Integration test: right after a fresh install,
    `upgrade --list-only` prints nothing and exits 0. After the image is rebuilt with
    one line changed in a suite module's Python file and no manifest version change, it
    prints that module's name.
23. **(R81 step 1, R82) Failed upgrade keeps a backup.** Integration test with an image
    whose suite module `post_init_hook` raises on update: `upgrade` exits 1 and prints
    `upgrade failed; the pre-upgrade backup is /backups/ci/<time>-pre-upgrade`. That
    directory exists with a valid manifest. Restoring it with the previous image then
    passes the smoke test.
24. **(R43) Serve without database.** `docker compose run --rm odoo serve` on an empty
    PostgreSQL exits 8 and prints
    `database ci does not exist; run: suitectl install --profile <name>`.
25. **(R50, R51, R53) Exposure.** With the stack running,
    `docker compose port odoo 8069` prints nothing, and so does
    `docker compose port db 5432`. From the host,
    `curl -sk --resolve suite.test:443:127.0.0.1 https://suite.test/web/health` returns
    `{"status": "pass"}`. `docker network inspect <project>_backend` shows
    `"Internal": true`.
26. **(R52) Role.**
    `docker compose exec db psql -U postgres -tAc "select rolsuper, rolcreatedb from pg_roles where rolname='odoo'"`
    prints `f|t`.
27. **(R95, R96) Health and status.** With the stack up, `suitectl health --local`
    exits 0. After `docker compose stop db`, it exits 1 and names `db_server_status`.
    `suitectl status --check` exits 1 right after install when no backup exists yet. It
    exits 0 after `suitectl backup`.
28. **(R10, R107) Released unreleased pin.** pytest with a mocked PyPI response listing
    version `19.0.1.0.0` for `odoo-addon-automation-oca`: the check exits 1 with
    `R10: odoo-addon-automation_oca has 19.0 release 19.0.1.0.0; move it to the lock`.
29. **(R120) README walk-through.** By hand, before the implementation PR is marked
    ready. On a fresh Ubuntu 24.04 VM with a test domain, run the README's commands in
    order, with only placeholders replaced. The result is a login page with a valid
    certificate (`SUITE_TLS` set to an email address). The PR records the date, the VM
    size and any deviation. If this was not done, the PR says so (AGENTS.md rule 20).

---

## Integrations

- **PyPI JSON API**, `https://pypi.org/pypi/<name>/json`: version lookups for R10.
  Public and needs no authentication.
- **ACME (RFC 8555)** through Caddy: Let's Encrypt or ZeroSSL issue the certificates
  (R55). It needs ports 80 and 443 reachable, or port 443 alone for the TLS-ALPN
  challenge.
- **GitHub** (`git fetch` by commit) for `odoo/odoo` and unreleased OCA pins, at build
  time only.
- **PostgreSQL** 17: `pg_dump` and `pg_restore` (custom format).
- **Renovate** managers `pip-compile`, `dockerfile`, `docker-compose`, `github-actions`,
  `copier`, and a regex custom manager with the `git-refs` datasource.

---

## Out of scope

- Migrating a database from Odoo Enterprise or Odoo Online. R90 refuses such restores.
- High availability: several Odoo containers, PostgreSQL replication, load balancing.
- Point-in-time recovery (WAL archiving). `pg_dump`'s own documentation says it is not
  the ideal tool for large production databases. A daily logical dump is the baseline
  here.
- Pushing backups off the server automatically. The README describes doing it by hand
  (R120 item 10).
- Publishing images to a registry, tagging releases, and multi-architecture images (see
  Open questions).
- Kubernetes, Helm, systemd units without Docker, and Windows or macOS hosts.
- Choosing the OCA modules of each profile beyond the seed. That is the OCA-replacements
  survey's job.
- Several Odoo databases in one instance. Run one compose project for each.

---

## Open questions

These are also in `.fleet/questions.md` for the maintainer. Each has a default that this
spec already assumes, so implementation can start.

1. **Build from source or from the official image?** Default: from source (section 3.1).
   Alternative: `FROM odoo:19.0-<date>@sha256:…` with `--break-system-packages`.
2. **PostgreSQL major version.** Default: 17 (supported upstream until November 2029).
   Alternative: 18. Its Docker image moves `PGDATA` to `/var/lib/postgresql/18/docker`,
   with the volume at `/var/lib/postgresql`, so R53 changes with it. Odoo 19.0 needs 13
   or later.
3. **Image publishing.** Default: CI builds but never pushes, and self-hosters build
   locally (`docker compose build`). Should the maintainer later publish to
   `ghcr.io/wan03/open-erp-suite`, and with which tags (commit SHA, `19.0`, dated)?
4. **Licences of non-module components.** `standards/licences.md` covers module
   dependencies. It does not list the PostgreSQL Licence (the `db` image) and does not
   say how to treat OS packages inside images (Ubuntu ships GPL-2.0-only programs).
   Default: services and OS packages are aggregated works, not dependencies of our code.
   No change is made to `licences.md`. Python distributions in the virtualenv are
   inventoried (R35) but do not fail the build. Does the maintainer want a `licences.md`
   PR for these?
5. **Automatic upgrade on start.** Default: on (`SUITE_AUTO_UPGRADE=true`), with a
   backup first. Alternative: off, with `serve` refusing to start while updates are
   pending.
6. **Python version.** Default: 3.12 in the image, which is Ubuntu 24.04's Python and
   has its own pin set in Odoo's `requirements.txt`. Module CI keeps the OCA image with
   Python 3.10. Should module CI also run on 3.12?
7. **Unreleased commit retention.** An unreleased pin depends on GitHub keeping the PR
   commit. Default: rely on it, and let the weekly uncached build (R107) detect loss.
   Alternative: mirror such commits into a repository under `wan03`.
8. **arm64.** Default: amd64 only in CI. The Dockerfile keeps the arm64 wkhtmltopdf
   checksum so that arm64 builds can be added later.
9. **Seed profile contents** (R25). Default: as listed. The survey will change the OCA
   parts.
