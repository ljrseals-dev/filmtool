import hashlib, struct
import pytest
from filmtool.reconstruction.camera_calibration import CameraModel, reprojection_error
from filmtool.reconstruction.evidence import EvidenceStatus, create_evidence, verify_evidence
from filmtool.reconstruction.gaussian_ply import inspect_gaussian_ply
from filmtool.reconstruction.geometry import validate_points
from filmtool.reconstruction.hashing import sha256_file
from filmtool.reconstruction.image_input import inspect_image
from filmtool.reconstruction.landmarks import validate_landmarks
from filmtool.reconstruction.multi_view import assess_correspondence_consistency
from filmtool.reconstruction.quality_assurance import QACheck, evaluate_qa
from filmtool.reconstruction.visibility import CameraView, attribute_frustum_visibility

def test_geometry_bounds():
    assert validate_points([(0,1,2),(-1,2,3)]).minimum == (-1.0,1.0,2.0)
def test_geometry_rejects_nonfinite():
    with pytest.raises(ValueError): validate_points([(float("nan"),0,0)])
def test_camera_reprojection():
    assert reprojection_error(CameraModel(100,100,50,50,100,100),[(0,0,2)],[(50,50)])["rms_px"] == 0
def test_landmark_validation():
    assert len(validate_landmarks([(0.2,0.4),(0.8,0.7)],coordinate_space="normalized",source_model="fixture").points)==2
    with pytest.raises(ValueError): validate_landmarks([(1.1,0)],coordinate_space="normalized",source_model="fixture")
def test_evidence_tampering_detected():
    record=create_evidence(source_sha256=hashlib.sha256(b"image").hexdigest(),input_width=32,input_height=32,pipeline_version="test",configuration={"seed":1},created_at="2027-01-02T00:00:00Z")
    assert verify_evidence(record) is EvidenceStatus.VALID
    altered=record.__class__(**{**record.__dict__,"input_width":64})
    assert verify_evidence(altered) is EvidenceStatus.INVALID
def test_evidence_rejects_unpinned_model_hash():
    with pytest.raises(ValueError,match="model digest"):
        create_evidence(source_sha256=hashlib.sha256(b"image").hexdigest(),input_width=32,input_height=32,pipeline_version="test",configuration={},model_id="model",model_sha256="bad",created_at="2027-01-02T00:00:00Z")
def test_qa_fails_closed():
    with pytest.raises(RuntimeError): evaluate_qa([QACheck("reprojection",False,8.0,2.0)]).require_release()
def test_gaussian_ply_valid_and_malformed(tmp_path):
    props=["x","y","z","opacity","f_dc_0","f_dc_1","f_dc_2","scale_0","scale_1","scale_2","rot_0","rot_1","rot_2","rot_3"]
    header=("ply\\nformat binary_little_endian 1.0\\nelement vertex 1\\n"+"".join("property float "+p+"\\n" for p in props)+"end_header\\n").encode()
    path=tmp_path/"one.ply"; path.write_bytes(header+struct.pack("<14f",0,0,0,0,0,0,0,0,0,0,1,0,0,0))
    assert inspect_gaussian_ply(path).vertex_count==1
    path.write_bytes(header+b"bad")
    with pytest.raises(ValueError): inspect_gaussian_ply(path)
def test_image_ingestion_and_hash(tmp_path):
    Image=pytest.importorskip("PIL.Image"); path=tmp_path/"synthetic.png"
    Image.new("RGB",(8,6),(20,40,60)).save(path)
    info=inspect_image(path)
    assert (info.width,info.height,info.format)==(8,6,"PNG")
    assert info.sha256==sha256_file(path)
def test_image_ingestion_rejects_malformed_file(tmp_path):
    pytest.importorskip("PIL.Image"); path=tmp_path/"broken.png"; path.write_bytes(b"not an image")
    with pytest.raises(OSError): inspect_image(path)
def test_multi_view_correspondence_consistency():
    report=assess_correspondence_consistency([[(0,0,1),(1,0,1)],[(0.01,0,1),(1.01,0,1)]],max_spread=0.02)
    assert report.passed and report.correspondence_count==2
def test_multi_view_rejects_mismatched_correspondences():
    with pytest.raises(ValueError): assess_correspondence_consistency([[(0,0,1)],[(0,0,1),(1,1,1)]],max_spread=1)
def test_frustum_attribution():
    camera=CameraModel(100,100,50,50,100,100)
    view=CameraView("cam0",camera,((1,0,0,0),(0,1,0,0),(0,0,1,0),(0,0,0,1)))
    result=attribute_frustum_visibility([(0,0,2),(10,0,2),(0,0,-1)],[view])[0]
    assert result.visible_indices==(0,) and result.rejected_outside_frame==1 and result.rejected_behind_camera==1
def test_frustum_attribution_rejects_invalid_transform():
    camera=CameraModel(100,100,50,50,100,100)
    with pytest.raises(ValueError): attribute_frustum_visibility([(0,0,1)],[CameraView("bad",camera,((1,0),(0,1)))])
