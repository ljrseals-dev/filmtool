"""Read-only OTIO timeline inventory for acceptance evidence."""
import opentimelineio as otio
def inspect_timeline(timeline):
 rows=[]
 for ti,track in enumerate(timeline.tracks):
  for ci,item in enumerate(track):
   rows.append({"track_index":ti,"track_name":track.name,"item_index":ci,
    "kind":"clip" if isinstance(item,otio.schema.Clip) else "gap" if isinstance(item,otio.schema.Gap) else type(item).__name__,
    "name":getattr(item,"name",""),"duration_seconds":item.duration().to_seconds()})
 return {"name":timeline.name,"track_count":len(timeline.tracks),"items":rows}
