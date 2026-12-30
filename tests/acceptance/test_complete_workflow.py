import json
import os
import shutil
from pathlib import Path

import opentimelineio as otio
from filmtool.project import Project
from filmtool.media import ingest_media
from filmtool.renderer import FFmpegRenderer
from .conftest import make_video,clip,FPS,timeline
from .support.media import probe,pixel
from .support.integrity import verify
from .support.evidence import write_evidence


def test_generated_media_edit_render_reopen_and_verify(tmp_path):
 p=Project.create(tmp_path/"film",name="Generated Acceptance",fps=FPS,width=64,height=36)
 red=make_video(tmp_path/"red.mp4","red");blue=make_video(tmp_path/"blue.mp4","blue")
 assert all(x.ok for x in ingest_media(p,[red,blue]))
 p.timeline.tracks[0].append(clip(red))
 upper=otio.schema.Track(name="V2",kind=otio.schema.TrackKind.Video);upper.append(clip(blue));p.timeline.tracks.append(upper)
 p.save();out=tmp_path/"final.mp4"
 r=FFmpegRenderer(prefer_gpu=False).render_part(p.timeline,out,0,20,FPS,64,36,project_dir=p.root)
 assert r.ok,r.error
 q=Project.load(p.root);assert q.status()["clips"]==2
 verify(p.root)
 media=probe(out)
 assert any(s.get("codec_type")=="video" for s in media["streams"])
 sample=pixel(out,.5)
 assert sample[2]>sample[0]

 # CI persists the actual rendered file and a machine-readable verification
 # record. Local runs remain self-contained when the environment variable is
 # absent; no output is written outside pytest's temporary directory.
 evidence_root=os.environ.get("FILMTOOL_EVIDENCE_DIR")
 if evidence_root:
  destination=Path(evidence_root)
  destination.mkdir(parents=True,exist_ok=True)
  rendered=destination/"generated-workflow.mp4"
  shutil.copy2(out,rendered)
  evidence=write_evidence(destination/"render-evidence.json",[rendered],root=destination)
  evidence["render"]={
   "streams":media["streams"],
   "format":media.get("format",{}),
   "pixel_rgb_at_0_5_seconds":list(sample),
   "project_clips_after_reopen":q.status()["clips"],
  }
  (destination/"render-evidence.json").write_text(json.dumps(evidence,indent=2),encoding="utf-8")
  digest=evidence["sha256"].get("generated-workflow.mp4")
  assert digest and len(digest)==64
