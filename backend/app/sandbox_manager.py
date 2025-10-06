"""Centralized sandbox lifecycle management for AI agent sessions."""
from __future__ import annotations

from threading import Lock
from typing import Dict, Optional, Tuple
import os
import shutil
import uuid

from app.local_jupyter import create_sandbox, LocalSandbox


_sandbox_lock = Lock()
_SANDBOXES: Dict[str, LocalSandbox] = {}
_NOTEBOOK_SESSIONS: Dict[Tuple[str, str], str] = {}


def get_or_create_sandbox(session_id: str, working_dir: str) -> LocalSandbox:
    """Return an existing sandbox for the session or create a new one."""
    with _sandbox_lock:
        sandbox = _SANDBOXES.get(session_id)
        if sandbox is None:
            sandbox = create_sandbox(os.path.abspath(working_dir))
            _SANDBOXES[session_id] = sandbox
        return sandbox


def close_sandbox(session_id: str) -> None:
    """Close and remove the sandbox associated with the session."""
    with _sandbox_lock:
        sandbox = _SANDBOXES.pop(session_id, None)

    if sandbox:
        try:
            sandbox.close()
        except Exception as exc:  # pragma: no cover - best effort cleanup
            print(f"[DEBUG] Failed to close sandbox {session_id}: {exc}")


def reset_sandbox(session_id: str) -> None:
    """Reset the sandbox state in-place without removing the session."""
    with _sandbox_lock:
        sandbox = _SANDBOXES.get(session_id)

    if sandbox:
        try:
            sandbox.reset()
        except Exception as exc:  # pragma: no cover - best effort cleanup
            print(f"[DEBUG] Failed to reset sandbox {session_id}: {exc}")


def sandbox_exists(session_id: str) -> bool:
    with _sandbox_lock:
        return session_id in _SANDBOXES


def clear_all_sandboxes() -> None:
    """Close and remove all sandboxes. Intended for shutdown/testing."""
    with _sandbox_lock:
        session_ids = list(_SANDBOXES.keys())

    for session_id in session_ids:
        close_sandbox(session_id)


def purge_sandbox_workspace(session_id: str, tmp_root: str) -> None:
    """Delete the sandbox working directory to ensure a clean reset."""
    workspace_path = os.path.join(os.path.abspath(tmp_root), session_id)
    if os.path.isdir(workspace_path):
        shutil.rmtree(workspace_path, ignore_errors=True)


def assign_notebook_session(workspace_id: str, notebook_id: str, session_id: Optional[str] = None) -> str:
    """Associate a notebook with a sandbox session id (creates one if missing)."""
    key = (str(workspace_id), str(notebook_id))
    with _sandbox_lock:
        final_session = session_id or uuid.uuid4().hex
        _NOTEBOOK_SESSIONS[key] = final_session
    return final_session


def get_notebook_session(workspace_id: str, notebook_id: str) -> Optional[str]:
    """Return the session id for the given notebook if it exists."""
    key = (str(workspace_id), str(notebook_id))
    with _sandbox_lock:
        return _NOTEBOOK_SESSIONS.get(key)


def reset_notebook_session(workspace_id: str, notebook_id: str) -> str:
    """Generate and assign a fresh session id for a notebook."""
    return assign_notebook_session(workspace_id, notebook_id, uuid.uuid4().hex)
