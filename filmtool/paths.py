"""Turn a media reference URL (plain path or file://) into a local path."""
from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse
from urllib.request import url2pathname


def media_path(url: str, base: Path | None = None) -> Path:
    if url.startswith("file://"):
        url = url2pathname(urlparse(url).path)
    path = Path(url)
    if base and not path.is_absolute():
        path = Path(base) / path
    return path
