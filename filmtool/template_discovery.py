"""Local-first Hollywood template discovery catalog.

This module stores references and metadata only. It never downloads, installs,
executes, or applies template assets. Imported data is untrusted and rights
approval requires an explicit verification record.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from itertools import product
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Iterable, Mapping, Protocol
from urllib.parse import quote_plus, urlsplit

TEMPLATE_VARIABLES = {
    "genre": ("film noir", "neo-noir", "crime", "thriller", "horror", "science fiction", "fantasy", "action", "adventure", "documentary", "romance", "drama", "western", "historical", "experimental cinema"),
    "production": ("Hollywood feature film", "independent film", "movie trailer", "opening credits", "music video", "concert video", "commercial", "television production", "HDTV broadcast", "streaming production", "short film"),
    "visual_treatment": ("black and white", "Technicolor inspired", "vintage film", "anamorphic", "high contrast", "low key lighting", "film grain", "soft diffusion", "HDR", "retro futuristic"),
    "resolution": ("HD 1080p", "2K", "UHD 4K", "6K", "8K", "HDR10", "HLG", "DCI cinema"),
    "editing_style": ("fast cutting", "slow cinematic pacing", "montage", "match cuts", "cross cutting", "speed ramping", "slow motion", "split screen", "motion graphics"),
    "music": ("orchestral score", "ambient", "hip hop", "R&B", "rock", "electronic", "jazz", "classical", "cinematic sound design"),
}
RIGHTS_STATUSES = frozenset({"unknown", "metadata_only", "review_required", "approved", "restricted", "prohibited", "public_domain_verified", "license_verified"})
APPROVAL_STATUSES = frozenset({"approved", "public_domain_verified", "license_verified"})
SCHEMA_VERSION = "1.1"
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}\Z")
_ASPECT = re.compile(r"(?:[1-9][0-9]{0,2}):(?:[1-9][0-9]{0,2})\Z")
_RESOLUTIONS = frozenset({"SD", "HD 720p", "HD 1080p", "2K", "UHD 4K", "6K", "8K", "HDR10", "HLG", "DCI cinema"})


def _http_url(value: str, field: str) -> None:
    if value == "":
        return
    if not isinstance(value, str) or len(value) > 2048:
        raise ValueError(f"{field} must be a URL no longer than 2048 characters")
    try:
        parsed = urlsplit(value)
        valid = parsed.scheme in {"http", "https"} and bool(parsed.hostname) and not parsed.username and not parsed.password
        _ = parsed.port
    except ValueError:
        valid = False
    if not valid:
        raise ValueError(f"{field} must be an absolute HTTP(S) URL without embedded credentials")


def _strings(value, field: str, *, maximum: int = 64) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple)):
        raise ValueError(f"{field} must be a list or tuple of strings")
    items = tuple(value)
    if len(items) > maximum or any(not isinstance(x, str) or not x.strip() or len(x) > 120 for x in items):
        raise ValueError(f"{field} contains invalid or excessive values")
    return tuple(dict.fromkeys(x.strip() for x in items))


@dataclass(frozen=True)
class VerificationRecord:
    status: str
    reviewer: str
    evidence_url: str
    verified_at: str
    notes: str = ""

    def __post_init__(self):
        if self.status not in APPROVAL_STATUSES:
            raise ValueError("verification status must be an explicit approval status")
        if not isinstance(self.reviewer, str) or not self.reviewer.strip() or len(self.reviewer) > 120:
            raise ValueError("verification reviewer is required")
        if not isinstance(self.notes, str) or len(self.notes) > 1000:
            raise ValueError("verification notes must be text no longer than 1000 characters")
        _http_url(self.evidence_url, "evidence_url")
        if not self.evidence_url:
            raise ValueError("approval requires an evidence URL")
        try:
            datetime.fromisoformat(self.verified_at.replace("Z", "+00:00"))
        except (AttributeError, ValueError) as exc:
            raise ValueError("verified_at must be an ISO-8601 timestamp") from exc


@dataclass(frozen=True)
class TemplateRecord:
    id: str
    title: str
    description: str
    categories: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    source_name: str = ""
    source_url: str = ""
    license: str = "unknown"
    license_url: str = ""
    rights_status: str = "review_required"
    asset_url: str = ""
    format: str = "reference"
    resolution_tags: tuple[str, ...] = ()
    provenance: str = "user_supplied_reference"
    notes: str = ""
    visual_style: tuple[str, ...] = ()
    editing_style: tuple[str, ...] = ()
    mood: tuple[str, ...] = ()
    era: str = ""
    aspect_ratio: str = ""
    frame_rate: str = ""
    production_category: str = ""
    preview_ref: str = ""
    attribution: str = ""
    date_added: str = ""
    version: str = "1"
    rating: float | None = None
    verification: VerificationRecord | None = None

    def __post_init__(self):
        if not isinstance(self.id, str) or not _ID.fullmatch(self.id):
            raise ValueError("template id must be a safe 1-96 character identifier")
        if not isinstance(self.title, str) or not self.title.strip() or len(self.title) > 200:
            raise ValueError("template title is required and must be at most 200 characters")
        if not isinstance(self.description, str) or len(self.description) > 4000:
            raise ValueError("description must be text no longer than 4000 characters")
        for field in ("source_url", "license_url", "asset_url"):
            _http_url(getattr(self, field), field)
        if not isinstance(self.preview_ref, str):
            raise ValueError("preview_ref must be text")
        if self.preview_ref.startswith(("https://", "http://")):
            _http_url(self.preview_ref, "preview_ref")
        elif self.preview_ref and not self.preview_ref.startswith("synthetic:"):
            raise ValueError("preview_ref must be HTTP(S) or a synthetic preview reference")
        if self.rights_status not in RIGHTS_STATUSES:
            raise ValueError("unsupported rights_status")
        if self.verification is not None and not isinstance(self.verification, VerificationRecord):
            raise ValueError("verification must be a VerificationRecord")
        if self.rights_status in APPROVAL_STATUSES:
            if self.verification is None or self.verification.status != self.rights_status:
                raise ValueError("approved rights status requires matching verification evidence")
        for field in ("categories", "tags", "resolution_tags", "visual_style", "editing_style", "mood"):
            object.__setattr__(self, field, _strings(getattr(self, field), field))
        if any(x not in _RESOLUTIONS for x in self.resolution_tags):
            raise ValueError("unsupported resolution metadata value")
        if self.aspect_ratio and not _ASPECT.fullmatch(self.aspect_ratio):
            raise ValueError("aspect_ratio must use integer W:H notation")
        if self.rating is not None and (
            isinstance(self.rating, bool) or not isinstance(self.rating, (int, float))
            or not 0 <= self.rating <= 5
        ):
            raise ValueError("rating must be a number between 0 and 5")
        for field in ("source_name", "license", "format", "provenance", "era", "frame_rate", "production_category", "attribution", "version", "notes"):
            value = getattr(self, field)
            if not isinstance(value, str) or len(value) > 1000:
                raise ValueError(f"{field} must be text no longer than 1000 characters")


@dataclass(frozen=True)
class SearchQuery:
    query: str
    variables: Mapping[str, str]
    source_name: str = ""
    search_url: str = ""


class DiscoveryProvider(Protocol):
    """Provider contract. Implementations return metadata, never executable assets."""
    def search(self, query: str, *, timeout: float = 5.0) -> Iterable[TemplateRecord]: ...


class LocalCatalogProvider:
    def __init__(self, catalog: "TemplateCatalog"):
        self.catalog = catalog

    def search(self, query: str, *, timeout: float = 5.0):
        del timeout
        return self.catalog.search(query)


class TemplateCatalog:
    """Deterministic in-memory catalog with atomic, versioned JSON persistence."""
    def __init__(self, records: Iterable[TemplateRecord] = ()):
        self._records: dict[str, TemplateRecord] = {}
        self._favorites: set[str] = set()
        self._collections: dict[str, set[str]] = {}
        for record in records:
            self.add(record)

    def add(self, record: TemplateRecord):
        if not isinstance(record, TemplateRecord):
            raise TypeError("catalog accepts TemplateRecord instances only")
        if record.id in self._records:
            raise ValueError(f"template already exists: {record.id}")
        self._records[record.id] = record

    def upsert(self, record: TemplateRecord):
        if not isinstance(record, TemplateRecord):
            raise TypeError("catalog accepts TemplateRecord instances only")
        self._records[record.id] = record

    def remove(self, template_id: str) -> TemplateRecord:
        record = self._records.pop(template_id)
        self._favorites.discard(template_id)
        for members in self._collections.values():
            members.discard(template_id)
        return record

    def get(self, template_id: str) -> TemplateRecord:
        return self._records[template_id]

    def records(self):
        return tuple(self._records[key] for key in sorted(self._records))

    def set_favorite(self, template_id: str, favorite: bool = True):
        if template_id not in self._records:
            raise KeyError(template_id)
        (self._favorites.add if favorite else self._favorites.discard)(template_id)

    def favorites(self):
        return tuple(self._records[key] for key in sorted(self._favorites))

    def set_collection(self, name: str, template_ids: Iterable[str]):
        if not isinstance(name, str) or not name.strip() or len(name) > 100:
            raise ValueError("collection name is required and limited to 100 characters")
        members = set(template_ids)
        unknown = members - self._records.keys()
        if unknown:
            raise ValueError("collection references unknown template identifiers")
        self._collections[name.strip()] = members

    def collection(self, name: str):
        return tuple(self._records[key] for key in sorted(self._collections[name]))

    def search(self, query="", *, genre="", production="", resolution="", visual_style="",
               mood="", era="", aspect_ratio="", rights_status="", license="",
               sort="relevance", limit=50):
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        if sort not in {"relevance", "name", "date", "rating"}:
            raise ValueError("unsupported sort order")
        filters = [(x.casefold().strip(), field) for x, field in (
            (genre, "categories"), (production, "production"), (resolution, "resolution_tags"),
            (visual_style, "visual_style"), (mood, "mood"), (era, "era"),
            (aspect_ratio, "aspect_ratio"), (rights_status, "rights_status"), (license, "license")
        ) if x.strip()]
        terms = [x.casefold().strip() for x in (query,) if x.strip()]
        ranked = []
        for record in self._records.values():
            fields = {
                "categories": " ".join(record.categories).casefold(),
                "production": record.production_category.casefold(),
                "resolution_tags": " ".join(record.resolution_tags).casefold(),
                "visual_style": " ".join(record.visual_style).casefold(),
                "mood": " ".join(record.mood).casefold(),
                "era": record.era.casefold(),
                "aspect_ratio": record.aspect_ratio.casefold(),
                "rights_status": record.rights_status.casefold(),
                "license": record.license.casefold(),
            }
            if any(value not in fields[field] for value, field in filters):
                continue
            haystack = " ".join((record.title, record.description, *record.categories, *record.tags,
                                 *record.resolution_tags, *record.visual_style, *record.editing_style,
                                 *record.mood, record.era, record.production_category)).casefold()
            if terms and not all(term in haystack for term in terms):
                continue
            score = sum(5 if term == record.title.casefold() else 3 if term in record.title.casefold() else 1 for term in terms)
            ranked.append((score, record))
        if sort == "relevance":
            ranked.sort(key=lambda item: (-item[0], item[1].id))
        elif sort == "name":
            ranked.sort(key=lambda item: (item[1].title.casefold(), item[1].id))
        elif sort == "date":
            ranked.sort(key=lambda item: (item[1].date_added, item[1].id), reverse=True)
        else:
            ranked.sort(key=lambda item: (item[1].rating if item[1].rating is not None else -1, item[1].id), reverse=True)
        return [record for _, record in ranked[:limit]]

    def to_dict(self):
        return {
            "schema_version": SCHEMA_VERSION,
            "records": [self._record_dict(x) for x in self.records()],
            "favorites": sorted(self._favorites),
            "collections": {name: sorted(ids) for name, ids in sorted(self._collections.items())},
        }

    @staticmethod
    def _record_dict(record):
        data = asdict(record)
        data["categories"] = list(record.categories)
        data["tags"] = list(record.tags)
        data["resolution_tags"] = list(record.resolution_tags)
        data["visual_style"] = list(record.visual_style)
        data["editing_style"] = list(record.editing_style)
        data["mood"] = list(record.mood)
        return data

    def export_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False, sort_keys=True) + "\n"

    def save(self, path):
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        payload = self.export_json()
        fd, temporary_name = tempfile.mkstemp(prefix=destination.name + ".", suffix=".tmp", dir=str(destination.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary_name, destination)
        except Exception:
            try:
                os.unlink(temporary_name)
            except FileNotFoundError:
                pass
            raise

    @classmethod
    def from_json(cls, raw: str):
        try:
            payload = json.loads(raw)
        except (TypeError, json.JSONDecodeError) as exc:
            raise ValueError("invalid catalogue JSON") from exc
        if not isinstance(payload, dict) or payload.get("schema_version") not in {"1.0", SCHEMA_VERSION}:
            raise ValueError("unsupported template catalogue schema")
        raw_records = payload.get("records")
        if not isinstance(raw_records, list) or len(raw_records) > 10000:
            raise ValueError("catalogue records must be a list of at most 10000 entries")
        records = []
        for item in raw_records:
            if not isinstance(item, dict):
                raise ValueError("each catalog record must be an object")
            item = dict(item)
            verification = item.get("verification")
            if verification is not None:
                if not isinstance(verification, dict):
                    raise ValueError("verification metadata must be an object")
                try:
                    item["verification"] = VerificationRecord(**verification)
                except (TypeError, AttributeError) as exc:
                    raise ValueError(f"invalid verification metadata: {exc}") from exc
            for key in ("categories", "tags", "resolution_tags", "visual_style", "editing_style", "mood"):
                item.setdefault(key, [])
                if not isinstance(item[key], list):
                    raise ValueError(f"{key} must be a JSON array")
                item[key] = tuple(item[key])
            try:
                records.append(TemplateRecord(**item))
            except (TypeError, AttributeError) as exc:
                raise ValueError(f"invalid template record: {exc}") from exc
        catalog = cls(records)
        favorites = payload.get("favorites", [])
        collections = payload.get("collections", {})
        if not isinstance(favorites, list) or not isinstance(collections, dict):
            raise ValueError("invalid favorites or collections metadata")
        for item in favorites:
            try:
                catalog.set_favorite(item, True)
            except (KeyError, TypeError) as exc:
                raise ValueError("favorites reference unknown template identifiers") from exc
        for name, ids in collections.items():
            if not isinstance(ids, list):
                raise ValueError("collection members must be arrays")
            try:
                catalog.set_collection(name, ids)
            except (TypeError, KeyError) as exc:
                raise ValueError("collections contain invalid or unknown template identifiers") from exc
        return catalog

    @classmethod
    def load(cls, path):
        try:
            raw = Path(path).read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise ValueError(f"catalogue could not be read safely: {exc}") from exc
        return cls.from_json(raw)


def build_search_plan(selections=None, *, max_queries=100, source=""):
    """Build bounded combinatorial queries without performing network requests."""
    if max_queries < 1 or max_queries > 1000:
        raise ValueError("max_queries must be between 1 and 1000")
    selections = selections or {"genre": ("film noir", "science fiction"), "production": ("Hollywood feature film", "music video"), "visual_treatment": ("high contrast", "anamorphic"), "resolution": ("UHD 4K", "8K")}
    unknown = set(selections) - set(TEMPLATE_VARIABLES)
    if unknown:
        raise ValueError("unknown search variables: " + ", ".join(sorted(unknown)))
    keys, values = sorted(selections), []
    for key in sorted(selections):
        choices = tuple(dict.fromkeys(str(x).strip() for x in selections[key] if str(x).strip()))
        if not choices or any(len(x) > 80 for x in choices):
            raise ValueError(f"variable {key} needs non-empty values of at most 80 characters")
        allowed = {x.casefold() for x in TEMPLATE_VARIABLES[key]}
        if any(x.casefold() not in allowed for x in choices):
            raise ValueError(f"unsupported value for variable {key}")
        values.append(choices)
    plans = []
    for combination in product(*values):
        variables = dict(zip(keys, combination))
        query = " ".join(combination) + " editing template OR project OR workflow"
        url = "https://github.com/search?q=" + quote_plus(query) + "&type=repositories"
        plans.append(SearchQuery(query, variables, source, url))
        if len(plans) >= max_queries:
            break
    return plans


def discovery_sources():
    """Public starting points; none is treated as pre-approved."""
    return (
        {"name": "Vashi Visuals", "url": "https://vashivisuals.com/", "kind": "documented editing workflows", "license_status": "review_required"},
        {"name": "GitHub", "url": "https://github.com/search", "kind": "open-source template and project repositories", "license_status": "per_item_review"},
        {"name": "HyperFrames", "url": "https://hyperframes.10x.studio/", "kind": "motion-template discovery reference", "license_status": "per_item_review"},
    )
