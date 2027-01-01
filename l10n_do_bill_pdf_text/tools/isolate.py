"""Runs the reading child process (spec R14) and checks what it returns.

No Odoo import: the limits and the answers can be tested on their own.
"""

import json
import os
import signal
import subprocess
import sys

CHILD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "child.py")
# Signals a child gets when it goes over a limit: CPU time (SIGXCPU, then
# SIGKILL at the hard limit) and file size (SIGXFSZ).
LIMIT_SIGNALS = (signal.SIGXCPU, signal.SIGKILL, signal.SIGXFSZ)


def child_command(cpu_seconds, memory_mib, max_pages, max_chars):
    """The command line of the child: the same Python in isolated mode (no
    user site, no environment variables), our script, the limits."""
    return [
        sys.executable,
        "-I",
        CHILD,
        str(int(cpu_seconds)),
        str(int(memory_mib)),
        str(int(max_pages)),
        str(int(max_chars)),
    ]


def valid_answer(answer):
    """R14: anything but the expected shape is an invalid answer."""
    if not isinstance(answer, dict):
        return False
    if "error" in answer:
        return answer["error"] in ("too_complex", "unreadable_file", "too_large")
    pages = answer.get("pages")
    if not isinstance(pages, list) or not isinstance(answer.get("page_count"), int):
        return False
    return all(
        isinstance(page, list) and all(isinstance(line, str) for line in page)
        for page in pages
    )


def run(data, cpu_seconds, memory_mib, max_pages, max_chars, command=None):
    """R14: the file's bytes on standard input, JSON on standard output, a
    wall-clock limit of twice the CPU limit.

    :returns: the child's answer, or {"error": "too_complex"} when it went over
        a limit, or {"error": "unreadable_file"} for anything else.
    """
    command = command or child_command(cpu_seconds, memory_mib, max_pages, max_chars)
    try:
        process = subprocess.Popen(  # noqa: S603  (our own script, no shell)
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd="/",
            env={},
            close_fds=True,
        )
    except OSError:
        return {"error": "unreadable_file"}
    try:
        output, errors = process.communicate(data, timeout=2 * cpu_seconds)
    except subprocess.TimeoutExpired:
        process.kill()
        process.communicate()
        return {"error": "too_complex"}
    if process.returncode and -process.returncode in LIMIT_SIGNALS:
        return {"error": "too_complex"}
    if process.returncode:
        if b"MemoryError" in (errors or b""):
            return {"error": "too_complex"}
        return {"error": "unreadable_file"}
    try:
        answer = json.loads(output.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return {"error": "unreadable_file"}
    if not valid_answer(answer):
        return {"error": "unreadable_file"}
    return answer
