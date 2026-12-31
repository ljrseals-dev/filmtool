def test_cusolver_fitter_is_exported_from_package():
    from filmtool import CuSolverRGBFitter
    from filmtool.cusolver_adapter import CuSolverRGBFitter as Adapter

    assert CuSolverRGBFitter is Adapter
    assert CuSolverRGBFitter().backend == "cpu"
