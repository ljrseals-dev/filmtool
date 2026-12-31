# Hollywood Template Discovery Engine

Filmtool's discovery-only subsystem builds bounded, reproducible searches and
maintains a local catalogue of template references. It does not edit timelines,
render media, download or execute templates, install assets, or integrate
Superscope or Brute Genius.

## Search dimensions

Curated variables cover genre, production type, visual treatment,
resolution/delivery, editing style, and music. The build_search_plan function
creates bounded combinations and GitHub repository-search URLs. It makes no
network requests; users choose which queries to open.

## Local catalogue

TemplateCatalog stores metadata and source references in a JSON file. Each
record retains source URL, license, license URL, rights status, format,
resolution tags, provenance, and notes. Unknown or unreviewed rights remain
unapproved. A URL or search result is not evidence that an asset is reusable.

Example:

    from filmtool.template_discovery import TemplateCatalog, TemplateRecord, build_search_plan

    queries = build_search_plan({
        "genre": ["film noir", "science fiction"],
        "production": ["Hollywood feature film", "music video"],
        "resolution": ["UHD 4K", "8K"],
    }, max_queries=8)

    catalog = TemplateCatalog()
    catalog.add(TemplateRecord(
        id="sample-noir-workflow",
        title="Publicly documented noir workflow",
        description="Reference workflow; inspect before reuse.",
        categories=("film noir",),
        source_name="Publisher name",
        source_url="https://example.org/workflow",
        license="unknown",
        rights_status="review_required",
    ))
    catalog.save("templates/catalog.json")

## Current limitations

- Search plans are generated locally; no crawler or external search API is
  bundled and no network request occurs.
- Search results must be manually reviewed and registered.
- No project/timeline import or template application is implemented.
- Resolution labels are discovery metadata, not verified decode/render/export
  capabilities.
- Public discovery starting points are references, not endorsements or
  license approvals. Verify rights, attribution, dependencies, and
  redistribution terms individually.
