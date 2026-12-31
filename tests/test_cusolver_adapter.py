import pytest
from filmtool.cusolver_adapter import CuSolverRGBFitter

def test_cpu_backend_recovers_known_rgb_transform():
    source = [(1.,0.,0.),(0.,1.,0.),(0.,0.,1.),(1.,1.,1.),(.2,.4,.8)]
    expected = ((1.1,.1,0.),(0.,.9,.1),(.05,0.,1.))
    target = [tuple(sum(row[k]*expected[k][j] for k in range(3)) for j in range(3)) for row in source]
    actual = CuSolverRGBFitter("cpu").fit(source,target)
    for got,want in zip(actual,expected):
        assert got == pytest.approx(want,abs=1e-9)

def test_cpu_rejects_rank_deficient_samples():
    samples = [(.2,.2,.2)]*4
    with pytest.raises(ValueError,match="rank-deficient"):
        CuSolverRGBFitter("cpu").fit(samples,samples)

def test_input_validation_and_backend_selection():
    fitter = CuSolverRGBFitter("auto")
    with pytest.raises(ValueError,match="at least three"):
        fitter.fit([(1,0,0)],[(1,0,0)])
    with pytest.raises(ValueError,match="counts must match"):
        fitter.fit([(1,0,0),(0,1,0),(0,0,1)],[(1,0,0)]*4)
    with pytest.raises(ValueError,match="backend"):
        CuSolverRGBFitter("mystery")

def test_explicit_cuda_request_fails_closed_without_library(tmp_path):
    with pytest.raises(RuntimeError,match="bridge library"):
        CuSolverRGBFitter("cusolver",tmp_path/"missing.so").fit(
            [(1,0,0),(0,1,0),(0,0,1)],[(1,0,0),(0,1,0),(0,0,1)])
