"""Machine-readable environment and SHA-256 evidence manifest."""
import hashlib,json,platform,sys
from pathlib import Path
from .media import version
def environment():
 try:
  import opentimelineio
  otio_version=getattr(opentimelineio,"__version__","unknown")
 except Exception: otio_version="unavailable"
 return {"python":sys.version,"platform":platform.platform(),"ffmpeg":version("ffmpeg"),"ffprobe":version("ffprobe"),"opentimelineio":otio_version}
def sha256_manifest(paths,root=None):
 base=Path(root) if root else None; result={}
 for raw in paths:
  p=Path(raw)
  key=str(p.relative_to(base)) if base and p.is_relative_to(base) else str(p)
  if p.is_file():
   h=hashlib.sha256()
   with p.open("rb") as f:
    for block in iter(lambda:f.read(1048576),b""):h.update(block)
   result[key]=h.hexdigest()
 return result
def write_evidence(path,paths,root=None):
 payload={"environment":environment(),"sha256":sha256_manifest(paths,root)}
 Path(path).write_text(json.dumps(payload,indent=2),encoding="utf-8")
 return payload
