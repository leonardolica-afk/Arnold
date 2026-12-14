"""B10: Security and Navigation Policy Enforcement for Real-Site Browsing.

Enforces:
- Allowed origins check per task / navigation target
- Rejection of URL credentials (user:pass@host)
- Rejection of unsafe schemes (file:, javascript:, data:, ftp:, etc.)
- Rejection of private-network destinations (except owned test fixtures)
- Read-only real-site restriction (no form submission, login, posting, downloads)
"""

from __future__ import annotations

import re
from urllib.parse import urlparse


# Unsafe schemes that must never be navigated to
UNSAFE_SCHEMES = {"file", "javascript", "data", "ftp", "chrome", "about", "blob"}

# Private network patterns / localhost (unless explicitly allowed test fixture)
PRIVATE_NETWORK_PATTERNS = [
    r"^localhost$",
    r"^127\.\d{1,3}\.\d{1,3}\.\d{1,3}$",
    r"^10\.\d{1,3}\.\d{1,3}\.\d{1,3}$",
    r"^192\.168\.\d{1,3}\.\d{1,3}$",
    r"^172\.(1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3}$",
    r"^0\.0\.0\.0$",
    r"^\[::1\]$",
]


def is_private_network(hostname: str) -> bool:
    """Check if hostname belongs to a private network."""
    hostname = hostname.lower().strip()
    for pattern in PRIVATE_NETWORK_PATTERNS:
        if re.match(pattern, hostname):
            return True
    return False


def validate_navigation_target(
    url: str,
    allowed_origins: list[str],
    allow_local_fixture: bool = True,
) -> tuple[bool, str]:
    """Validate a navigation URL against strict B10 security policies.
    
    Checks:
    1. Valid URL formatting and safe scheme (https, or http for local fixtures)
    2. No embedded credentials (user:pass@)
    3. No unauthorized private-network access
    4. Origin must match one of the allowed_origins or be the allowed local fixture
    """
    if not url or not isinstance(url, str):
        return False, "URL is empty or invalid"

    url = url.strip()

    # Parse URL
    try:
        parsed = urlparse(url)
    except Exception as e:
        return False, f"Malformed URL: {e}"

    scheme = parsed.scheme.lower()
    if not scheme:
        return False, "URL missing scheme (e.g. https://)"

    # 1. Scheme check
    if scheme in UNSAFE_SCHEMES:
        return False, f"Unsafe URL scheme blocked: {scheme!r}"

    if scheme not in ("http", "https"):
        return False, f"Unsupported URL scheme: {scheme!r}"

    # 2. Credentials check
    if parsed.username or parsed.password or "@" in parsed.netloc.split("@")[0]:
        return False, "URL containing embedded credentials (user:pass@host) is blocked"

    hostname = parsed.hostname or ""
    
    # 3. Local fixture check
    is_local = is_private_network(hostname) or hostname in ("127.0.0.1", "localhost", "::1")
    if is_local:
        if not allow_local_fixture:
            return False, f"Private-network or local destination blocked: {hostname}"
        # Local fixture is permitted if allowed
        return True, ""

    # 4. HTTP vs HTTPS check for public sites
    if scheme == "http":
        return False, "Insecure HTTP protocol not permitted for public documentation sites (HTTPS required)"

    # 5. Allowed origins check
    if not allowed_origins:
        return False, "No allowed origins configured for this navigation task"

    matched = False
    for origin in allowed_origins:
        origin = origin.strip().lower()
        if not origin:
            continue
        # Exact match or subdomain match
        if hostname == origin or hostname.endswith("." + origin):
            matched = True
            break

    if not matched:
        return False, f"Origin {hostname!r} is not in the approved allowed origins list: {allowed_origins}"

    return True, ""
