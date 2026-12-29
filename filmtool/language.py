"""Explicit language preferences for optional multilingual workflows.

No locale is inferred from the operating system and no translation service is
contacted. Callers must opt in by constructing LanguageSettings(enabled=True).
"""
from __future__ import annotations

from dataclasses import dataclass
import re

_LANGUAGE_TAG = re.compile(r"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$")


def normalize_language_tag(value: str) -> str:
    """Validate and normalize a practical BCP-47 language tag."""
    tag = value.strip().replace("_", "-")
    if not _LANGUAGE_TAG.fullmatch(tag):
        raise ValueError(f"invalid language tag: {value!r}")
    parts = tag.split("-")
    normalized = [parts[0].lower()]
    for part in parts[1:]:
        if len(part) == 2 and part.isalpha():
            normalized.append(part.upper())
        elif len(part) == 4 and part.isalpha():
            normalized.append(part.title())
        else:
            normalized.append(part.lower())
    return "-".join(normalized)


@dataclass(frozen=True)
class LanguageSettings:
    """Language preferences; disabled by default and safe for offline use."""

    enabled: bool = False
    preferred: str = "en"
    captions: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "preferred", normalize_language_tag(self.preferred))
        if self.captions is not None:
            object.__setattr__(self, "captions", normalize_language_tag(self.captions))

    def resolve(self, purpose: str = "general") -> str | None:
        """Return a requested language only when language preferences are enabled."""
        if not self.enabled:
            return None
        if purpose == "captions" and self.captions:
            return self.captions
        return self.preferred
