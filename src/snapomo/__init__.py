"""Snapomo Desktop Site Recorder."""

from importlib.metadata import version

__all__ = ["__version__"]


def __getattr__(name: str) -> str:
    if name == "__version__":
        try:
            return version("snapomo")
        except Exception:  # pragma: no cover
            return "0.1.0"
    raise AttributeError(name)
