"""
Credential management endpoints
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List
import uuid

from app.dependencies import get_db, get_current_user
from app.models_db import User, UserCredential
from app import schemas

router = APIRouter(prefix="/api/credentials", tags=["Credentials"])


@router.get("", response_model=List[schemas.CredentialResponse])
async def list_credentials(
    provider: str = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get all credentials for the current user
    
    - **provider**: Optional filter by provider name
    """
    query = db.query(UserCredential).filter(UserCredential.user_id == current_user.id)
    
    if provider:
        query = query.filter(UserCredential.provider == provider)
    
    credentials = query.all()
    
    return credentials


@router.post("", response_model=schemas.CredentialResponse, status_code=status.HTTP_201_CREATED)
async def create_credential(
    credential_data: schemas.CredentialCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Create a new credential
    
    - **name**: Display name for the credential
    - **provider**: AI provider name (openai, anthropic, google, etc.)
    - **api_key**: API key
    - **base_url**: Optional base URL for custom endpoints
    - **is_default**: Set as default credential for this provider
    """
    # If setting as default, unset other defaults for this provider
    if credential_data.is_default:
        db.query(UserCredential).filter(
            UserCredential.user_id == current_user.id,
            UserCredential.provider == credential_data.provider,
            UserCredential.is_default == True
        ).update({"is_default": False})
    
    # Create new credential
    new_credential = UserCredential(
        user_id=current_user.id,
        name=credential_data.name,
        provider=credential_data.provider,
        api_key=credential_data.api_key,
        base_url=credential_data.base_url,
        is_default=credential_data.is_default
    )
    
    db.add(new_credential)
    db.commit()
    db.refresh(new_credential)
    
    return new_credential


@router.get("/{credential_id}", response_model=schemas.CredentialResponse)
async def get_credential(
    credential_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get a specific credential by ID"""
    credential = db.query(UserCredential).filter(
        UserCredential.id == credential_id,
        UserCredential.user_id == current_user.id
    ).first()
    
    if not credential:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="We couldn't find that API credential. It may have been deleted."
        )
    
    return credential


@router.patch("/{credential_id}", response_model=schemas.CredentialResponse)
async def update_credential(
    credential_id: uuid.UUID,
    credential_data: schemas.CredentialUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Update a credential"""
    credential = db.query(UserCredential).filter(
        UserCredential.id == credential_id,
        UserCredential.user_id == current_user.id
    ).first()
    
    if not credential:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="We couldn't find that API credential. It may have been deleted."
        )
    
    # Update fields
    if credential_data.name is not None:
        credential.name = credential_data.name
    if credential_data.api_key is not None:
        credential.api_key = credential_data.api_key
    if credential_data.base_url is not None:
        credential.base_url = credential_data.base_url
    if credential_data.is_default is not None:
        if credential_data.is_default:
            # Unset other defaults for this provider
            db.query(UserCredential).filter(
                UserCredential.user_id == current_user.id,
                UserCredential.provider == credential.provider,
                UserCredential.id != credential_id,
                UserCredential.is_default == True
            ).update({"is_default": False})
        credential.is_default = credential_data.is_default
    
    db.commit()
    db.refresh(credential)
    
    return credential


@router.delete("/{credential_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_credential(
    credential_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Delete a credential"""
    credential = db.query(UserCredential).filter(
        UserCredential.id == credential_id,
        UserCredential.user_id == current_user.id
    ).first()
    
    if not credential:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="We couldn't find that API credential. It may have been deleted."
        )
    
    db.delete(credential)
    db.commit()
    
    return None
