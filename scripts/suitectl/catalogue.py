"""The catalogue and the profiles (specs/distribution.md R20-R22).

`load()` reads `modules.toml` and `profiles/*.toml` and records every problem it
finds as a Finding. `resolve()` turns a list of profile names into a module set.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

from suitectl import tomlcompat
from suitectl.errors import USAGE, SuiteError
from suitectl.findings import Finding, line_of

SOURCES = ("community", "oca", "oca-unreleased", "suite")
# R20: the manifest licences allowed by standards/licences.md.
LICENCES = (
    "LGPL-3",
    "AGPL-3",
    "MIT",
    "BSD-2-Clause",
    "BSD-3-Clause",
    "Apache-2.0",
    "ISC",
    "0BSD",
    "PSF-2.0",
)
MODULE_KEYS = {"source", "repo", "licence", "covers", "dependency_only", "python"}
PROFILE_KEYS = {"name", "title", "description", "requires", "modules", "country"}
PROFILE_NAME = re.compile(r"^[a-z][a-z0-9-]{1,30}$")
MODULE_NAME = re.compile(r"^[a-z0-9_]+$")
REPO = re.compile(r"^OCA/[A-Za-z0-9_.-]+$")
COUNTRY = re.compile(r"^[A-Z]{2}$")


@dataclass(frozen=True)
class Module:
    name: str
    source: str
    licence: str
    repo: str | None = None
    covers: str | None = None
    dependency_only: bool = False
    python: tuple = ()


@dataclass(frozen=True)
class Profile:
    name: str
    title: str
    description: str
    modules: tuple
    requires: tuple = ()
    country: str | None = None


@dataclass
class Distribution:
    root: Path
    modules: dict = field(default_factory=dict)
    profiles: dict = field(default_factory=dict)
    findings: list = field(default_factory=list)

    def relative(self, path):
        try:
            return str(path.relative_to(self.root.parent))
        except ValueError:
            return str(path)

    def fail_on_problems(self):
        if self.findings:
            raise SuiteError(USAGE, "\n".join(str(f) for f in self.findings))


def load(dist_dir):
    """Read the catalogue and every profile of `dist_dir`."""
    dist = Distribution(root=Path(dist_dir))
    _load_catalogue(dist)
    _load_profiles(dist)
    return dist


def load_catalogue(dist_dir):
    dist = Distribution(root=Path(dist_dir))
    _load_catalogue(dist)
    dist.fail_on_problems()
    return dist.modules


def _read_toml(dist, path, rule):
    try:
        return tomlcompat.load(path)
    except (OSError, tomlcompat.TOMLDecodeError) as exc:
        dist.findings.append(Finding(dist.relative(path), None, rule, str(exc)))
        return None


def _load_catalogue(dist):
    path = dist.root / "modules.toml"
    data = _read_toml(dist, path, "R20")
    if data is None:
        return
    text = path.read_text()
    rel = dist.relative(path)

    def problem(name, message):
        line = line_of(text, f"[module.{name}]") if name else None
        dist.findings.append(Finding(rel, line, "R20", message))

    extra = set(data) - {"module"}
    if extra:
        problem(None, f"unknown top-level keys: {', '.join(sorted(extra))}")
    for name, entry in sorted(data.get("module", {}).items()):
        if not MODULE_NAME.match(name):
            problem(name, f"{name}: not a technical module name")
        if not isinstance(entry, dict):
            problem(name, f"{name}: not a table")
            continue
        unknown = set(entry) - MODULE_KEYS
        if unknown:
            problem(name, f"{name}: unknown keys {', '.join(sorted(unknown))}")
        source = entry.get("source")
        licence = entry.get("licence")
        repo = entry.get("repo")
        dependency_only = entry.get("dependency_only", False)
        python = entry.get("python", [])
        if source not in SOURCES:
            problem(name, f"{name}: source must be one of {', '.join(SOURCES)}")
        if licence not in LICENCES:
            problem(name, f"{name}: licence {licence} is not allowed")
        if source in ("oca", "oca-unreleased"):
            if not isinstance(repo, str) or not REPO.match(repo):
                problem(name, f"{name}: repo must be OCA/<repository>")
        elif repo is not None:
            problem(name, f"{name}: repo is only for OCA addons")
        if not isinstance(dependency_only, bool):
            problem(name, f"{name}: dependency_only must be true or false")
        elif dependency_only and source != "oca":
            problem(name, f"{name}: dependency_only is only for released OCA addons")
        if not isinstance(python, list) or not all(isinstance(p, str) for p in python):
            problem(name, f"{name}: python must be a list of distribution names")
            python = []
        dist.modules[name] = Module(
            name=name,
            source=source,
            licence=licence,
            repo=repo,
            covers=entry.get("covers"),
            dependency_only=bool(dependency_only),
            python=tuple(python),
        )


def _load_profiles(dist):
    for path in sorted((dist.root / "profiles").glob("*.toml")):
        data = _read_toml(dist, path, "R21")
        if data is None:
            continue
        text = path.read_text()
        rel = dist.relative(path)
        problems = []

        def problem(key, message, problems=problems, text=text, rel=rel):
            line = line_of(text, f"{key} =") if key else None
            problems.append(Finding(rel, line, "R21", message))

        stem = path.stem
        name = data.get("name")
        if not PROFILE_NAME.match(stem):
            problem(None, f"{path.name}: file name is not a valid profile name")
        if name != stem:
            problem("name", f"{path.name}: name must be {stem!r}, not {name!r}")
        unknown = set(data) - PROFILE_KEYS
        if unknown:
            problem(None, f"{path.name}: unknown keys {', '.join(sorted(unknown))}")
        for key in ("title", "description"):
            if not isinstance(data.get(key), str) or not data.get(key).strip():
                problem(key, f"{path.name}: {key} is required")
        modules = data.get("modules")
        if not isinstance(modules, list) or not all(isinstance(m, str) for m in modules):
            problem("modules", f"{path.name}: modules must be a list of names")
            modules = []
        if not modules and stem != "base":
            problem("modules", f"{path.name}: modules may be empty only for base")
        if len(set(modules)) != len(modules):
            problem("modules", f"{path.name}: a module is listed twice")
        requires = data.get("requires", [])
        if not isinstance(requires, list) or not all(isinstance(r, str) for r in requires):
            problem("requires", f"{path.name}: requires must be a list of profiles")
            requires = []
        country = data.get("country")
        if country is not None and (
            not isinstance(country, str) or not COUNTRY.match(country)
        ):
            problem("country", f"{path.name}: country must be ISO 3166-1 alpha-2")
        for module in modules:
            entry = dist.modules.get(module)
            if entry and entry.dependency_only:
                problem(
                    "modules",
                    f"{path.name}: {module} is dependency_only and may not be listed",
                )
        dist.findings.extend(problems)
        dist.profiles[stem] = Profile(
            name=stem,
            title=data.get("title") or "",
            description=data.get("description") or "",
            modules=tuple(modules),
            requires=tuple(requires),
            country=country,
        )


@dataclass(frozen=True)
class Resolution:
    profiles: tuple
    modules: tuple
    country: str | None


def resolve(dist, names, available=None):
    """R22: the closure of `names` under `requires`, plus base, and its modules.

    `available` is the set of modules in the image, or None outside an image.
    Raises SuiteError(2) naming every problem.
    """
    errors = []
    closure = []
    state = {}  # name -> "active" while on the stack, "done" after

    def visit(name, stack):
        if name not in dist.profiles:
            message = f"unknown profile: {name}"
            if message not in errors:
                errors.append(message)
            return
        if state.get(name) == "done":
            return
        if state.get(name) == "active":
            cycle = stack[stack.index(name) :] + [name]
            errors.append("cycle: " + " -> ".join(cycle))
            return
        state[name] = "active"
        for required in dist.profiles[name].requires:
            visit(required, stack + [name])
        state[name] = "done"
        closure.append(name)

    for name in list(names) + ["base"]:
        visit(name, [])
    modules = set()
    for name in closure:
        modules.update(dist.profiles[name].modules)
    for module in sorted(modules):
        if module not in dist.modules:
            errors.append(f"no catalogue entry: {module}")
    countries = {
        name: dist.profiles[name].country
        for name in closure
        if dist.profiles[name].country
    }
    if len(set(countries.values())) > 1:
        pairs = ", ".join(f"{n}={c}" for n, c in sorted(countries.items()))
        errors.append(f"conflicting country: {pairs}")
    if available is not None:
        for module in sorted(modules):
            if module in dist.modules and module not in available:
                errors.append(f"not in the image: {module}")
    if errors:
        raise SuiteError(USAGE, "\n".join(errors))
    country = next(iter(set(countries.values())), None)
    return Resolution(tuple(sorted(closure)), tuple(sorted(modules)), country)
