"""Weekly check that unreleased pins are released at last (specs/distribution.md R10)."""

import pytest

URL = "https://pypi.org/pypi/odoo-addon-automation-oca/json"


@pytest.fixture
def repo(fixture_copy):
    return fixture_copy("repo")


def test_released_pin_found(repo):
    """R10, R107 (acceptance test 28): a 19.0 release on PyPI fails and names it."""
    from suitectl import distcheck

    requested = []

    def fake_fetch(url):
        requested.append(url)
        return {"releases": {"18.0.1.0.0": [], "19.0.1.0.0": [{}], "20.0.1.0.0": []}}

    findings = distcheck.check_released_pins(repo, fetch_json=fake_fetch)
    assert requested == [URL]
    messages = [str(f) for f in findings]
    assert any(
        "R10: odoo-addon-automation_oca has 19.0 release 19.0.1.0.0; "
        "move it to the lock" in m
        for m in messages
    ), messages


def test_not_released_yet(repo):
    """R10: no 19.0 release means no finding."""
    from suitectl import distcheck

    findings = distcheck.check_released_pins(
        repo, fetch_json=lambda url: {"releases": {"18.0.1.0.0": [{}]}}
    )
    assert findings == []


def test_unknown_on_pypi(repo):
    """R10: a package PyPI does not know yet is simply not released."""
    from suitectl import distcheck

    def not_found(url):
        raise distcheck.NotFound(url)

    assert distcheck.check_released_pins(repo, fetch_json=not_found) == []
