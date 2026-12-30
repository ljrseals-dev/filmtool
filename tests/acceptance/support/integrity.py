import hashlib,json
from pathlib import Path
def manifest(root):
 root=Path(root); out={}
 for n in ("project.json","timeline.otio"):
  p=root/n; out[n]={"exists":p.is_file(),"sha256":hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None}
 return out
def verify(root):
 m=manifest(root); assert all(x["exists"] for x in m.values()),m
 assert json.loads((Path(root)/"project.json").read_text()).get("name")
 return m
