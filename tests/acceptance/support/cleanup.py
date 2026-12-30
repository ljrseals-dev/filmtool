"""Scoped temporary directory helper; never deletes user project directories."""
from contextlib import contextmanager
from tempfile import TemporaryDirectory
from pathlib import Path
@contextmanager
def temporary_acceptance_project():
 with TemporaryDirectory(prefix="filmtool-acceptance-") as name:
  root=Path(name)
  yield root
