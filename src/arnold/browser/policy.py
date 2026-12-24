"""Browser safety policy (pure; shared by the GUI and the browser worker).

Navigation
  * only http/https; never javascript:, data:, file:, chrome:, about: ...
  * no credentials embedded in URLs
  * public sites must use https and match the allowed-domain list
    (exact host or subdomain)
  * loopback addresses only when the task explicitly allows local fixtures
    (tests/benchmarks); other private-network ranges are always blocked

Actions
  * read_only mode: navigate, follow links, scroll, read, go back; no typing,
    selecting or button presses that can change state
  * interactive mode: typing and selecting are allowed; *consequential*
    actions (submitting POST forms, buying, deleting, sending, signing in,
    ...) require the user's explicit approval for that single action
  * always denied: typing into password fields, file uploads, downloads

A browser subprocess is not a security sandbox; this policy plus the typed
action interface (no model-generated code is ever executed) is the boundary.
"""
from __future__ import annotations

import ipaddress
import re
from typing import Iterable, Optional
from urllib.parse import urlparse

UNSAFE_SCHEMES = {"file", "javascript", "data", "ftp", "chrome", "about", "blob", "view-source", "ws", "wss",
                  "chrome-extension", "edge", "devtools"}
LOOPBACK_NAMES = {"localhost", "127.0.0.1", "::1", "[::1]"}

READ_ONLY, INTERACTIVE = "read_only", "interactive"
ALLOW, APPROVE, DENY = "allow", "approve", "deny"

_RISKY_WORDS = re.compile(
    r"(?i)\b(buy|purchase|pay|checkout|check out|order|place order|subscribe|donate|delete|remove|erase|"
    r"send|submit|post|publish|tweet|reply|comment|confirm|sign ?up|register|create account|log ?in|sign ?in|"
    r"log ?out|sign ?out|transfer|book|reserve|apply|upload|share|unsubscribe|accept terms)\b")
_SEARCH_WORDS = re.compile(r"(?i)\b(search|find|go|filter|apply filters?|look ?up|next|previous|more|show)\b")


def _is_loopback(host: str) -> bool:
    host = host.lower().strip("[]")
    if host in LOOPBACK_NAMES:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def is_private_network(hostname: str) -> bool:
    host = (hostname or "").lower().strip("[]")
    if host in LOOPBACK_NAMES or host.endswith(".local") or host.endswith(".internal"):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_unspecified


def domain_allowed(hostname: str, allowed: Iterable[str]) -> bool:
    host = (hostname or "").lower().rstrip(".")
    for entry in allowed or []:
        entry = str(entry).strip().lower().lstrip("*.").rstrip(".")
        if entry and (host == entry or host.endswith("." + entry)):
            return True
    return False


_BARE_SITE = re.compile(r"^(?:localhost|\d{1,3}(?:\.\d{1,3}){3}|(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,63})"
                        r"(?::\d{1,5})?(?:[/?#]\S*)?$", re.I)


def normalize_url(text: str) -> str:
    """A site typed without its scheme ("google.com", "localhost:8000/x") as the URL to open:
    https:// for the web, http:// for this computer. Anything else comes back stripped, for
    ``validate_navigation_target`` to judge (it refuses a URL without a scheme)."""
    url = text.strip() if isinstance(text, str) else ""
    if url.startswith("//"):
        return "https:" + url
    if _BARE_SITE.match(url):
        host = re.split(r"[:/?#]", url, maxsplit=1)[0]
        return ("http://" if _is_loopback(host) else "https://") + url
    return url


def validate_navigation_target(url: str, allowed_origins: list[str],
                               allow_local_fixture: bool = False) -> tuple[bool, str]:
    """``(ok, reason)`` for navigating to ``url``.

    Loopback destinations are denied unless the caller explicitly allows local fixtures
    (the default used to allow them, so a caller that forgot the flag silently opened them).
    """
    if not url or not isinstance(url, str):
        return False, "URL is empty or invalid"
    url = url.strip()
    try:
        parsed = urlparse(url)
    except ValueError as exc:
        return False, f"Malformed URL: {exc}"
    scheme = parsed.scheme.lower()
    if not scheme:
        return False, "URL missing scheme (e.g. https://)"
    if scheme in UNSAFE_SCHEMES:
        return False, f"Unsafe URL scheme blocked: {scheme!r}"
    if scheme not in ("http", "https"):
        return False, f"Unsupported URL scheme: {scheme!r}"
    if parsed.username or parsed.password or "@" in parsed.netloc:
        return False, "URL containing embedded credentials (user:pass@host) is blocked"
    host = parsed.hostname or ""
    if not host:
        return False, "URL has no host"
    if _is_loopback(host):
        if allow_local_fixture:
            return True, ""
        return False, f"Local destination blocked: {host}"
    if is_private_network(host):
        if domain_allowed(host, allowed_origins):
            return True, ""
        return False, f"Private-network destination blocked: {host}"
    if scheme == "http":
        return False, "Insecure http:// is not permitted for public sites (https required)"
    if not allowed_origins:
        return False, "No allowed domains are configured"
    if not domain_allowed(host, allowed_origins):
        return False, f"{host} is not in the allowed domains ({', '.join(allowed_origins)})"
    return True, ""


def action_permission(action: dict, candidate: Optional[dict], mode: str) -> tuple[str, str]:
    """Decide whether a typed action may run: ``(ALLOW|APPROVE|DENY, reason)``.

    ``candidate`` is the observed element the action targets (None for
    page-level actions). Navigation targets are checked separately with
    :func:`validate_navigation_target`.
    """
    kind = action.get("type")
    if kind in ("scroll_down", "scroll_up", "go_back", "wait", "done", "fail", "navigate"):
        return ALLOW, ""
    if candidate is None:
        return DENY, "The action targets an element that is not on the current page."
    if candidate.get("disabled"):
        return DENY, "The element is disabled."
    input_type = (candidate.get("input_type") or "").lower()
    tag = (candidate.get("tag") or "").lower()
    if input_type == "file":
        return DENY, "File uploads are not allowed."
    if kind in ("type", "press_enter") and input_type == "password":
        return DENY, "Arnold never types into password fields."
    label = " ".join(str(candidate.get(k) or "") for k in ("label", "text", "value"))
    if candidate.get("download"):
        return DENY, "Downloads are not allowed."
    if mode != INTERACTIVE:
        if kind == "click" and (tag == "a" or candidate.get("role") in ("link", "tab", "menuitem", "treeitem")):
            if candidate.get("in_form") and candidate.get("form_method") == "post":
                return DENY, "Read-only mode: this control belongs to a form that would submit data."
            return ALLOW, ""
        if kind == "click" and tag in ("button", "summary", "details") and not candidate.get("in_form") \
                and not _RISKY_WORDS.search(label) and input_type not in ("submit",):
            return ALLOW, ""  # expanders, tabs, "show more" buttons outside forms
        return DENY, ("Read-only mode does not allow typing, selecting or pressing form buttons. "
                      "Switch the task to interactive mode to allow it.")
    # interactive mode
    if kind in ("type", "select"):
        return ALLOW, ""
    submits = candidate.get("in_form") and (input_type == "submit" or tag == "button" or kind == "press_enter")
    if submits and candidate.get("form_method") == "post":
        return APPROVE, "This would submit a form that sends data to the site."
    if kind == "click" and _RISKY_WORDS.search(label) and not _SEARCH_WORDS.search(label):
        return APPROVE, f"'{label.strip()[:60]}' looks like a consequential action."
    return ALLOW, ""
