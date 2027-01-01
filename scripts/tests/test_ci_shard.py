"""Tests of scripts/ci-shard: no module's tests are left out of CI or run twice."""

import importlib.machinery
import importlib.util
import subprocess
import sys

import pytest
from conftest import SCRIPTS

SCRIPT = SCRIPTS / "ci-shard"


def load():
    loader = importlib.machinery.SourceFileLoader("ci_shard", str(SCRIPT))
    spec = importlib.util.spec_from_loader("ci_shard", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


SHARD = load()


def run(*args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args], capture_output=True, text=True
    )


@pytest.mark.parametrize("jobs", [1, 2, 5, 7])
def test_every_module_in_exactly_one_job(jobs):
    weights = SHARD.modules()
    placed = [name for shard in SHARD.split(weights, jobs) for name in shard]
    assert sorted(placed) == sorted(weights)
    assert SHARD.problems(weights, jobs) == []


def test_the_jobs_printed_cover_the_repository():
    tags = []
    for job in range(1, 6):
        result = run(str(job), "5")
        assert result.returncode == 0
        tags += result.stdout.strip().split(",")
    assert sorted(tags) == sorted(f"/{name}" for name in SHARD.modules())


def test_a_module_left_out_is_reported(monkeypatch):
    monkeypatch.setattr(SHARD, "split", lambda weights, jobs: [["a"], ["a"]])
    assert SHARD.problems({"a": 1, "b": 1}, 2) == ["a: in 2 jobs", "b: in 0 jobs"]


def test_the_heaviest_are_spread():
    shards = SHARD.split({"big": 9, "large": 8, "s1": 1, "s2": 1}, 2)
    assert all("big" not in shard or "large" not in shard for shard in shards)


@pytest.mark.parametrize("args", [(), ("1",), ("0", "5"), ("6", "5"), ("x", "5")])
def test_wrong_arguments(args):
    assert run(*args).returncode != 0
