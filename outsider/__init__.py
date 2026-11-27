"""outsider — a context-free reader for any document or source file."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("outsider")
except PackageNotFoundError:  # running from a source tree without install
    __version__ = "0.0.0+src"
