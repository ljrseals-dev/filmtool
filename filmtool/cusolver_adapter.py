"""Optional NVIDIA cuSOLVER RGB least-squares adapter.
CPU is always available; CUDA is explicit/opt-in and never auto-installs.
"""
from __future__ import annotations
import ctypes, math, os
from pathlib import Path
from typing import Iterable, Sequence

RGB = tuple[float, float, float]
Matrix3 = tuple[tuple[float, float, float], ...]

def _samples(values: Iterable[Sequence[float]], name: str) -> tuple[RGB, ...]:
    rows = tuple(tuple(float(v) for v in row) for row in values)
    if len(rows) < 3 or any(len(row) != 3 for row in rows):
        raise ValueError(f"{name} must contain at least three RGB triples")
    if any(not math.isfinite(v) for row in rows for v in row):
        raise ValueError(f"{name} contains a non-finite value")
    return rows  # type: ignore[return-value]

def _cpu_fit(source: tuple[RGB, ...], target: tuple[RGB, ...]) -> Matrix3:
    # Dependency-free normal-equation baseline with partial pivoting.
    ata = [[sum(row[i] * row[j] for row in source) for j in range(3)] for i in range(3)]
    atb = [[sum(source[k][i] * target[k][j] for k in range(len(source)))
            for j in range(3)] for i in range(3)]
    aug = [ata[i] + atb[i] for i in range(3)]
    for col in range(3):
        pivot = max(range(col, 3), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot][col]) < 1e-12:
            raise ValueError("RGB samples are rank-deficient; cannot fit a stable transform")
        aug[col], aug[pivot] = aug[pivot], aug[col]
        scale = aug[col][col]
        aug[col] = [v / scale for v in aug[col]]
        for row in range(3):
            if row != col:
                factor = aug[row][col]
                aug[row] = [aug[row][i] - factor * aug[col][i] for i in range(6)]
    return tuple(tuple(aug[i][3+j] for j in range(3)) for i in range(3))  # type: ignore[return-value]

class CuSolverRGBFitter:
    """Fit a 3x3 RGB transform. CPU is default; CUDA requires an explicit bridge."""
    def __init__(self, backend: str = "cpu", library: str | os.PathLike[str] | None = None):
        if backend not in {"cpu", "cusolver", "auto"}:
            raise ValueError("backend must be cpu, cusolver, or auto")
        self.backend = backend
        self.library_path = Path(library).expanduser() if library is not None else None
        self._library = None

    def _load(self):
        if self._library is not None:
            return self._library
        if self.library_path is None or not self.library_path.is_file():
            raise RuntimeError("cuSOLVER bridge library was not supplied or does not exist")
        lib = ctypes.CDLL(str(self.library_path))
        lib.filmtool_cusolver_available.restype = ctypes.c_int
        lib.filmtool_fit_rgb_matrix.argtypes = [
            ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_double),
            ctypes.c_size_t, ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_char), ctypes.c_size_t]
        lib.filmtool_fit_rgb_matrix.restype = ctypes.c_int
        self._library = lib
        return lib

    def available(self) -> bool:
        try:
            return bool(self._load().filmtool_cusolver_available())
        except (OSError, RuntimeError, AttributeError):
            return False

    def fit(self, source: Iterable[Sequence[float]], target: Iterable[Sequence[float]]) -> Matrix3:
        src, dst = _samples(source, "source"), _samples(target, "target")
        if len(src) != len(dst):
            raise ValueError("source and target sample counts must match")
        use_cuda = self.backend == "cusolver" or (
            self.backend == "auto" and len(src) >= 4096 and self.available())
        if not use_cuda:
            return _cpu_fit(src, dst)
        lib = self._load()
        if not lib.filmtool_cusolver_available():
            raise RuntimeError("cuSOLVER bridge found, but no supported CUDA device is available")
        flat_src = (ctypes.c_double * (len(src)*3))(*(v for row in src for v in row))
        flat_dst = (ctypes.c_double * (len(dst)*3))(*(v for row in dst for v in row))
        output, error = (ctypes.c_double * 9)(), ctypes.create_string_buffer(512)
        status = lib.filmtool_fit_rgb_matrix(flat_src, flat_dst, len(src), output, error, len(error))
        if status:
            raise RuntimeError(error.value.decode("utf-8", "replace") or f"cuSOLVER bridge failed ({status})")
        values = tuple(output)
        if any(not math.isfinite(v) for v in values):
            raise RuntimeError("cuSOLVER bridge returned non-finite coefficients")
        return tuple(tuple(values[i*3+j] for j in range(3)) for i in range(3))  # type: ignore[return-value]

__all__ = ["CuSolverRGBFitter"]
