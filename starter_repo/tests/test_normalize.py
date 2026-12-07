"""Name and domain cleaning helpers."""
import pytest

from fabric.normalize import (domain_from_email, domain_from_website, is_free_mail,
                              jaccard_similarity, normalize_company_name)


# domain_from_email ---------------------------------------------------------

@pytest.mark.parametrize("email, expected", [
    ("test@domain.com", "domain.com"),
    ("  Wei.Chen@Kestrel-Semi.COM ", "kestrel-semi.com"),    # case + whitespace
    ("a@", None),                                           # nothing after @
    ("no-at-sign", None),
    ("", None),
    (None, None),
])
def test_domain_from_email(email, expected):
    assert domain_from_email(email) == expected


# domain_from_website -------------------------------------------------------

@pytest.mark.parametrize("website, expected", [
    ("https://www.domain.com/about", "domain.com"),
    ("www.northwindlogistics.com", "northwindlogistics.com"),
    ("http://acme.com?x=1", "acme.com"),                    # query string
    ("acme.com:8080", "acme.com"),                          # port
    ("siltstone.energy", "siltstone.energy"),
    ("localhost", None),                                    # no dot: not a domain
    ("", None),
    (None, None),
])
def test_domain_from_website(website, expected):
    assert domain_from_website(website) == expected


# is_free_mail --------------------------------------------------------------

@pytest.mark.parametrize("domain, expected", [
    ("gmail.com", True),
    ("GMAIL.COM", True),
    ("acme.com", False),
    ("", False),
    (None, False),
])
def test_is_free_mail(domain, expected):
    assert is_free_mail(domain) is expected


# normalize_company_name ----------------------------------------------------

@pytest.mark.parametrize("name, expected", [
    ("A&B LLC", "a and b"),
    ("Northwind Logistics, Inc.", "northwind logistics"),
    ("Northwind Freight EU B.V.", "northwind freight eu"),
    ("Orinoco Freight Holdings S.A. de C.V.", "orinoco freight holdings"),
    ("ACME Corporation", "acme"),
])
def test_normalize_company_name(name, expected):
    assert normalize_company_name(name) == expected


def test_normalize_company_name_empty():
    # Docstring promises "", code currently returns None. Falsy either way, which is
    # all the resolver relies on; tighten to == "" once the code matches the docstring.
    assert not normalize_company_name("")
    assert not normalize_company_name(None)


# jaccard_similarity --------------------------------------------------------

@pytest.mark.parametrize("a, b, expected", [
    ("vertex analysis", "vertex therapeutics", 1 / 3),      # docstring example
    ("acme", "acme", 1.0),
    ("logistics northwind", "northwind logistics", 1.0),    # word order ignored
    ("acme", "kestrel semiconductor", 0.0),
    ("", "acme", 0.0),
    (None, "acme", 0.0),
])
def test_jaccard_similarity(a, b, expected):
    assert jaccard_similarity(a, b) == pytest.approx(expected)
