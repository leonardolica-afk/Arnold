"""Browser safety policy (extends the old test_b10_policy.py).

Deliberate change: loopback destinations used to be allowed by default; they now need
an explicit opt-in (Settings → Browser → local test sites), so that is asserted both ways.
"""
from __future__ import annotations

import pytest

from arnold.browser.policy import (ALLOW, APPROVE, DENY, INTERACTIVE, READ_ONLY, action_permission, domain_allowed,
                                   is_private_network, validate_navigation_target)

ALLOWED = ["docs.example.com"]


@pytest.mark.parametrize("url", ["https://docs.example.com/page", "https://api.docs.example.com/x"])
def test_allowed_https_and_subdomains(url):
    assert validate_navigation_target(url, ALLOWED)[0] is True


@pytest.mark.parametrize("url, why", [
    ("https://evil.com/page", "not in the allowed"),
    ("https://docs.example.com.evil.com/", "not in the allowed"),
    ("https://notdocs.example.com/", "not in the allowed"),
    ("javascript:alert(1)", "Unsafe"),
    ("data:text/html,hi", "Unsafe"),
    ("file:///C:/Windows/win.ini", "Unsafe"),
    ("chrome://settings", "Unsafe"),
    ("https://user:pass@docs.example.com", "credentials"),
    ("http://docs.example.com/", "https required"),
    ("docs.example.com", "scheme"),
    ("", "empty"),
    ("http://192.168.1.10/admin", "Private-network"),
    ("http://10.0.0.1/", "Private-network"),
    ("http://169.254.169.254/latest/meta-data", "Private-network"),
    ("http://printer.local/", "Private-network"),
])
def test_blocked_navigation(url, why):
    ok, reason = validate_navigation_target(url, ALLOWED)
    assert ok is False
    assert why.lower() in reason.lower()


def test_no_allowlist_blocks_public_sites():
    ok, reason = validate_navigation_target("https://example.org/", [])
    assert not ok and "No allowed domains" in reason


@pytest.mark.parametrize("url", ["http://localhost:8000", "http://127.0.0.1:5000/x", "http://[::1]:80/"])
def test_loopback_needs_explicit_opt_in(url):
    assert validate_navigation_target(url, ALLOWED)[0] is False
    assert validate_navigation_target(url, ALLOWED, allow_local_fixture=True)[0] is True


def test_private_host_allowed_only_when_listed():
    assert validate_navigation_target("http://nas.local/", ["nas.local"])[0] is True


def test_helpers():
    assert domain_allowed("a.b.example.com", ["*.example.com"])
    assert not domain_allowed("example.com.evil", ["example.com"])
    assert is_private_network("127.0.0.1") and is_private_network("192.168.0.2")
    assert not is_private_network("8.8.8.8")


def link(**extra):
    return {"id": 1, "kind": "click", "tag": "a", "role": "link", "label": "Docs", **extra}


def field(**extra):
    return {"id": 2, "kind": "fill", "tag": "input", "input_type": "text", "label": "Name", **extra}


def test_read_only_allows_reading_actions():
    assert action_permission({"type": "click", "element": 1}, link(), READ_ONLY)[0] == ALLOW
    for kind in ("scroll_down", "go_back", "wait", "navigate"):
        assert action_permission({"type": kind}, None, READ_ONLY)[0] == ALLOW
    expander = {"id": 3, "kind": "click", "tag": "button", "label": "Show more"}
    assert action_permission({"type": "click", "element": 3}, expander, READ_ONLY)[0] == ALLOW


def test_read_only_denies_typing_selecting_and_form_buttons():
    assert action_permission({"type": "type", "element": 2, "text": "x"}, field(), READ_ONLY)[0] == DENY
    select = {"id": 4, "kind": "select", "tag": "select", "options": ["a"], "label": "L"}
    assert action_permission({"type": "select", "element": 4, "text": "a"}, select, READ_ONLY)[0] == DENY
    submit = {"id": 5, "kind": "click", "tag": "button", "label": "Save", "in_form": True, "form_method": "post"}
    assert action_permission({"type": "click", "element": 5}, submit, READ_ONLY)[0] == DENY
    risky = {"id": 6, "kind": "click", "tag": "button", "label": "Delete account"}
    assert action_permission({"type": "click", "element": 6}, risky, READ_ONLY)[0] == DENY


@pytest.mark.parametrize("mode", [READ_ONLY, INTERACTIVE])
def test_always_denied(mode):
    password = field(input_type="password")
    assert action_permission({"type": "type", "element": 2, "text": "hunter2"}, password, mode)[0] == DENY
    upload = {"id": 7, "kind": "click", "tag": "input", "input_type": "file", "label": "Upload"}
    assert action_permission({"type": "click", "element": 7}, upload, mode)[0] == DENY
    download = link(download=True)
    assert action_permission({"type": "click", "element": 1}, download, mode)[0] == DENY
    assert action_permission({"type": "click", "element": 1}, link(disabled=True), mode)[0] == DENY
    assert action_permission({"type": "click", "element": 99}, None, mode)[0] == DENY


def test_interactive_requires_approval_for_consequential_actions():
    assert action_permission({"type": "type", "element": 2, "text": "x"}, field(), INTERACTIVE)[0] == ALLOW
    submit = {"id": 5, "kind": "click", "tag": "button", "label": "Save preferences", "in_form": True,
              "form_method": "post"}
    assert action_permission({"type": "click", "element": 5}, submit, INTERACTIVE)[0] == APPROVE
    enter = field(in_form=True, form_method="post")
    assert action_permission({"type": "press_enter", "element": 2}, enter, INTERACTIVE)[0] == APPROVE
    buy = {"id": 8, "kind": "click", "tag": "button", "label": "Buy now"}
    assert action_permission({"type": "click", "element": 8}, buy, INTERACTIVE)[0] == APPROVE
    search = {"id": 9, "kind": "click", "tag": "button", "label": "Search", "in_form": True, "form_method": "get"}
    assert action_permission({"type": "click", "element": 9}, search, INTERACTIVE)[0] == ALLOW
