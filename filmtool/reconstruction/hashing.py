"""Streaming content hashes. A digest establishes byte integrity, not authenticity."""
from __future__ import annotations
import hashlib
from pathlib import Path

def sha256_file(path: str | Path, *, chunk_size: int = 1024 * 1024) -> str:
    if type(chunk_size) is not int or chunk_size < 4096:
        raise ValueError("chunk_size must be an integer >= 4096")
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()
