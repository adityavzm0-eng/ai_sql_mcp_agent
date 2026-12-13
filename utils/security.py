"""Security utilities: path sandboxing, SSRF-safe URL validation, and secret masking."""

from __future__ import annotations

import ipaddress
import re
import socket
from pathlib import Path
from typing import Iterable, Tuple
from urllib.parse import urlparse


def mask_secrets(text: str) -> str:
    """Mask sensitive credentials, API keys, and passwords from text."""
    if not text:
        return text
    # Mask URL passwords like mysql+pymysql://user:pass@host
    masked = re.sub(r"(://[^:\s/@]+:)([^@\s/]+)(@)", r"\1***\3", text)
    # Mask Bearer/token headers
    masked = re.sub(r"(Bearer\s+)[A-Za-z0-9._\-]+", r"\1***", masked, flags=re.IGNORECASE)
    # Mask Google API keys (AIza...)
    masked = re.sub(r"AIza[0-9A-Za-z\-_]{20,}", "AIza***", masked)
    # Mask GitHub tokens (ghp_, github_pat_, gho_)
    masked = re.sub(r"(gh[pousr]_[A-Za-z0-9_]{10,}|github_pat_[A-Za-z0-9_]{10,})", "gh_***", masked)
    return masked


def validate_safe_path(target_path: str | Path, allowed_dirs: Iterable[Path]) -> Path:
    """Resolve target_path and verify it resides strictly inside one of allowed_dirs."""
    allowed = [Path(d).resolve() for d in allowed_dirs]
    if not allowed:
        raise PermissionError("No allowed directories are configured.")

    raw = Path(target_path)
    candidates = [raw] if raw.is_absolute() else [base / raw for base in allowed]

    for candidate in candidates:
        resolved = candidate.resolve()
        for base in allowed:
            try:
                resolved.relative_to(base)
                return resolved
            except ValueError:
                continue

    raise PermissionError(
        f"Access denied: path '{target_path}' is outside permitted directories."
    )


def _is_disallowed_ip(ip_str: str) -> bool:
    """Return True if an IP address is private, loopback, link-local, multicast, or reserved."""
    try:
        ip_obj = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_fetch_url(
    url: str,
    allowed_domains: Iterable[str] | None = None,
    resolve_dns: bool = True,
) -> Tuple[bool, str]:
    """
    Validate an external URL against scheme, SSRF/IP rules, and domain allowlist.

    Returns (is_valid, reason_or_normalized_url).
    """
    if not url or not isinstance(url, str):
        return False, "URL must be a non-empty string."

    cleaned = url.strip()
    parsed = urlparse(cleaned)

    if parsed.scheme.lower() not in {"http", "https"}:
        return False, f"Disallowed URL scheme '{parsed.scheme}'. Only http and https are permitted."

    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        return False, "URL is missing a valid hostname."

    if hostname in {"localhost", "127.0.0.1", "::1", "0.0.0.0"} or hostname.endswith(".local"):
        return False, f"Access to local/internal hostname '{hostname}' is blocked."

    # Check direct IP literal
    try:
        ipaddress.ip_address(hostname)
        if _is_disallowed_ip(hostname):
            return False, f"Access to private/reserved IP '{hostname}' is blocked."
    except ValueError:
        pass

    domain_list = [d.strip().lower() for d in (allowed_domains or []) if d and d.strip()]
    if domain_list:
        matched = any(
            hostname == domain or hostname.endswith(f".{domain}")
            for domain in domain_list
        )
        if not matched:
            return False, (
                f"Domain '{hostname}' is not in the permitted Fetch allowlist "
                f"({', '.join(domain_list)})."
            )

    if resolve_dns:
        try:
            addr_info = socket.getaddrinfo(hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
            for entry in addr_info:
                ip_addr = entry[4][0]
                if _is_disallowed_ip(ip_addr):
                    return False, f"Resolved IP '{ip_addr}' for '{hostname}' is private or restricted."
        except socket.gaierror as exc:
            return False, f"DNS resolution failed for '{hostname}': {exc}"

    return True, cleaned
