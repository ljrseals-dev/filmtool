"""FCPXML and EDL exchange through OTIO adapter plugins.

Install with: pip install -e '.[interchange]'
Formats carry less than OTIO does; anything known to be lost on export is
listed in StageResult.metadata["warnings"].
"""
from __future__ import annotations

from pathlib import Path

import opentimelineio as otio

from .stage import StageResult

# verb -> (adapter name, pip package)
ADAPTERS = {
    "fcpxml": ("fcpx_xml", "otio-fcpx-xml-adapter"),
    "edl": ("cmx_3600", "otio-cmx3600-adapter"),
}


def _missing(stage: str, fmt: str) -> StageResult | None:
    name, package = ADAPTERS[fmt]
    if name in otio.adapters.available_adapter_names():
        return None
    return StageResult.skipped(stage, reason=f"adapter not installed: {package}")


def _first_timeline(obj):
    """Adapters may return a Timeline or a collection holding one or more."""
    if isinstance(obj, otio.schema.Timeline):
        return [obj]
    found = []
    for child in obj if hasattr(obj, "__iter__") else []:
        found.extend(_first_timeline(child))
    return found


def _losses(timeline, fmt: str) -> list[str]:
    items = [item for track in timeline.tracks for item in track]
    warnings = []
    if any(isinstance(i, otio.schema.Transition) for i in items) and fmt == "fcpxml":
        warnings.append("transitions are not supported by the FCPXML adapter")
    if any("filmtool" in getattr(o, "metadata", {})
           for o in [timeline, *timeline.tracks, *items]):
        warnings.append("filmtool effects and audio chains are not exported")
    return warnings


def import_fcpxml(source: Path, destination: Path) -> StageResult:
    stage = "import-fcpxml"
    if skipped := _missing(stage, "fcpxml"):
        return skipped
    try:
        loaded = otio.adapters.read_from_file(str(source), "fcpx_xml")
        timelines = _first_timeline(loaded)
        if not timelines:
            return StageResult.failed(stage, error="no timeline found in file")
        otio.adapters.write_to_file(timelines[0], str(destination))
    except Exception as e:
        return StageResult.failed(stage, error=f"{type(e).__name__}: {e}")
    warnings = []
    if len(timelines) > 1:
        warnings.append(f"{len(timelines)} timelines found; only the first imported")
    return StageResult.procedural(stage, data=destination, warnings=warnings)


def _export(timeline, destination: Path, fmt: str) -> StageResult:
    stage = f"export-{fmt}"
    if skipped := _missing(stage, fmt):
        return skipped
    try:
        otio.adapters.write_to_file(timeline, str(destination), ADAPTERS[fmt][0])
    except Exception as e:
        return StageResult.failed(stage, error=f"{type(e).__name__}: {e}")
    return StageResult.procedural(
        stage, data=destination, warnings=_losses(timeline, fmt))


def export_fcpxml(timeline, destination: Path) -> StageResult:
    return _export(timeline, destination, "fcpxml")


def export_edl(timeline, destination: Path) -> StageResult:
    """CMX 3600 is limited: timelines with several video tracks will fail."""
    return _export(timeline, destination, "edl")
