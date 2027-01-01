"""The reading child process (spec R14, R15, R16).

Run as a script, never imported by Odoo:

    python -I child.py <cpu seconds> <memory MiB> <max pages> <max chars>

It takes the file's bytes on standard input and writes one JSON object on
standard output:

    {"pages": [[line, ...], ...], "page_count": n, "encrypted": false,
     "text_cut": false}

or {"error": "too_complex" | "unreadable_file"}. It sets its own resource
limits before it reads anything, imports what it needs, and then refuses, for
the rest of its life, to open files, sockets or other processes (R14, R67).
"""

import json
import os
import resource
import sys

# Modules the reading needs, imported before the guard is installed. pypdf
# imports some of them lazily; importing them here keeps the guard strict.
PRELOAD = (
    "pypdf",
    "pypdf.filters",
    "pypdf.generic",
    "pypdf._crypt_providers",
    # A protected PDF: cryptography finds its backend at the first decryption
    "cryptography.hazmat.backends.openssl",
    "pypdf._text_extraction",
    "pypdf._cmap",
    "pypdf._text_extraction._text_extractor",
    "pypdf._codecs",
    "zlib",
    "unicodedata",
    "encodings.cp1252",
    "encodings.latin_1",
    "encodings.utf_16_be",
    "encodings.utf_16",
)
# Audit events refused once the guard is on (R14: no files, no sockets, no
# other process).
REFUSED_EVENTS = (
    "socket.",
    "subprocess.",
    "os.system",
    "os.exec",
    "os.fork",
    "os.forkpty",
    "os.posix_spawn",
    "os.spawn",
    "os.startfile",
    "os.remove",
    "os.rename",
    "os.rmdir",
    "os.mkdir",
    "os.chmod",
    "os.chown",
    "os.link",
    "os.symlink",
    "os.truncate",
    "os.putenv",
    "os.listdir",
    "os.scandir",
    "shutil.",
    "urllib.",
    "http.",
    "ftplib.",
    "smtplib.",
    "ctypes.",
    "webbrowser.",
)


class Refused(Exception):
    pass


def set_limits(cpu_seconds, memory_mib):
    """R14: CPU and address space; no file may grow, no core dump, no child."""
    resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds))
    memory = memory_mib * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def install_guard():
    """After this call, opening any file (for reading or writing), creating a
    socket or starting a process raises Refused. Python's own modules may
    still be imported, read-only, from where Python was installed."""
    allowed_roots = tuple(
        os.path.realpath(path) + os.sep
        for path in {sys.prefix, sys.base_prefix, sys.exec_prefix}
        | {p for p in sys.path if p and "site-packages" in p}
    )

    def hook(event, args):
        if event == "open":
            path, mode = args[0], args[1] if len(args) > 1 else "r"
            writing = isinstance(mode, str) and any(c in mode for c in "wax+")
            if isinstance(mode, int) or writing or not isinstance(path, str):
                # os.open (integer flags) and file descriptors are refused.
                raise Refused(f"open {path!r}")
            real = os.path.realpath(path)
            if not (
                real.startswith(allowed_roots) and real.endswith((".py", ".pyc", ".so"))
            ):
                raise Refused(f"open {path!r}")
            return
        if event.startswith(REFUSED_EVENTS):
            raise Refused(event)

    sys.addaudithook(hook)


def read_pdf(data, max_pages, max_chars):
    """R15, R16: the first pages' text with pypdf's default extraction, each
    page normalised."""
    import io

    import normalise
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data), strict=False)
    if reader.is_encrypted:
        try:
            decrypted = reader.decrypt("")
        except Exception:  # pylint: disable=broad-except
            decrypted = 0
        if not decrypted:
            return {"pages": [], "page_count": 0, "encrypted": True}
    page_count = len(reader.pages)
    pages = []
    used = 0
    text_cut = False
    for index in range(min(page_count, max_pages)):
        text = reader.pages[index].extract_text() or ""
        lines = normalise.normalise_page(text)
        kept = []
        for line in lines:
            if used + len(line) > max_chars:
                line = line[: max_chars - used]
                text_cut = True
            if line:
                kept.append(line)
                used += len(line)
            if text_cut:
                break
        pages.append(kept)
        if text_cut:
            break
    return {
        "pages": pages,
        "page_count": page_count,
        "encrypted": False,
        "text_cut": text_cut,
    }


def main(argv):
    cpu_seconds, memory_mib, max_pages, max_chars = (int(a) for a in argv[1:5])
    set_limits(cpu_seconds, memory_mib)
    for name in PRELOAD:
        try:
            __import__(name)
        except ImportError:
            # Not every pypdf release has every module; the guard then refuses
            # a lazy import, and the file is reported unreadable.
            continue
    # Isolated mode (-I) leaves our own directory out of the path.
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import normalise  # noqa: F401  (sibling module, imported before the guard)

    data = sys.stdin.buffer.read()
    install_guard()
    try:
        result = read_pdf(data, max_pages, max_chars)
    except MemoryError:
        result = {"error": "too_complex"}
    except RecursionError:
        result = {"error": "too_complex"}
    except Exception:  # pylint: disable=broad-except
        # Any error of a damaged or hostile file only means it is unreadable.
        result = {"error": "unreadable_file"}
    sys.stdout.write(json.dumps(result))
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
