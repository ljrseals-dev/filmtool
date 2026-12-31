import json
import pytest
from filmtool.template_discovery import TemplateCatalog, TemplateRecord, build_search_plan, discovery_sources

def make_record(**overrides):
    values = dict(id="noir-001", title="Classic Noir Reference",
        description="High contrast monochrome film noir edit workflow",
        categories=("film noir", "feature film"), tags=("black and white", "film grain"),
        source_name="Example Archive", source_url="https://example.org/noir",
        license="unknown", rights_status="review_required", resolution_tags=("UHD 4K",))
    values.update(overrides)
    return TemplateRecord(**values)

def test_catalog_add_search_and_order():
    catalog = TemplateCatalog([make_record()])
    assert catalog.search(genre="film noir")[0].id == "noir-001"
    assert catalog.search(resolution="UHD 4K")[0].id == "noir-001"
    assert catalog.records()[0].id == "noir-001"
    with pytest.raises(ValueError):
        catalog.add(make_record())

def test_catalog_round_trip(tmp_path):
    path = tmp_path / "templates.json"
    catalog = TemplateCatalog([make_record()])
    catalog.save(path)
    loaded = TemplateCatalog.load(path)
    assert loaded.get("noir-001") == make_record()
    assert json.loads(path.read_text())["schema_version"] == "1.0"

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

def test_record_validates_rights_and_urls():
    with pytest.raises(ValueError):
        make_record(source_url="file:///etc/passwd")
    with pytest.raises(ValueError):
        make_record(rights_status="free_to_use")

def test_sources_are_not_auto_approved():
    assert discovery_sources()
    assert all(item["license_status"] != "approved" for item in discovery_sources())
