import json
import pytest

from filmtool.template_discovery import (
    LocalCatalogProvider, TemplateCatalog, TemplateRecord, VerificationRecord,
    build_search_plan, discovery_sources,
)


def record(identifier="noir-001", **overrides):
    values = dict(
        id=identifier, title="Classic Noir Reference",
        description="High contrast monochrome film noir editing workflow",
        categories=("film noir", "feature film"), tags=("black and white", "film grain"),
        source_name="Example Archive", source_url="https://example.org/noir",
        license="unknown", rights_status="review_required",
        resolution_tags=("UHD 4K",), visual_style=("monochrome", "high contrast"),
        editing_style=("slow cinematic pacing",), mood=("tense",), era="1940s",
        aspect_ratio="16:9", production_category="Hollywood feature film",
        preview_ref="synthetic:noir-001", date_added="2026-12-31", rating=4.5,
    )
    values.update(overrides)
    return TemplateRecord(**values)


def test_add_update_remove_and_lookup():
    catalog = TemplateCatalog([record()])
    assert catalog.get("noir-001").title == "Classic Noir Reference"
    catalog.upsert(record(title="Updated Noir Reference"))
    assert catalog.get("noir-001").title == "Updated Noir Reference"
    removed = catalog.remove("noir-001")
    assert removed.title == "Updated Noir Reference"
    assert catalog.records() == ()


@pytest.mark.parametrize("kwargs", [
    {"id": "../escape"}, {"id": "bad id"}, {"title": " "},
    {"source_url": "file:///etc/passwd"}, {"source_url": "https://user:pass@example.org/x"},
    {"aspect_ratio": "wide"}, {"resolution_tags": ("16K",)},
    {"rights_status": "free_to_use"}, {"preview_ref": "https://user:pass@example.org/preview"},
    {"categories": {"unexpected": "mapping"}},
])
def test_rejects_invalid_records(kwargs):
    with pytest.raises(ValueError):
        record(**kwargs)


def test_approved_rights_require_verification_evidence():
    with pytest.raises(ValueError, match="verification evidence"):
        record(rights_status="license_verified")
    verification = VerificationRecord(
        status="license_verified", reviewer="rights reviewer",
        evidence_url="https://example.org/license", verified_at="2026-12-31T00:00:00Z",
    )
    approved = record(rights_status="license_verified", verification=verification)
    assert approved.verification.evidence_url.endswith("/license")


def test_search_combines_filters_and_ranks_deterministically():
    catalog = TemplateCatalog([
        record(),
        record("space-001", title="Space Opera", categories=("science fiction",),
               visual_style=("anamorphic",), mood=("uplifting",), era="future", rating=2.0,
               production_category="music video", resolution_tags=("8K",)),
        record("noir-002", title="Noir Trailer", date_added="2026-12-30", rating=3.0, mood=("ominous",)),
    ])
    args = dict(query="noir", genre="film noir", resolution="UHD 4K",
                visual_style="monochrome", mood="tense", era="1940s",
                aspect_ratio="16:9", production="Hollywood feature film")
    first = [x.id for x in catalog.search(**args)]
    second = [x.id for x in catalog.search(**args)]
    assert first == second == ["noir-001"]
    assert catalog.search(query="not-present") == []
    assert [x.id for x in catalog.search(sort="name")] == ["noir-001", "noir-002", "space-001"]
    assert catalog.search(sort="rating")[0].id == "noir-001"


def test_favorites_and_collections_round_trip(tmp_path):
    catalog = TemplateCatalog([record(), record("space-001", title="Space Opera")])
    catalog.set_favorite("noir-001")
    catalog.set_collection("My references", ["noir-001", "space-001"])
    path = tmp_path / "nested" / "catalog.json"
    catalog.save(path)
    restored = TemplateCatalog.load(path)
    assert [x.id for x in restored.favorites()] == ["noir-001"]
    assert [x.id for x in restored.collection("My references")] == ["noir-001", "space-001"]
    assert restored.export_json() == catalog.export_json()


def test_invalid_and_corrupted_imports_fail_closed():
    for payload in ("{broken", "[]", json.dumps({"schema_version": "99", "records": []}),
                    json.dumps({"schema_version": "1.1", "records": [{"id": "../x"}]}),
                    json.dumps({"schema_version": "1.1", "records": [], "favorites": ["missing"]}),
                    json.dumps({"schema_version": "1.1", "records": [{"id": "x", "title": "x",
                        "description": "", "verification": {"unexpected": "field"}}]}),
                    json.dumps({"schema_version": "1.1", "records": [], "collections": {"bad": ["missing"]}})):
        with pytest.raises(ValueError):
            TemplateCatalog.from_json(payload)


def test_remove_cleans_favorites_and_collections():
    catalog = TemplateCatalog([record()])
    catalog.set_favorite("noir-001")
    catalog.set_collection("Saved", ["noir-001"])
    catalog.remove("noir-001")
    assert catalog.favorites() == ()
    assert catalog.collection("Saved") == ()


def test_local_provider_and_offline_discovery():
    catalog = TemplateCatalog([record()])
    provider = LocalCatalogProvider(catalog)
    assert [x.id for x in provider.search("noir")] == ["noir-001"]
    assert discovery_sources()
    assert all(item["license_status"] != "approved" for item in discovery_sources())


def test_search_plan_is_bounded_and_deterministic():
    plan = build_search_plan({"genre": ["film noir", "thriller"], "resolution": ["UHD 4K", "8K"]}, max_queries=3)
    assert len(plan) == 3
    assert plan[0].variables == {"genre": "film noir", "resolution": "UHD 4K"}
    assert "github.com/search" in plan[0].search_url


def test_search_plan_rejects_unknown_and_unbounded_inputs():
    with pytest.raises(ValueError):
        build_search_plan({"unknown": ["x"]})
    with pytest.raises(ValueError):
        build_search_plan(max_queries=1001)
    with pytest.raises(ValueError):
        build_search_plan({"resolution": ["16K"]})


def test_catalog_rejects_non_records_and_bad_limits():
    catalog = TemplateCatalog()
    with pytest.raises(TypeError):
        catalog.add({"id": "unsafe"})
    with pytest.raises(ValueError):
        catalog.search(limit=0)
    with pytest.raises(ValueError):
        catalog.search(sort="random")
