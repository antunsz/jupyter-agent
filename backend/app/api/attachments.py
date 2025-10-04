"""Endpoints for managing notebook file attachments."""
from __future__ import annotations

import io
import uuid
from dataclasses import asdict
from typing import List

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app import schemas
from app.attachment_storage import (
    AttachmentMetadata,
    delete_upload_file,
    list_upload_files,
    save_upload_file,
    stat_attachment,
)
from app.dependencies import get_current_user, get_db
from app.models_db import Notebook, User, Workspace

router = APIRouter(prefix="/api/attachments", tags=["Attachments"])


def _get_user_notebook(
    db: Session,
    notebook_id: uuid.UUID,
    current_user: User,
) -> Notebook:
    notebook = (
        db.query(Notebook)
        .join(Workspace)
        .filter(Notebook.id == notebook_id, Workspace.owner_id == current_user.id)
        .first()
    )
    if not notebook:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notebook not found")
    return notebook


def _to_descriptor(metadata: AttachmentMetadata) -> schemas.AttachmentDescriptor:
    return schemas.AttachmentDescriptor(**asdict(metadata))


@router.get(
    "/notebooks/{notebook_id}",
    response_model=schemas.AttachmentUploadResponse,
)
async def list_notebook_attachments(
    notebook_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notebook = _get_user_notebook(db, notebook_id, current_user)

    metadata_items = list_upload_files(notebook.workspace_id, notebook.id)
    attachments = [_to_descriptor(item) for item in metadata_items]

    return schemas.AttachmentUploadResponse(attachments=attachments)


@router.post(
    "/notebooks/{notebook_id}",
    response_model=schemas.AttachmentUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_notebook_attachments(
    notebook_id: uuid.UUID,
    files: List[UploadFile] = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not files:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No files uploaded")

    notebook = _get_user_notebook(db, notebook_id, current_user)

    uploaded: List[schemas.AttachmentDescriptor] = []

    for upload in files:
        content = await upload.read()
        await upload.close()

        if content is None or len(content) == 0:
            continue

        object_name = save_upload_file(
            workspace_id=notebook.workspace_id,
            notebook_id=notebook.id,
            upload_id=uuid.uuid4(),
            file_obj=io.BytesIO(content),
            content_type=upload.content_type,
            original_filename=upload.filename or "file",
            length=len(content),
        )

        metadata = stat_attachment(object_name)
        uploaded.append(_to_descriptor(metadata))

    if not uploaded:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No files uploaded")

    return schemas.AttachmentUploadResponse(attachments=uploaded)


@router.delete(
    "/notebooks/{notebook_id}/{upload_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_notebook_attachment(
    notebook_id: uuid.UUID,
    upload_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notebook = _get_user_notebook(db, notebook_id, current_user)

    try:
        delete_upload_file(notebook.workspace_id, notebook.id, upload_id)
    except FileNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attachment not found")

    return None
