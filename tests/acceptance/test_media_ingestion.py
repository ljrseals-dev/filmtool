import pytest
from filmtool.media import ingest_media,verify_media,find_missing_media,relink_media
from .conftest import make_video
def test_ingest_checksum_and_relink(project,tmp_path):
 p=make_video(tmp_path/"src.mp4","red"); r=ingest_media(project,[p])[0]
 assert r.ok and len(project.media[r.data].metadata["sha256"])==64
 p.unlink(); assert r.data in find_missing_media(project)
 replacement=make_video(tmp_path/"new.mp4","blue")
 with pytest.raises(PermissionError): relink_media(project,r.data,replacement)
 relink_media(project,r.data,replacement,allow_checksum_mismatch=True)
 assert verify_media(project)[0]["status"]=="checksum_mismatch"
def test_corrupt_media_rejected(project,tmp_path):
 p=tmp_path/"bad.mp4";p.write_bytes(b"not media")
 assert not ingest_media(project,[p])[0].ok and not project.media
