from __future__ import annotations

import importlib
from dataclasses import dataclass


class MissingDependencyError(RuntimeError):
    pass


@dataclass(frozen=True)
class Dependency:
    module: str
    pip_hint: str | None = None


def require(dep: Dependency):
    try:
        return importlib.import_module(dep.module)
    except ImportError as exc:
        pip_hint = dep.pip_hint or dep.module
        raise MissingDependencyError(
            f"Missing dependency: '{dep.module}'. Install with: pip install {pip_hint}"
        ) from exc


def require_windows():
    import os

    if os.name != "nt":
        raise RuntimeError("This tool currently supports Windows only.")

