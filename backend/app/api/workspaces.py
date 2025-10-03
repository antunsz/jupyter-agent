"""
Workspace management endpoints
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List
import uuid

from app.dependencies import get_db, get_current_user
from app.models_db import User, Workspace
from app import schemas

router = APIRouter(prefix="/api/workspaces", tags=["Workspaces"])


@router.get("", response_model=List[schemas.WorkspaceResponse])
async def list_workspaces(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get all workspaces for the current user"""
    workspaces = db.query(Workspace).filter(
        Workspace.owner_id == current_user.id
    ).all()
    
    # Add notebook count to each workspace
    result = []
    for ws in workspaces:
        ws_dict = {
            "id": ws.id,
            "name": ws.name,
            "description": ws.description,
            "color": ws.color,
            "owner_username": ws.owner_username,
            "created_at": ws.created_at,
            "updated_at": ws.updated_at,
            "notebook_count": len(ws.notebooks) if ws.notebooks else 0
        }
        result.append(schemas.WorkspaceResponse(**ws_dict))
    
    return result


@router.post("", response_model=schemas.WorkspaceResponse, status_code=status.HTTP_201_CREATED)
async def create_workspace(
    workspace_data: schemas.WorkspaceCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Create a new workspace
    
    - **name**: Workspace name (required)
    - **description**: Workspace description (optional)
    - **color**: Workspace color theme (optional, default: 'default')
    """
    new_workspace = Workspace(
        name=workspace_data.name,
        description=workspace_data.description,
        color=workspace_data.color or "default",
        owner_id=current_user.id,
        owner_username=current_user.username
    )
    
    db.add(new_workspace)
    db.commit()
    db.refresh(new_workspace)
    
    return schemas.WorkspaceResponse(
        id=new_workspace.id,
        name=new_workspace.name,
        description=new_workspace.description,
        color=new_workspace.color,
        owner_username=new_workspace.owner_username,
        created_at=new_workspace.created_at,
        updated_at=new_workspace.updated_at,
        notebook_count=0
    )


@router.get("/{workspace_id}", response_model=schemas.WorkspaceResponse)
async def get_workspace(
    workspace_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get a specific workspace by ID"""
    workspace = db.query(Workspace).filter(
        Workspace.id == workspace_id,
        Workspace.owner_id == current_user.id
    ).first()
    
    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="We couldn't find that workspace. It may have been deleted or you don't have access to it."
        )
    
    return schemas.WorkspaceResponse(
        id=workspace.id,
        name=workspace.name,
        description=workspace.description,
        color=workspace.color,
        owner_username=workspace.owner_username,
        created_at=workspace.created_at,
        updated_at=workspace.updated_at,
        notebook_count=len(workspace.notebooks) if workspace.notebooks else 0
    )


@router.patch("/{workspace_id}", response_model=schemas.WorkspaceResponse)
async def update_workspace(
    workspace_id: uuid.UUID,
    workspace_data: schemas.WorkspaceUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Update a workspace
    
    - **name**: New workspace name (optional)
    - **description**: New description (optional)
    - **color**: New color theme (optional)
    """
    workspace = db.query(Workspace).filter(
        Workspace.id == workspace_id,
        Workspace.owner_id == current_user.id
    ).first()
    
    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="We couldn't find that workspace. It may have been deleted or you don't have access to it."
        )
    
    # Update fields if provided
    if workspace_data.name is not None:
        workspace.name = workspace_data.name
    if workspace_data.description is not None:
        workspace.description = workspace_data.description
    if workspace_data.color is not None:
        workspace.color = workspace_data.color
    
    db.commit()
    db.refresh(workspace)
    
    return schemas.WorkspaceResponse(
        id=workspace.id,
        name=workspace.name,
        description=workspace.description,
        color=workspace.color,
        owner_username=workspace.owner_username,
        created_at=workspace.created_at,
        updated_at=workspace.updated_at,
        notebook_count=len(workspace.notebooks) if workspace.notebooks else 0
    )


@router.delete("/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_workspace(
    workspace_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Delete a workspace and all its notebooks"""
    workspace = db.query(Workspace).filter(
        Workspace.id == workspace_id,
        Workspace.owner_id == current_user.id
    ).first()
    
    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="We couldn't find that workspace. It may have been deleted or you don't have access to it."
        )
    
    db.delete(workspace)
    db.commit()
    
    return None
