"""Local-first discovery, indexing, and ranking of reusable editing templates.

This module catalogues external template references; it never downloads,
installs, executes, or applies template assets. Search plans are generated for
human-approved search providers and preserve provenance and licensing metadata.
"""
from __future__ import annotations
from dataclasses import asdict, dataclass
from itertools import product
import json
from pathlib import Path
import re
from typing import Iterable, Mapping
from urllib.parse import quote_plus

TEMPLATE_VARIABLES = {
    "genre": ("film noir", "neo-noir", "crime", "thriller", "horror", "science fiction", "fantasy", "action", "adventure", "documentary", "romance", "drama", "western", "historical", "experimental cinema"),
    "production": ("Hollywood feature film", "independent film", "movie trailer", "opening credits", "music video", "concert video", "commercial", "television production", "HDTV broadcast", "streaming production", "short film"),
    "visual_treatment": ("black and white", "Technicolor inspired", "vintage film", "anamorphic", "high contrast", "low key lighting", "film grain", "soft diffusion", "HDR", "retro futuristic"),
    "resolution": ("HD 1080p", "2K", "UHD 4K", "6K", "8K", "HDR10", "HLG", "DCI cinema"),
    "editing_style": ("fast cutting", "slow cinematic pacing", "montage", "match cuts", "cross cutting", "speed ramping", "slow motion", "split screen", "motion graphics"),
    "music": ("orchestral score", "ambient", "hip hop", "R&B", "rock", "electronic", "jazz", "classical", "cinematic sound design"),
}
PUBLIC_DISCOVERY_SOURCES = (
    {"name": "Vashi Visuals", "url": "https://vashivisuals.com/", "kind": "documented editing workflows", "license_status": "review_required"},
    {"name": "GitHub", "url": "https://github.com/search", "kind": "open-source template and project repositories", "license_status": "per_item_review"},
    {"name": "HyperFrames", "url": "https://hyperframes.10x.studio/", "kind": "motion-template discovery reference", "license_status": "per_item_review"},
)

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

    def __post_init__(self):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}", self.id):
            raise ValueError("template id must be a safe 1-96 character identifier")
        if not self.title.strip():
            raise ValueError("template title is required")
        for name, value in (("source_url", self.source_url), ("license_url", self.license_url), ("asset_url", self.asset_url)):
            if value and not value.startswith(("https://", "http://")):
                raise ValueError(f"{name} must be an HTTP(S) URL")
        allowed = {"unknown", "metadata_only", "review_required", "approved", "restricted", "prohibited", "public_domain_verified", "license_verified"}
        if self.rights_status not in allowed:
            raise ValueError("unsupported rights_status")

@dataclass(frozen=True)
class SearchQuery:
    query: str
    variables: Mapping[str, str]
    source_name: str = ""
    search_url: str = ""

class TemplateCatalog:
    """Small JSON catalogue; all operations are local and deterministic."""
    def __init__(self, records: Iterable[TemplateRecord] = ()):
        self._records = {}
        for record in records:
            self.add(record)

    def add(self, record: TemplateRecord):
        if record.id in self._records:
            raise ValueError(f"template already exists: {record.id}")
        self._records[record.id] = record

    def upsert(self, record: TemplateRecord):
        self._records[record.id] = record

    def get(self, template_id: str) -> TemplateRecord:
        return self._records[template_id]

    def records(self):
        return tuple(self._records[key] for key in sorted(self._records))

    def search(self, query="", *, genre="", production="", resolution="", limit=50):
        if limit < 1 or limit > 500:
            raise ValueError("limit must be between 1 and 500")
        terms = [x.casefold() for x in (query, genre, production, resolution) if x.strip()]
        ranked = []
        for record in self._records.values():
            haystack = " ".join((record.title, record.description, *record.categories, *record.tags, *record.resolution_tags)).casefold()
            score = sum(3 if term in record.categories or term in record.resolution_tags else 2 if term in haystack else 0 for term in terms)
            if not terms or score:
                ranked.append((score, record.id, record))
        ranked.sort(key=lambda item: (-item[0], item[1]))
        return [item[2] for item in ranked[:limit]]

    def save(self, path):
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        payload = {"schema_version": "1.0", "records": [asdict(x) for x in self.records()]}
        temporary = destination.with_suffix(destination.suffix + ".tmp")
        temporary.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        temporary.replace(destination)

    @classmethod
    def load(cls, path):
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        if payload.get("schema_version") != "1.0" or not isinstance(payload.get("records"), list):
            raise ValueError("unsupported template catalogue schema")
        records = []
        for item in payload["records"]:
            for key in ("categories", "tags", "resolution_tags"):
                item[key] = tuple(item.get(key, ()))
            records.append(TemplateRecord(**item))
        return cls(records)

def build_search_plan(selections=None, *, max_queries=100, source=""):
    """Build bounded combinatorial queries; defaults cover noir, sci-fi, film, and music video."""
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
    return PUBLIC_DISCOVERY_SOURCES
