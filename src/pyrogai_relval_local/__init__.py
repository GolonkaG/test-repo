"""Main package for pyrogai_relval_local.

Code in this module takes care of your package versioning.
"""

from importlib.metadata import PackageNotFoundError, version

try:
    # Read version from PKG metadata
    __version__ = version("pg-de-cf-pyrogai-relval-local")
except PackageNotFoundError:
    __version__ = "0.0.0"  # fall-back version
