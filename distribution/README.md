# Running open-erp-suite on your own server

This guide takes you from a fresh Ubuntu server and a domain name to a running
open-erp-suite instance with HTTPS, daily backups and safe updates. Every command can be
copied as it is. Text written `<like-this>` is a placeholder: the sentence before the
command says what to put there.

## 1. What you get

The suite has three layers:

1. **Odoo Community 19.0**, unchanged, at one pinned commit;
2. a pinned set of **OCA modules** (Odoo Community Association), installed from their
   released packages;
3. **the suite's own modules** from this repository, for what no open project covers yet
   (Dominican e-CF electronic invoicing, DGII reports, marketing journeys).

Everything runs in four containers: PostgreSQL 17, the suite server, a Caddy reverse
proxy that gets and renews the HTTPS certificate, and a backup scheduler.

You choose what to install with **profiles**. You can combine them, and add one later.

<!-- profiles:start (generated from distribution/profiles; R120) -->

- **`base`** (Base): The core every instance has: the web client, discussion and contacts.
- **`crm-marketing`** (CRM and marketing): Leads and opportunities, email and SMS marketing, and marketing journeys that act on contacts over time.
- **`do-accounting`** (Dominican accounting): Accounting for a company in the Dominican Republic: e-CF issuing and receiving, DGII 606-609 files, and the OCA reports, reconciliation, assets, budgets and follow-ups that fill the gaps of Community's Invoicing.
- **`inventory`** (Inventory): Warehouses and transfers, with OCA quality checks, links between receipts and bills, product barcodes and grouped counts. It does not install Manufacturing.
- **`sales`** (Sales): Quotations and orders, with OCA recurring contracts, commissions and sales reports.
- **`website`** (Website and shop): The website builder, with the OCA additions a business-to-business shop commonly needs: hidden prices, prices with and without tax, a required tax number at checkout, brands and stock shown.

<!-- profiles:end -->

Out of scope: moving a database from another edition of Odoo or from Odoo's hosted
service. The suite refuses to restore a database that uses modules it does not ship.
High availability and several databases per instance are out of scope too: run one
instance per company.

## 2. Requirements

- Ubuntu Server 24.04 LTS or 26.04 LTS, 64-bit x86.
- For up to 10 users: 2 vCPU, 4 GB RAM and 40 GB of disk. Add memory and CPUs for more
  users.
- A domain name, for example `erp.example.com`, with a DNS A record (and AAAA record if
  the server has IPv6) pointing at the server.
- Inbound TCP ports 80 and 443 open, and UDP 443 for HTTP/3. Port 80 is needed to get
  the certificate.

## 3. Install Docker Engine

Install Docker Engine and its Compose plugin from Docker's own apt repository, following
Docker's page for Ubuntu: https://docs.docker.com/engine/install/ubuntu/

Then check both:

```sh
sudo docker version
sudo docker compose version
```

A port that a container publishes bypasses the host firewall (`ufw`): Docker writes its
own firewall rules. That is why only the proxy publishes ports (80 and 443). The suite
server and PostgreSQL stay on Docker's internal networks.

The commands below use `sudo docker`. If you added your user to the `docker` group, you
can drop `sudo`.

## 4. Get the suite

Clone the repository and check out a named commit or tag of branch `19.0`. Replace
`<commit-or-tag>` with the version you want to run.

```sh
git clone https://github.com/wan03/open-erp-suite.git
cd open-erp-suite
git checkout <commit-or-tag>
cd distribution
```

All further commands run in this `distribution` directory.

## 5. Create secrets

Each secret is one file in `secrets/`. Create them with random values:

```sh
mkdir -p secrets
chmod 700 secrets
for name in pg_superuser_password pg_odoo_password admin_passwd admin_password; do
    openssl rand -base64 33 > "secrets/${name}"
done
touch secrets/smtp_password
chmod 644 secrets/*
```

- `pg_superuser_password`: PostgreSQL's superuser. Only the database container uses it.
- `pg_odoo_password`: the database role `odoo` that the suite uses. It is not a
  superuser.
- `admin_passwd`: the database-manager password of Odoo.
- `admin_password`: the password of the first user. You log in with it.
- `smtp_password`: your mail server's password; leave the file empty if there is none.

The directory is readable only by you (`chmod 700`). The files themselves are readable
(`chmod 644`) because the containers run as different users (PostgreSQL as uid 999, the
suite as uid 1001) and must read them through Docker's secret mounts.

To read the first user's password later:

```sh
cat secrets/admin_password
```

## 6. Configure

Copy the example settings and edit them:

```sh
cp .env.example .env
nano .env
```

Set at least:

- `SUITE_DOMAIN`: your domain, without `https://`, for example `erp.example.com`;
- `SUITE_TLS`: your email address, for the certificate authority's notices (or
  `internal` on a LAN without a public domain);
- `SUITE_DB_NAME`: a short name for the database, for example `erp`;
- `SUITE_ADMIN_LOGIN`: the login of the first user, usually an email address.

Every other setting is explained in `.env.example`. Then create the backup directory; the
suite writes it as uid 1001:

```sh
mkdir -p backups
sudo chown 1001:1001 backups
```

## 7. Build and initialise

Build the image (it takes a while the first time), start the database, and install the
profiles you want. Replace `<profile>` with a profile name from section 1; repeat
`--profile <profile>` for several.

```sh
sudo SUITE_COMMIT="$(git rev-parse HEAD)" docker compose build
sudo docker compose up -d db
sudo docker compose run --rm odoo install --profile <profile>
```

For a Dominican company that uses accounting, sales, inventory and the shop:

```sh
sudo docker compose run --rm odoo install --profile do-accounting --profile sales --profile inventory --profile website
```

`install` sets the company's country from the profile (Dominican Republic for
`do-accounting`) unless you add `--country <code>`, and the language to English unless
you add `--lang <code>` (for example `--lang es_DO`). It never loads demo data unless
you ask for it with `--with-demo`; do not do that on a server that real users will use.

## 8. Start

```sh
sudo docker compose up -d
```

Open `https://<your-domain>/web/login` in a browser and log in with `SUITE_ADMIN_LOGIN`
and the content of `secrets/admin_password`. To check the instance from the server,
replace `<your-domain>` with your domain:

```sh
sudo docker compose exec odoo suitectl health --url https://<your-domain>
sudo docker compose ps
```

## 9. Mail

To send mail, set in `.env` your mail server's `SMTP_HOST`, `SMTP_PORT`, `SMTP_SSL`
(`true` for port 465, `false` for STARTTLS on 587), `SMTP_USER` and `SUITE_EMAIL_FROM`,
and put its password in `secrets/smtp_password`. Then restart the server:

```sh
sudo docker compose up -d odoo
```

## 10. Backups

The `backup` container writes one backup a day at `SUITE_BACKUP_TIME` (UTC) into
`backups/<database>/<time>/`: the database dump, the attached files, and a
`manifest.json` with checksums. It keeps the newest `SUITE_BACKUP_KEEP` (14) daily
backups, plus the three newest backups taken before updates. To take one now:

```sh
sudo docker compose exec odoo suitectl backup --tag manual
```

Backups on the same server do not survive the loss of the server. Copy them elsewhere
regularly, for example with `rsync` over SSH to another machine. Replace
`<user>@<backup-host>` and `<path>`:

```sh
sudo rsync -a --delete backups/ <user>@<backup-host>:<path>/
```

**Practise a restore.** Restore a backup into a second, throw-away project that has its
own database volume, as a copy (new database identity) with outgoing mail and scheduled
actions turned off. Replace `<database>` with `SUITE_DB_NAME` and `<backup-dir>` with a
directory name from `backups/<database>/`:

```sh
mkdir ../restore-drill
cp -r compose.yaml Caddyfile db-init secrets .env ../restore-drill/
cd ../restore-drill
sed -i -e 's/^COMPOSE_PROJECT_NAME=.*/COMPOSE_PROJECT_NAME=restore-drill/' -e 's#^SUITE_BACKUP_HOST_DIR=.*#SUITE_BACKUP_HOST_DIR=../distribution/backups#' .env
sudo docker compose up -d db
sudo docker compose run --rm odoo restore --copy --neutralize /backups/<database>/<backup-dir>
sudo docker compose run --rm odoo status
```

`status` shows the restored database and its profiles. The drill project does not start
its own proxy, because the real instance holds ports 80 and 443. Remove the drill when
you are done; `down -v` deletes the drill's volumes:

```sh
sudo docker compose down -v
cd ../distribution
```

Never run `down -v` in the real `distribution` directory: `-v` deletes the database and
the attached files.

## 11. Updating

Get a newer commit or tag, rebuild, and restart. Replace `<commit-or-tag>`:

```sh
git fetch
git checkout <commit-or-tag>
sudo SUITE_COMMIT="$(git rev-parse HEAD)" docker compose build
sudo docker compose up -d
sudo docker compose logs -f odoo
```

On start, the server compares the files of every installed module with what the
database has seen. If anything changed, it first writes a backup tagged `pre-upgrade`,
then updates the changed modules, then installs modules that your profiles gained. Follow
it in the logs; press Ctrl+C to stop following. Set `SUITE_AUTO_UPGRADE=false` in `.env`
to do it by hand instead with `sudo docker compose run --rm odoo upgrade`.

## 12. Adding a profile later

Replace `<profile>` with the new profile's name:

```sh
sudo docker compose run --rm odoo install --profile <profile>
```

Modules already installed are left as they are. Removing a profile never uninstalls
anything, because that would delete data; the server only lists such modules as a
warning.

## 13. Rolling back a failed update

If an update fails, the server does not start, and the log ends with
`upgrade failed; the pre-upgrade backup is /backups/<database>/<time>-pre-upgrade`.
Go back to the previous version and restore that backup with it. Replace
`<previous-commit-or-tag>` and `<time>`:

```sh
sudo docker compose stop odoo backup
git checkout <previous-commit-or-tag>
sudo SUITE_COMMIT="$(git rev-parse HEAD)" docker compose build
sudo docker compose run --rm odoo restore --force /backups/<database>/<time>-pre-upgrade
sudo docker compose up -d
```

`--force` replaces the half-updated database. The files it had are kept beside the
restored ones, renamed `<database>.replaced-<time>`. Then report the failure, with the
log, as an issue.

## 14. PostgreSQL major upgrade

Minor PostgreSQL updates come with the suite's updates. A new major version (18 and
later) needs a dump and restore, and is never done automatically:

1. take a backup: `sudo docker compose exec odoo suitectl backup --tag before-pg-major`;
2. stop everything: `sudo docker compose down` (without `-v`);
3. change the `db` image in `compose.yaml` to the new major version, and its data volume
   to a new, empty one (rename `pgdata` to, for example, `pgdata18` in both places, and
   follow the new image's documentation for where it keeps its data);
4. start it: `sudo docker compose up -d db`;
5. restore: `sudo docker compose run --rm odoo restore /backups/<database>/<backup-dir>`;
6. start the rest and check: `sudo docker compose up -d`, then the health check of
   section 8.

The old volume stays until you remove it with `sudo docker volume rm <volume>`.

## 15. Security checklist

- Every password is a long random value from `openssl rand`, used only here. Never use
  `admin` or a short password.
- No demo data on a server that faces the internet.
- Database listing and the database manager are off in the suite, and the proxy also
  answers 404 for `/web/database/`.
- The suite connects to PostgreSQL as `odoo`, which is not a superuser, and PostgreSQL is
  not reachable from outside the server.
- Keep the host updated (`sudo apt update && sudo apt upgrade`, or unattended
  upgrades), and the suite updated (section 11).
- Allow SSH with keys only, and from as few places as you can.
- Keep copies of the backups off the server (section 10), and keep `secrets/` and
  `.env` out of anything you share.

## 16. Troubleshooting

`suitectl` ends with one of these exit codes:

| Code | Meaning                                                                    |
| ---- | -------------------------------------------------------------------------- |
| 0    | Success.                                                                   |
| 1    | Odoo or PostgreSQL reported an error; read the log above the message.      |
| 2    | Bad usage or configuration: an unknown option or profile, a bad setting.   |
| 3    | A module that should be installed is not; the message names it.            |
| 4    | A backup is damaged: a file is missing or its checksum does not match.     |
| 5    | The backup comes from another major version of Odoo.                       |
| 6    | The backup needs modules this version of the suite does not have.          |
| 7    | The database already exists; `restore` needs `--force` to replace it.      |
| 8    | The database does not exist yet; run `install` first.                      |
| 9    | PostgreSQL did not answer within `SUITE_DB_WAIT` seconds.                  |

Logs:

```sh
sudo docker compose logs --tail 200 odoo
sudo docker compose logs --tail 200 backup
sudo docker compose logs --tail 200 proxy
sudo docker compose logs --tail 200 db
```

Other useful commands: `sudo docker compose exec odoo suitectl status` (pins, profiles,
pending updates, last backup), `sudo docker compose exec odoo suitectl doctor` (checks
of the image), and `sudo docker compose exec odoo suitectl config` (the server's
configuration, with passwords hidden).

## 17. Licences

The suite's own modules are LGPL-3, like Odoo Community, apart from modules that extend
AGPL-3 OCA modules, which are AGPL-3 themselves. Most OCA modules in the suite are
AGPL-3. AGPL-3 section 13 matters if you modify an AGPL-3 module: users who reach the
modified module over a network must be able to get its source. The image carries the
source of every module it runs, and `/opt/suite/LICENSES.json` in the image lists each
module and Python package with its version and licence:

```sh
sudo docker compose exec odoo cat /opt/suite/LICENSES.json
```
