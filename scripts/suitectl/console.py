"""Output helpers: results on stdout, diagnostics on stderr."""

import sys


def out(text=""):
    sys.stdout.write(f"{text}\n")
    sys.stdout.flush()


def err(text):
    sys.stderr.write(f"{text}\n")
    sys.stderr.flush()


def log(text):
    """A progress line of suitectl itself, on stderr so stdout stays parseable."""
    err(f"suitectl: {text}")
