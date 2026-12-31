# Hollywood Template Discovery Engine

Filmtool includes a local-first, discovery-only catalog and desktop browser for
Hollywood-style editing-template references. The subsystem does not crawl the
web, download or execute assets, alter timelines, or change rendering.

## Desktop gallery

Open **Template Discovery** from the Filmtool desktop toolbar. Import a JSON
catalog to browse references, search by text, filter by genre and rights status,
and inspect provenance, license, resolution, and production metadata. The
gallery's dark preview panel is a synthetic illustrative card, not a frame from
a real film or proof that an asset exists.

## Catalog API

```python
from filmtool.template_discovery import TemplateCatalog, TemplateRecord

catalog = TemplateCatalog()
catalog.add(TemplateRecord(
    id="noir-workflow-01",
    title="Noir lighting and edit reference",
    description="A user-reviewed reference for monochrome noir workflows.",
    categories=("film noir",),
    visual_style=("monochrome", "high contrast"),
    production_category="independent film",
    resolution_tags=("UHD 4K",),
    source_name="Publisher",
    source_url="https://example.org/reference",
    license="unknown",
    rights_status="review_required",
))
catalog.set_favorite("noir-workflow-01")
catalog.set_collection("Noir research", ["noir-workflow-01"])
catalog.save("templates/catalog.json")
```

Catalog schema 1.1 stores records, favorites, and named collections in
deterministic JSON. Save uses a temporary file followed by an atomic replace.
Loading validates every record and fails closed on malformed or corrupted
catalogs; it does not silently discard bad entries. Schema 1.0 is accepted for
records whose metadata remains valid. Legacy approval claims without a
verification record are rejected rather than grandfathered into trusted state.

## Metadata and rights

Records support stable identifiers, description, categories, tags, visual and
editing styles, mood, era, production category, resolution labels, aspect ratio,
frame rate, format, preview reference, source, license, attribution, provenance,
date, version, and optional personal rating.

Rights states are `unknown`, `metadata_only`, `review_required`, `approved`,
`restricted`, `prohibited`, `public_domain_verified`, and
`license_verified`. The three approval states require a matching verification
record containing reviewer, evidence URL, and ISO-8601 verification timestamp.
A source URL, preview, download, resolution label, or search rank is not proof
of permission or technical capability. Rights status is a metadata assertion,
not a legal determination by Filmtool.

## Search and providers

`TemplateCatalog.search` supports combined text, genre, production, resolution,
visual style, mood, era, aspect ratio, rights, and license filters, with
deterministic relevance, name, date, and rating ordering. `LocalCatalogProvider`
implements the provider boundary using only the local catalog. Remote providers
are not enabled or bundled. `build_search_plan` creates bounded GitHub search
URLs but performs no network requests; users decide whether to open them.

## Safety and limitations

- Imported JSON is untrusted data and is validated before catalog construction.
- No imported scripts, binaries, or templates are executed.
- No automatic downloads, unrestricted crawling, or network synchronization.
- No project or timeline mutation is exposed by discovery.
- Resolution and frame-rate labels are metadata only; they do not certify
  decoder, GPU, renderer, export, HDR, or 8K capability.
- The desktop browser currently offers text search, genre and rights filters,
  detail inspection, and JSON import/export. Other catalog filters are exposed
  through the Python API.
- Favorites and collections are local catalog metadata; there is no cloud sync.
