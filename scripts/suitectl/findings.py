"""Problems found by the static checks, printed as `file:line: rule: message`."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Finding:
    path: str
    line: int | None
    rule: str
    message: str

    def __str__(self):
        where = self.path if self.line is None else f"{self.path}:{self.line}"
        return f"{where}: {self.rule}: {self.message}"


def line_of(text, needle):
    """1-based number of the first line of `text` containing `needle`, or None."""
    for number, line in enumerate(text.splitlines(), 1):
        if needle in line:
            return number
    return None
