"""
    Helpers to clean emails, websites and company names before matching
"""
import re

# Free-mail providers whose domain says nothing about the company
FREE_EMAIL_DOMAINS = {"gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "aol.com", "icloud.com"}

LEGAL_SUFFIXES = {"inc", "llc", "lp", "ltd", "co", "corp", "corporation",
                  "bv", "sa", "de", "cv", "group"}

def domain_from_email(email):
    """Return the domain part of an email address.

    Example: "test@domain.com" -> "domain.com"

    Args:
        email (str): an email address.

    Returns:
        str | None: the lowercased domain, or None if the email is empty or invalid.
    """
    if not email or "@" not in email:
        return None
    
    domain = email.split("@")[-1].strip().lower()
    if not domain or "." not in domain: # example@
        return None
    
    return domain.strip().lower()

def domain_from_website(website):
    """Return the bare domain from a website URL.

    Example: "https://www.domain.com/about" -> "domain.com"

    Args:
        website (str): a website URL or hostname.

    Returns:
        str | None: the lowercased domain, or None if the website is empty or invalid.
    """
    if not website:
        return None

    domain = website.strip().lower()

    domain = (
        domain
        .removeprefix("https://")
        .removeprefix("http://")
        .removeprefix("www.")
    )

    # keep only the host: cut at the first path "/", query "?", fragment "#" or port ":"
    domain = re.split(r"[/?#:]", domain)[0]

    if "." not in domain:
        return None

    return domain

def is_free_mail(domain):
    """Check whether a domain belongs to a personal email provider (gmail, yahoo, aol, ...).

    Args:
        domain (str): a domain such as "gmail.com".

    Returns:
        bool: True if the domain is a free/personal email provider, else False.
    """
    if not domain:
        return False
    return domain.lower() in FREE_EMAIL_DOMAINS

def normalize_company_name(name):
    """Normalize a company name for matching.

    Lowercases it, turns "&" into "and", removes punctuation and legal
    suffixes (llc, inc, ltd, ...), and collapses whitespace.
    Example: "A&B LLC" -> "a and b"

    Args:
        name (str): the raw company name.

    Returns:
        str: the normalized name, or None if the name is empty.
    """
    if not name:
        return None
    name = (
        name
        .lower()
        .replace("&", " and ")
    )

    name = name.replace(".", "")
    name = re.sub(r"[^a-z0-9 ]", " ", name)
    words = name.split()
    words = [word for word in words if word not in LEGAL_SUFFIXES]

    return " ".join(words) or None


def jaccard_similarity(name_a, name_b):
    """Score how similar two names are by their shared words.

    Jaccard = shared unique words / all unique words across both names.
    Example: "vertex analysis" vs "vertex therapeutics"
             shared {vertex} = 1, all {vertex, analysis, therapeutics} = 3 -> 0.33

    Args:
        name_a (str): first name, already normalized.
        name_b (str): second name, already normalized.

    Returns:
        float: score from 0.0 (no words shared) to 1.0 (same set of words).
    """

    if not name_a or not name_b:
        return 0.0
    a = set(name_a.split())
    b = set(name_b.split())

    intersection = a & b
    union = a | b

    return len(intersection) / len(union)