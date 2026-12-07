"""The three answers: generic graph queries over the built graph."""
from datetime import date

import pytest

from fabric import TODAY, build
from fabric.answers import contract_status, q1, q2, q3


@pytest.fixture(scope="module")
def G():
    return build()


# Q1 ------------------------------------------------------------------------

def test_q1_ranks_kestrel_first_and_excludes_non_qualifiers(G):
    ids = [r["account_id"] for r in q1(G)]
    assert ids[0] == "ACC-1010"            # 2 open P1s beats any number of P2s
    assert ids == ["ACC-1010", "ACC-1006", "ACC-1004"]
    assert "ACC-1001" not in ids           # expansion call, but its only ticket is a solved P3
    assert "ACC-1002" not in ids           # open P1s, but no expansion language


# Q2 ------------------------------------------------------------------------

def test_q2_notice_deadline_is_renewal_minus_notice_days(G):
    rows = {r["contract_id"]: r for r in q2(G, TODAY)}
    r = rows["CTR-7001"]                   # renewal 2027-01-14, notice_days 90
    assert r["notice"] == date(2026, 10, 16)
    assert r["days_to_notice"] == 32
    assert r["account_id"] == "ACC-1001"


def test_q2_includes_missed_and_excludes_far_deadlines(G):
    rows = {r["contract_id"]: r for r in q2(G, TODAY)}
    assert rows["CTR-7007"]["days_to_notice"] == -43   # already passed: still listed
    assert "CTR-7009" not in rows                      # renewal 2029: far outside the window


@pytest.mark.parametrize("value", [None, "false", "true", 0, 1])
def test_contract_status_unknown_auto_renew(value):
    # Only real booleans are trusted: "false" is truthy and 1 == True in Python.
    status = contract_status(value, 17, 47, date(2026, 10, 31))
    assert status.startswith("auto-renew unknown")


def test_contract_status_known_auto_renew():
    renewal = date(2026, 10, 31)
    assert "auto-renews" in contract_status(True, 17, 47, renewal)
    assert "no auto-renew" in contract_status(False, 17, 47, renewal)


# Q3 ------------------------------------------------------------------------

def test_q3_lists_unresolved_and_low_confidence_only(G):
    ids = {r["record_id"] for r in q3(G)}
    assert {"GONG-9009", "CTR-7002"} <= ids        # unresolved, and the Northwind Europe contract
    assert "GONG-9004" not in ids                   # email_domain 0.95: confident
