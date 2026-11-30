"""Entry point: `python -m suitectl` (specs/distribution.md R40)."""

import sys

from suitectl.cli import main

sys.exit(main(sys.argv[1:]))
