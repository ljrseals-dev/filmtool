import hashlib,json,re,shutil,subprocess
from pathlib import Path
def version(name):
 p=shutil.which(name)
 if not p:return {"available":False}
 r=subprocess.run([p,"-version"],capture_output=True,text=True,check=True)
 return {"available":True,"path":p,"version":r.stdout.splitlines()[0]}
def probe(path):
 r=subprocess.run(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(path)],capture_output=True,text=True,check=True)
 return json.loads(r.stdout)
def pixel(path,sec):
 r=subprocess.run(["ffmpeg","-v","error","-ss",str(sec),"-i",str(path),"-frames:v","1","-vf","scale=1:1","-f","rawvideo","-pix_fmt","rgb24","-"],capture_output=True,check=True)
 assert len(r.stdout)>=3
 return tuple(r.stdout[:3])
def sha256(path):
 h=hashlib.sha256()
 with Path(path).open("rb") as f:
  for b in iter(lambda:f.read(1048576),b""):h.update(b)
 return h.hexdigest()
