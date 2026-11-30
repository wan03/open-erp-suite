"""Command line of suitectl (specs/distribution.md R40 and the sections it lists)."""

import argparse
import json
import sys

from suitectl import addons, catalogue, paths, settings
from suitectl.console import err, out
from suitectl.errors import ODOO_ERROR, USAGE, SuiteError


def _parser():
    parser = argparse.ArgumentParser(
        prog="suitectl", description="Operate an open-erp-suite instance."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("serve", help="upgrade if needed, then run the server (R43)")

    install = sub.add_parser("install", help="create or extend the database (R70)")
    install.add_argument("--profile", action="append", required=True, dest="profiles")
    install.add_argument("--country", help="ISO 3166-1 alpha-2 code")
    install.add_argument("--lang", default="en_US")
    install.add_argument("--with-demo", action="store_true")

    upgrade = sub.add_parser("upgrade", help="apply a pin change (R81)")
    upgrade.add_argument("--no-backup", action="store_true")
    upgrade.add_argument("--all", action="store_true", dest="update_all")
    upgrade.add_argument("--list-only", action="store_true")

    backup = sub.add_parser("backup", help="write one backup (R84)")
    backup.add_argument("--tag")

    sub.add_parser("backup-scheduler", help="one backup a day (R87)")

    restore = sub.add_parser("restore", help="restore a backup (R88)")
    restore.add_argument("source", help="backup directory or Odoo dump zip")
    restore.add_argument("--force", action="store_true")
    restore.add_argument("--copy", action="store_true")
    restore.add_argument("--neutralize", action="store_true")
    restore.add_argument("--no-upgrade", action="store_true")

    health = sub.add_parser("health", help="check the server (R95)")
    where = health.add_mutually_exclusive_group(required=True)
    where.add_argument("--local", action="store_true")
    where.add_argument("--url")

    status = sub.add_parser("status", help="instance state as JSON (R96)")
    status.add_argument("--check", action="store_true")

    sub.add_parser("doctor", help="self-check of the image (R34)")
    sub.add_parser("version", help="print /opt/suite/pins.json (R14)")
    sub.add_parser("config", help="print the rendered configuration (R41)")

    profiles = sub.add_parser("profiles", help="list or resolve profiles (R23)")
    profiles_sub = profiles.add_subparsers(dest="profiles_command", required=True)
    listing = profiles_sub.add_parser("list")
    listing.add_argument("--json", action="store_true")
    show = profiles_sub.add_parser("show")
    show.add_argument("names", nargs="+")

    metadata = sub.add_parser(
        "build-metadata", help="(image build only) write pins.json and LICENSES.json"
    )
    metadata.add_argument("--odoo-commit", required=True)
    metadata.add_argument("--suite-commit", required=True)
    return parser


def _profiles(args):
    dist = catalogue.load(paths.distribution_dir())
    if args.profiles_command == "show" and dist.findings:
        # Report resolution problems together with the file problems.
        messages = [str(f) for f in dist.findings]
        try:
            catalogue.resolve(dist, args.names, available=addons.image_modules())
        except SuiteError as exc:
            messages.append(exc.message)
        raise SuiteError(USAGE, "\n".join(messages))
    dist.fail_on_problems()
    if args.profiles_command == "list":
        names = sorted(dist.profiles)
        if args.json:
            out(json.dumps(names, separators=(",", ":")))
        else:
            for name in names:
                out(f"{name}\t{dist.profiles[name].title}")
        return 0
    resolution = catalogue.resolve(dist, args.names, available=addons.image_modules())
    for module in resolution.modules:
        out(module)
    return 0


def _version():
    try:
        pins = json.loads(paths.pins_path().read_text())
    except (OSError, ValueError) as exc:
        raise SuiteError(ODOO_ERROR, f"cannot read {paths.pins_path()}: {exc}") from exc
    out(json.dumps(pins, indent=2, sort_keys=True))
    return 0


def _build_metadata(args):
    from suitectl import image

    dist = catalogue.load(paths.distribution_dir())
    problems = [str(f) for f in dist.findings] + image.check_catalogue(dist)
    image.write_pins(args.odoo_commit, args.suite_commit)
    problems += image.write_licences(dist, args.suite_commit)
    for problem in problems:
        err(problem)
    return 1 if problems else 0


def dispatch(args):
    command = args.command
    if command == "profiles":
        return _profiles(args)
    if command == "version":
        return _version()
    if command == "doctor":
        from suitectl import doctor

        return doctor.doctor()
    if command == "health":
        from suitectl import health

        return health.check(local=args.local, url=args.url)
    if command == "build-metadata":
        return _build_metadata(args)

    cfg = settings.load(for_install=command == "install")
    settings.apply_environment(cfg)
    if command == "config":
        settings.write_config(cfg)
        sys.stdout.write(settings.render(cfg, masked=True))
        return 0
    if command == "serve":
        from suitectl import operations

        return operations.serve(cfg)
    if command == "install":
        from suitectl import operations

        return operations.install(
            cfg, args.profiles, args.country, args.lang, args.with_demo
        )
    if command == "upgrade":
        from suitectl import operations

        return operations.upgrade(cfg, args.no_backup, args.update_all, args.list_only)
    if command == "backup":
        from suitectl import backup

        backup.run_backup(cfg, tag=args.tag)
        return 0
    if command == "backup-scheduler":
        from suitectl import backup

        backup.scheduler(cfg)
        return 0
    if command == "restore":
        from suitectl import restore

        return restore.restore(
            cfg, args.source, args.force, args.copy, args.neutralize, args.no_upgrade
        )
    if command == "status":
        from suitectl import status

        state = status.gather(cfg)
        out(json.dumps(state, indent=2, sort_keys=True))
        if args.check:
            problems = status.problems(state)
            for problem in problems:
                err(f"check: {problem}")
            return 1 if problems else 0
        return 0
    raise SuiteError(USAGE, f"unknown command {command}")


def main(argv=None):
    parser = _parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:  # argparse: bad usage is exit 2 (R40)
        return USAGE if exc.code else 0
    try:
        return dispatch(args)
    except SuiteError as exc:
        err(exc.message)
        return exc.code
    except KeyboardInterrupt:
        return 130
