"""Utilities for saving and restoring interactive workspace state with dill."""
from __future__ import annotations

import dill
import types
from typing import Dict, Any, Optional

__all__ = ["save_ws", "load_ws", "auto_save_ws"]


def _keep(name: str, value: Any) -> bool:
    """Return True if the name/value should be persisted."""
    if name.startswith("_"):
        return False
    if isinstance(value, types.ModuleType):
        return False
    return True


def save_ws(path: str = "workspace.pkl", ns: Optional[Dict[str, Any]] = None) -> None:
    """Serialize the provided namespace to disk using dill."""
    namespace = ns or globals()
    data = {k: v for k, v in namespace.items() if _keep(k, v)}
    with open(path, "wb") as fh:
        dill.dump(data, fh, protocol=dill.HIGHEST_PROTOCOL)


def load_ws(path: str = "workspace.pkl", ns: Optional[Dict[str, Any]] = None) -> None:
    """Load a serialized namespace from disk into the provided namespace."""
    namespace = ns or globals()
    with open(path, "rb") as fh:
        data = dill.load(fh)
    namespace.update(data)


def auto_save_ws(path: str = "workspace.pkl", ns: Optional[Dict[str, Any]] = None) -> None:
    """Register an atexit handler that saves the namespace when the interpreter exits."""
    import atexit

    namespace = ns or globals()

    def _handler() -> None:
        try:
            save_ws(path=path, ns=namespace)
        except Exception as exc:  # pragma: no cover - best effort
            print(f"[WORKSPACE] Failed to auto-save workspace: {exc}")

    atexit.register(_handler)
