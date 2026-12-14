"""B10: Test Security and Navigation Policy Enforcement."""

import pytest
from src.arnold.browser.policy import validate_navigation_target

def test_policy_navigation_validation():
    # Valid navigation
    allowed = ["docs.example.com"]
    is_valid, _ = validate_navigation_target("https://docs.example.com/page", allowed)
    assert is_valid is True

    # Blocked origin
    is_valid, _ = validate_navigation_target("https://evil.com/page", allowed)
    assert is_valid is False

    # Blocked scheme
    is_valid, _ = validate_navigation_target("javascript:alert(1)", allowed)
    assert is_valid is False

    # Blocked credentials
    is_valid, _ = validate_navigation_target("https://user:pass@docs.example.com", allowed)
    assert is_valid is False

    # Allowed local fixture
    is_valid, _ = validate_navigation_target("http://localhost:8000", allowed)
    assert is_valid is True
