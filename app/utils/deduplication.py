"""Helpers for handling repeated search results."""

from urllib.parse import urlsplit, urlunsplit


def normalize_url(url: str) -> str:
    """Remove fragments and trailing slashes so equivalent URLs match."""

    parts = urlsplit(url.strip())
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, parts.query, ""))
