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

def extract_frame(path, seconds, destination):
    destination=Path(destination)
    destination.parent.mkdir(parents=True,exist_ok=True)
    subprocess.run(["ffmpeg","-y","-v","error","-ss",str(seconds),"-i",str(path),"-frames:v","1",str(destination)],check=True)
    if not destination.is_file() or destination.stat().st_size==0:
        raise AssertionError("frame extraction produced no image")
    return destination

def audio_peak_db(path):
    r=subprocess.run(["ffmpeg","-hide_banner","-i",str(path),"-vn","-af","volumedetect","-f","null","-"],capture_output=True,text=True)
    m=re.search(r"max_volume:\\s*(-?[0-9.]+) dB",r.stderr)
    if not m: raise AssertionError("FFmpeg did not report an audio peak")
    return float(m.group(1))
