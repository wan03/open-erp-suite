"""TOML reading: `tomllib` on Python 3.11+ (the image has 3.12), `tomli` before."""

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10, for running the checks on older hosts
    import tomli as tomllib

TOMLDecodeError = tomllib.TOMLDecodeError


def load(path):
    with open(path, "rb") as handle:
        return tomllib.load(handle)
