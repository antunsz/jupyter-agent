"""
Notebook management endpoints
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List
from datetime import datetime
import uuid
import os

from app.dependencies import get_db, get_current_user
from app.models_db import User, Workspace, Notebook
from app import schemas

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
    
    # Create file path
    file_path = f"workspaces/{workspace_id}/{notebook_data.name}.ipynb"
    
    # Create notebook
    new_notebook = Notebook(
        name=notebook_data.name,
        workspace_id=workspace_id,
        file_path=file_path
    )
    
    db.add(new_notebook)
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
        # Update file path to match new name
        notebook.file_path = f"workspaces/{notebook.workspace_id}/{notebook_data.name}.ipynb"
    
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
    
    db.delete(notebook)
    db.commit()
    
    return None
