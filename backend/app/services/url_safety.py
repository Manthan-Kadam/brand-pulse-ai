import ipaddress
import socket
from urllib.parse import urlparse


class UnsafeURLError(ValueError):
    """Raised when a URL is malformed or resolves to a restricted network."""


def normalize_and_validate_url(raw_url: str) -> str:
    """Normalize a user-supplied URL and block private/internal targets (SSRF protection)."""
    candidate = raw_url.strip()
    if not candidate:
        raise UnsafeURLError("Please enter a website URL.")

    if not candidate.startswith(("http://", "https://")):
        candidate = f"https://{candidate}"

    parsed = urlparse(candidate)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise UnsafeURLError("Please enter a valid http:// or https:// website URL.")

    hostname = parsed.hostname
    if not hostname:
        raise UnsafeURLError("Could not determine hostname from URL.")

    lowered = hostname.lower()
    if lowered in {"localhost", "localhost.localdomain"} or lowered.endswith(".local"):
        raise UnsafeURLError("Local or internal hostnames are not permitted.")

    _assert_public_host(hostname)
    return parsed.geturl()


def _assert_public_host(hostname: str) -> None:
    try:
        ip = ipaddress.ip_address(hostname)
        if _is_restricted_ip(ip):
            raise UnsafeURLError("Private or reserved IP addresses are not permitted.")
        return
    except ValueError:
        pass

    try:
        addr_infos = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise UnsafeURLError(f"Could not resolve domain '{hostname}'. Check the URL and try again.") from exc

    if not addr_infos:
        raise UnsafeURLError(f"Could not resolve domain '{hostname}'.")

    for info in addr_infos:
        sockaddr = info[4]
        if not sockaddr:
            continue
        raw_ip = sockaddr[0].split("%")[0]
        try:
            ip = ipaddress.ip_address(raw_ip)
        except ValueError:
            continue
        if _is_restricted_ip(ip):
            raise UnsafeURLError(
                f"Domain '{hostname}' resolves to a restricted network address."
            )


def _is_restricted_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )
