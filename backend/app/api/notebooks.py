"""
Notebook management endpoints
"""
import io
import json
import re

import nbformat
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from nbconvert import PDFExporter, ScriptExporter
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime
import uuid

from app.dependencies import get_db, get_current_user
from app.models_db import User, Workspace, Notebook
from app import schemas
from app.config import settings
from app.jupyter_handler import JupyterNotebook
from app.notebook_storage import (
    delete_notebook_files,
    load_notebook_html,
    load_notebook_json,
    load_notebook_messages,
    save_notebook_files,
)
from app.sandbox_manager import (
    assign_notebook_session,
    get_notebook_session,
    reset_notebook_session,
    close_sandbox,
)

router = APIRouter(prefix="/api/notebooks", tags=["Notebooks"])


@router.get("/workspace/{workspace_id}", response_model=List[schemas.NotebookResponse])
async def list_notebooks(
    workspace_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get all notebooks in a workspace"""
    # Verify workspace ownership
    workspace = db.query(Workspace).filter(
        Workspace.id == workspace_id,
        Workspace.owner_id == current_user.id
    ).first()
    
    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="We couldn't find that workspace. It may have been deleted or you don't have access to it."
        )
    
    notebooks = db.query(Notebook).filter(
        Notebook.workspace_id == workspace_id
    ).all()
    
    return notebooks


@router.post("/workspace/{workspace_id}", response_model=schemas.NotebookResponse, status_code=status.HTTP_201_CREATED)
async def create_notebook(
    workspace_id: uuid.UUID,
    notebook_data: schemas.NotebookCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Create a new notebook in a workspace
    
    - **name**: Notebook name (required)
    """
    # Verify workspace ownership
    workspace = db.query(Workspace).filter(
        Workspace.id == workspace_id,
        Workspace.owner_id == current_user.id
    ).first()
    
    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="We couldn't find that workspace. It may have been deleted or you don't have access to it."
        )
    
    # Create notebook record
    new_notebook = Notebook(
        name=notebook_data.name,
        workspace_id=workspace_id,
        file_path="",
        color=notebook_data.color or "default",
        icon=notebook_data.icon or "file-text",
    )

    db.add(new_notebook)
    db.commit()
    db.refresh(new_notebook)

    # Persist empty notebook structure and update file path (after ID exists)
    empty_notebook = {
        "cells": [],
        "metadata": {
            "kernelspec": {"name": "python3", "language": "python", "display_name": "Python 3"},
            "language_info": {"name": "python", "version": "3.12"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }

    save_notebook_files(workspace_id, new_notebook.id, empty_notebook, "")

    new_notebook.file_path = f"minio://{settings.MINIO_BUCKET_NAME}/workspaces/{workspace_id}/{new_notebook.id}.ipynb"
    db.commit()
    db.refresh(new_notebook)

    return new_notebook


@router.get("/{notebook_id}", response_model=schemas.NotebookResponse)
async def get_notebook(
    notebook_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get a specific notebook by ID"""
    notebook = db.query(Notebook).join(Workspace).filter(
        Notebook.id == notebook_id,
        Workspace.owner_id == current_user.id
    ).first()
    
    if not notebook:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="We couldn't find that notebook. It may have been deleted or you don't have access to it."
        )
    
    # Update last accessed
    notebook.last_accessed = datetime.utcnow()
    db.commit()
    
    return notebook


@router.patch("/{notebook_id}", response_model=schemas.NotebookResponse)
async def update_notebook(
    notebook_id: uuid.UUID,
    notebook_data: schemas.NotebookUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Update a notebook"""
    notebook = db.query(Notebook).join(Workspace).filter(
        Notebook.id == notebook_id,
        Workspace.owner_id == current_user.id
    ).first()
    
    if not notebook:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="We couldn't find that notebook. It may have been deleted or you don't have access to it."
        )
    
    # Update fields
    if notebook_data.name is not None:
        notebook.name = notebook_data.name
    if notebook_data.color is not None:
        notebook.color = notebook_data.color
    if notebook_data.icon is not None:
        notebook.icon = notebook_data.icon

    db.commit()
    db.refresh(notebook)
    
    return notebook


@router.delete("/{notebook_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_notebook(
    notebook_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Delete a notebook"""
    notebook = db.query(Notebook).join(Workspace).filter(
        Notebook.id == notebook_id,
        Workspace.owner_id == current_user.id
    ).first()
    
    if not notebook:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="We couldn't find that notebook. It may have been deleted or you don't have access to it."
        )
    
    delete_notebook_files(notebook.workspace_id, notebook.id)

    db.delete(notebook)
    db.commit()
    
    return None


@router.get("/{notebook_id}/content", response_model=schemas.NotebookContentResponse)
async def get_notebook_content(
    notebook_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Return persisted notebook JSON and HTML."""
    notebook = db.query(Notebook).join(Workspace).filter(
        Notebook.id == notebook_id,
        Workspace.owner_id == current_user.id
    ).first()

    if not notebook:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="We couldn't find that notebook. It may have been deleted or you don't have access to it."
        )

    try:
        notebook_json = load_notebook_json(notebook.workspace_id, notebook.id)
    except FileNotFoundError:
        notebook_json = {
            "cells": [],
            "metadata": {},
            "nbformat": 4,
            "nbformat_minor": 5,
        }

    notebook_html = load_notebook_html(notebook.workspace_id, notebook.id)
    try:
        message_history = load_notebook_messages(notebook.workspace_id, notebook.id)
    except FileNotFoundError:
        message_history = []

    workspace_key = str(notebook.workspace_id)
    notebook_key = str(notebook.id)
    session_id = get_notebook_session(workspace_key, notebook_key)
    if session_id is None:
        session_id = assign_notebook_session(workspace_key, notebook_key)

    return schemas.NotebookContentResponse(
        notebook_json=notebook_json,
        notebook_html=notebook_html,
        message_history=message_history,
        session_id=session_id,
    )


def _ensure_notebook_access(
    notebook_id: uuid.UUID,
    current_user: User,
    db: Session,
):
    notebook = db.query(Notebook).join(Workspace).filter(
        Notebook.id == notebook_id,
        Workspace.owner_id == current_user.id
    ).first()

    if not notebook:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="We couldn't find that notebook. It may have been deleted or you don't have access to it."
        )

    return notebook


def _safe_filename(name: str, extension: str) -> str:
    if not name:
        name = "notebook"
    slug = re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("._") or "notebook"
    return f"{slug}.{extension}"


@router.get("/{notebook_id}/export")
async def export_notebook(
    notebook_id: uuid.UUID,
    format: str = Query(..., pattern="^(ipynb|py|pdf)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    notebook = _ensure_notebook_access(notebook_id, current_user, db)

    try:
        notebook_json = load_notebook_json(notebook.workspace_id, notebook.id)
    except FileNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notebook content not found."
        )

    nb_node = nbformat.from_dict(notebook_json)

    if format == "ipynb":
        payload = json.dumps(notebook_json, ensure_ascii=False, indent=2).encode("utf-8")
        media_type = "application/x-ipynb+json"
        extension = "ipynb"
    elif format == "py":
        exporter = ScriptExporter()
        body, _ = exporter.from_notebook_node(nb_node)
        payload = body.encode("utf-8")
        media_type = "text/x-python"
        extension = "py"
    else:  # pdf
        exporter = PDFExporter()
        try:
            body, _ = exporter.from_notebook_node(nb_node)
        except Exception as exc:  # pragma: no cover - nbconvert errors depend on system deps
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to export notebook to PDF: {exc}"
            ) from exc
        payload = body
        media_type = "application/pdf"
        extension = "pdf"

    filename = _safe_filename(notebook.name or "notebook", extension)
    headers = {
        "Content-Disposition": f"attachment; filename=\"{filename}\""
    }

    return StreamingResponse(io.BytesIO(payload), media_type=media_type, headers=headers)


@router.put("/{notebook_id}/content", response_model=schemas.NotebookContentResponse)
async def update_notebook_content(
    notebook_id: uuid.UUID,
    content: schemas.NotebookContentResponse,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Persist notebook notebook_json/html payload."""
    notebook = db.query(Notebook).join(Workspace).filter(
        Notebook.id == notebook_id,
        Workspace.owner_id == current_user.id
    ).first()

    if not notebook:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="We couldn't find that notebook. It may have been deleted or you don't have access to it."
        )

    save_notebook_files(
        notebook.workspace_id,
        notebook.id,
        content.notebook_json,
        content.notebook_html,
        content.message_history,
    )

    notebook.file_path = f"minio://{settings.MINIO_BUCKET_NAME}/workspaces/{notebook.workspace_id}/{notebook.id}.ipynb"

    notebook.last_accessed = datetime.utcnow()
    db.commit()

    return content


@router.post("/{notebook_id}/reset", response_model=schemas.NotebookContentResponse)
async def reset_notebook(
    notebook_id: uuid.UUID,
    session_id: Optional[str] = Query(default=None, alias="session_id"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Reset notebook content, clearing cells and conversation history."""
    notebook = db.query(Notebook).join(Workspace).filter(
        Notebook.id == notebook_id,
        Workspace.owner_id == current_user.id
    ).first()

    if not notebook:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="We couldn't find that notebook. It may have been deleted or you don't have access to it."
        )

    workspace_key = str(notebook.workspace_id)
    notebook_key = str(notebook.id)

    if session_id:
        assign_notebook_session(workspace_key, notebook_key, session_id)

    active_session_id = session_id or get_notebook_session(workspace_key, notebook_key)

    if active_session_id:
        close_sandbox(active_session_id)

    fresh_notebook = JupyterNotebook()
    notebook_html = fresh_notebook.render()
    notebook_json = fresh_notebook.data

    save_notebook_files(
        notebook.workspace_id,
        notebook.id,
        notebook_json,
        notebook_html,
        [],
    )

    notebook.file_path = f"minio://{settings.MINIO_BUCKET_NAME}/workspaces/{notebook.workspace_id}/{notebook.id}.ipynb"
    notebook.last_accessed = datetime.utcnow()
    db.commit()
    db.refresh(notebook)

    new_session_id = reset_notebook_session(workspace_key, notebook_key)

    return schemas.NotebookContentResponse(
        notebook_json=notebook_json,
        notebook_html=notebook_html,
        message_history=[],
        session_id=new_session_id,
    )
