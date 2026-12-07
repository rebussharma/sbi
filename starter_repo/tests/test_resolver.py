"""Minimum: one true match, one true non-match, one hard case (explained in DECISIONS.md)."""
import pytest

from fabric.extract import load_all
from fabric.resolver import build_account_lookup, resolve


@pytest.fixture(scope="module")
def data():
    return load_all()


@pytest.fixture(scope="module")
def lookup(data):
    return build_account_lookup(data["accounts"])


def find(records, id_field, record_id):
    """Fetch one real record from the data by its id."""
    return next(r for r in records if r[id_field] == record_id)


def test_true_match(data, lookup):
    # GONG-9004 says only "Vertex" (ambiguous), but the customer email domain settles it.
    call = find(data["calls"], "call_id", "GONG-9004")
    match = resolve("gong", call, lookup)
    assert match["account_id"] == "ACC-1005"
    assert match["method"] == "email_domain"
    assert match["confidence"] == 0.95


def test_true_non_match(data, lookup):
    # GONG-9009 is Summit Ridge Partners: no account has that name or domain.
    call = find(data["calls"], "call_id", "GONG-9009")
    match = resolve("gong", call, lookup)
    assert match["account_id"] is None
    assert match["method"] == "no_match"


def test_hard_case_ambiguous_name_with_free_mail(lookup):
    # "Vertex" from a gmail address: the domain proves nothing, and the name fits both
    # Vertex Analytics (ACC-1004) and Vertex Analytica (ACC-1005). A wrong link is
    # worse than no link, so it must stay unresolved.
    ticket = {"ticket_id": "ZD-TEST-1", "org_name": "Vertex",
              "requester_email": "someone@gmail.com"}
    match = resolve("zendesk", ticket, lookup)
    assert match["account_id"] is None
    assert match["method"] == "ambiguous_name"
    assert "ACC-1004" in match["notes"] and "ACC-1005" in match["notes"]


def test_internal_domain_is_ignored(lookup):
    # Our own rep's sbigrowth.com email must not count as customer evidence.
    call = {"call_id": "GONG-TEST-1", "account_free_text": "Summit Ridge Partners",
            "participants": [{"email": "dana.reyes@sbigrowth.com"}]}
    match = resolve("gong", call, lookup)
    assert match["account_id"] is None


def test_two_customer_domains_on_one_call_is_a_conflict(lookup):
    # Emails from two different customers: never pick one, flag the conflict.
    call = {"call_id": "GONG-TEST-2", "account_free_text": "Acme",
            "participants": [{"email": "a@acme.com"}, {"email": "b@kestrel-semi.com"}]}
    match = resolve("gong", call, lookup)
    assert match["account_id"] is None
    assert match["method"] == "domain_conflict"
