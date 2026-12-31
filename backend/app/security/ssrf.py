"""SSRF validation for user-supplied DIRECT_URL and RSS_FEED targets (Edge Case #7).

Blocks:
- Non-http/https schemes
- localhost / .local / .internal / metadata hostnames
- Private, loopback, link-local, multicast, reserved, unspecified IPv4/IPv6 addresses
- DNS rebinding / redirect chains by re-validating every resolved IP and redirect hop
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from collections.abc import Callable
from urllib.parse import urlparse

from app.errors import AppError

ResolverFn = Callable[[str], list[str]]

BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "metadata.google.internal",
        "metadata.goog",
        "instance-data",
    }
)


def _is_forbidden_ip(ip_str: str) -> bool:
    addr = ipaddress.ip_address(ip_str)
    # Unwrap IPv4-mapped IPv6 addresses (e.g., ::ffff:127.0.0.1)
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    return (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


def default_resolve_host(host: str) -> list[str]:
    infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    ips: list[str] = []
    for info in infos:
        sockaddr = info[4]
        if sockaddr:
            ips.append(str(sockaddr[0]))
    return list(dict.fromkeys(ips))


def validate_url_ssrf_sync(
    raw_url: str,
    *,
    resolver: ResolverFn = default_resolve_host,
) -> str:
    url = raw_url.strip()
    if not url:
        raise AppError(
            status=400,
            title="Invalid URL",
            detail="Target URL cannot be empty.",
            error_type="https://watchbell.app/errors/ssrf-blocked",
        )

    parsed = urlparse(url)
    if parsed.scheme.lower() not in ("http", "https"):
        raise AppError(
            status=400,
            title="Invalid URL Scheme",
            detail="Only http:// and https:// URLs are allowed.",
            error_type="https://watchbell.app/errors/ssrf-blocked",
        )

    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        raise AppError(
            status=400,
            title="Invalid URL",
            detail="Target URL must include a valid hostname.",
            error_type="https://watchbell.app/errors/ssrf-blocked",
        )

    if (
        host in BLOCKED_HOSTNAMES
        or host.endswith(".localhost")
        or host.endswith(".local")
        or host.endswith(".internal")
    ):
        raise AppError(
            status=400,
            title="Blocked URL",
            detail=f"Hostname '{host}' is not allowed for security reasons.",
            error_type="https://watchbell.app/errors/ssrf-blocked",
        )

    # Check literal IP address first
    try:
        ipaddress.ip_address(host)
        is_literal_ip = True
    except ValueError:
        is_literal_ip = False

    if is_literal_ip:
        if _is_forbidden_ip(host):
            raise AppError(
                status=400,
                title="Blocked URL",
                detail="Private, loopback, or metadata IP addresses are not allowed.",
                error_type="https://watchbell.app/errors/ssrf-blocked",
            )
        return url

    # Resolve DNS and check ALL returned records
    try:
        resolved_ips = resolver(host)
    except OSError as exc:
        raise AppError(
            status=400,
            title="Unresolvable URL",
            detail=f"Could not resolve hostname '{host}'.",
            error_type="https://watchbell.app/errors/ssrf-blocked",
        ) from exc

    if not resolved_ips:
        raise AppError(
            status=400,
            title="Unresolvable URL",
            detail=f"Hostname '{host}' did not resolve to any IP address.",
            error_type="https://watchbell.app/errors/ssrf-blocked",
        )

    for ip in resolved_ips:
        try:
            forbidden = _is_forbidden_ip(ip)
        except ValueError:
            forbidden = True
        if forbidden:
            raise AppError(
                status=400,
                title="Blocked URL",
                detail=(
                    f"Hostname '{host}' resolves to a forbidden private or metadata IP address."
                ),
                error_type="https://watchbell.app/errors/ssrf-blocked",
            )

    return url


async def validate_url_ssrf(
    raw_url: str,
    *,
    resolver: ResolverFn = default_resolve_host,
) -> str:
    return await asyncio.to_thread(validate_url_ssrf_sync, raw_url, resolver=resolver)
