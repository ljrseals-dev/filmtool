import hashlib, struct
from datetime import datetime, timezone
import pytest
from filmtool.reconstruction.biometric_features import BiometricAuthorization, FeatureVector, compare_features
from filmtool.reconstruction.camera_calibration import CameraModel, reprojection_error
from filmtool.reconstruction.evidence import EvidenceStatus, create_evidence, verify_evidence
from filmtool.reconstruction.gaussian_ply import inspect_gaussian_ply
from filmtool.reconstruction.geometry import validate_points
from filmtool.reconstruction.landmarks import validate_landmarks
from filmtool.reconstruction.quality_assurance import QACheck, evaluate_qa

def test_geometry_bounds():
    assert validate_points([(0,1,2),(-1,2,3)]).minimum == (-1.0,1.0,2.0)
def test_geometry_rejects_nonfinite():
    with pytest.raises(ValueError): validate_points([(float("nan"),0,0)])
def test_camera_reprojection():
    assert reprojection_error(CameraModel(100,100,50,50,100,100),[(0,0,2)],[(50,50)])["rms_px"] == 0
def test_landmark_validation():
    assert len(validate_landmarks([(0.2,0.4),(0.8,0.7)],coordinate_space="normalized",source_model="fixture").points)==2
    with pytest.raises(ValueError): validate_landmarks([(1.1,0)],coordinate_space="normalized",source_model="fixture")
def test_consent_gated_feature_comparison():
    now=datetime.now(timezone.utc).isoformat(); auth=BiometricAuthorization("actor","subject","demo","BIOMETRIC_1_TO_1","consent",now)
    digest=hashlib.sha256(b"synthetic model").hexdigest(); a=FeatureVector("synthetic-test-model",digest,(1.0,0.0))
    assert compare_features(a,a,authorization=auth,actor_id="actor",subject_id="subject",purpose="demo").similarity == pytest.approx(1.0)
def test_feature_comparison_rejects_wrong_subject():
    now=datetime.now(timezone.utc).isoformat(); auth=BiometricAuthorization("actor","subject","demo","BIOMETRIC_1_TO_1","consent",now)
    digest=hashlib.sha256(b"model").hexdigest(); v=FeatureVector("model",digest,(1.0,))
    with pytest.raises(PermissionError): compare_features(v,v,authorization=auth,actor_id="actor",subject_id="other",purpose="demo")
def test_evidence_tampering_detected():
    record=create_evidence(source_sha256=hashlib.sha256(b"image").hexdigest(),input_width=32,input_height=32,pipeline_version="test",configuration={"seed":1},created_at="2027-01-02T00:00:00Z")
    assert verify_evidence(record) is EvidenceStatus.VALID
    altered=record.__class__(**{**record.__dict__,"input_width":64})
    assert verify_evidence(altered) is EvidenceStatus.INVALID
def test_qa_fails_closed():
    with pytest.raises(RuntimeError): evaluate_qa([QACheck("reprojection",False,8.0,2.0)]).require_release()
def test_gaussian_ply_valid_and_malformed(tmp_path):
    props=["x","y","z","opacity","f_dc_0","f_dc_1","f_dc_2","scale_0","scale_1","scale_2","rot_0","rot_1","rot_2","rot_3"]
    header=("ply\nformat binary_little_endian 1.0\nelement vertex 1\n"+"".join("property float "+p+"\n" for p in props)+"end_header\n").encode()
    path=tmp_path/"one.ply"; path.write_bytes(header+struct.pack("<14f",0,0,0,0,0,0,0,0,0,0,1,0,0,0))
    assert inspect_gaussian_ply(path).vertex_count==1
    path.write_bytes(header+b"bad")
    with pytest.raises(ValueError): inspect_gaussian_ply(path)
