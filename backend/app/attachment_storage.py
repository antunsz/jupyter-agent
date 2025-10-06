"""Utilities for persisting user uploaded files to MinIO."""
from __future__ import annotations

import os
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Iterable, List, Optional

from minio import Minio
from minio.error import S3Error

from app.config import settings
from app.notebook_storage import ensure_bucket_exists


@dataclass(slots=True)
class AttachmentMetadata:
    """Metadata for an uploaded file stored in MinIO."""

    upload_id: uuid.UUID
    object_name: str
    original_name: str
    stored_name: str
    content_type: Optional[str]
    size: int
    local_path: Optional[str] = None


def _client() -> Minio:
    return Minio(
        settings.MINIO_ENDPOINT,
        access_key=settings.MINIO_ACCESS_KEY,
        secret_key=settings.MINIO_SECRET_KEY,
        secure=settings.MINIO_SECURE,
    )


def _uploads_prefix(workspace_id: str | uuid.UUID, notebook_id: str | uuid.UUID) -> str:
    return f"workspaces/{workspace_id}/{notebook_id}/uploads"


def _sanitize_filename(filename: str) -> str:
    name = Path(filename or "").name
    name = name.strip().replace(" ", "_")
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    if not name:
        name = "file"
    return name


def save_upload_file(
    workspace_id: str | uuid.UUID,
    notebook_id: str | uuid.UUID,
    upload_id: uuid.UUID,
    file_obj: BinaryIO,
    content_type: str | None,
    original_filename: str,
    length: int,
) -> str:
    """Persist an uploaded file to MinIO and return the object name."""
    ensure_bucket_exists()
    client = _client()

    sanitized = _sanitize_filename(original_filename)
    object_name = f"{_uploads_prefix(workspace_id, notebook_id)}/{upload_id}/{sanitized}"

    try:
        original_name_ascii = original_filename.encode("ascii", "ignore").decode("ascii")
    except Exception:
        original_name_ascii = ""
    if not original_name_ascii:
        original_name_ascii = sanitized

    file_obj.seek(0)
    client.put_object(
        settings.MINIO_BUCKET_NAME,
        object_name,
        data=file_obj,
        length=length,
        content_type=content_type or "application/octet-stream",
        metadata={"original-name": original_name_ascii},
    )

    return object_name


def stat_attachment(object_name: str) -> AttachmentMetadata:
    """Fetch attachment metadata from MinIO."""
    client = _client()
    try:
        obj_stat = client.stat_object(settings.MINIO_BUCKET_NAME, object_name)
    except S3Error as exc:
        if exc.code == "NoSuchKey":
            raise FileNotFoundError(f"Attachment not found: {object_name}") from exc
        raise

    parts = Path(object_name).parts
    try:
        upload_id = uuid.UUID(parts[-2])
    except Exception as exc:
        raise ValueError(f"Invalid attachment object path: {object_name}") from exc

    stored_name = parts[-1]
    original_name = obj_stat.metadata.get("X-Amz-Meta-Original-Name", stored_name)

    return AttachmentMetadata(
        upload_id=upload_id,
        object_name=object_name,
        original_name=original_name,
        stored_name=stored_name,
        content_type=obj_stat.content_type,
        size=obj_stat.size or 0,
    )


def materialize_attachment(
    object_name: str,
    destination_path: str,
    metadata: AttachmentMetadata | None = None,
) -> AttachmentMetadata:
    """Download an attachment from MinIO to a local file path and return its metadata."""
    metadata = metadata or stat_attachment(object_name)
    client = _client()

    try:
        response = client.get_object(settings.MINIO_BUCKET_NAME, object_name)
    except S3Error as exc:
        if exc.code == "NoSuchKey":
            raise FileNotFoundError(f"Attachment not found: {object_name}") from exc
        raise

    os.makedirs(os.path.dirname(destination_path), exist_ok=True)

    try:
        with open(destination_path, "wb") as file_obj:
            for data in response.stream(32 * 1024):
                file_obj.write(data)
    finally:
        response.close()
        response.release_conn()

    metadata.local_path = destination_path
    return metadata


def delete_upload_file(
    workspace_id: str | uuid.UUID,
    notebook_id: str | uuid.UUID,
    upload_id: uuid.UUID,
) -> None:
    """Remove an uploaded file (all objects under the upload ID) from MinIO."""
    client = _client()
    prefix = f"{_uploads_prefix(workspace_id, notebook_id)}/{upload_id}"
    found = False

    for obj in client.list_objects(settings.MINIO_BUCKET_NAME, prefix=prefix, recursive=True):
        found = True
        client.remove_object(settings.MINIO_BUCKET_NAME, obj.object_name)

    if not found:
        raise FileNotFoundError(f"Attachment not found for prefix: {prefix}")


def list_upload_files(
    workspace_id: str | uuid.UUID,
    notebook_id: str | uuid.UUID,
) -> List[AttachmentMetadata]:
    """List upload metadata for a notebook."""
    client = _client()
    prefix = _uploads_prefix(workspace_id, notebook_id)

    attachments: List[AttachmentMetadata] = []
    for obj in client.list_objects(settings.MINIO_BUCKET_NAME, prefix=prefix, recursive=True):
        try:
            attachments.append(stat_attachment(obj.object_name))
        except FileNotFoundError:
            continue
    return attachments


def ensure_attachments(materialize: Iterable[str], target_dir: str) -> List[AttachmentMetadata]:
    """Download multiple attachments into a directory, returning their metadata."""
    os.makedirs(target_dir, exist_ok=True)
    downloaded: List[AttachmentMetadata] = []

    for object_name in materialize:
        metadata = stat_attachment(object_name)
        # Put files directly in target_dir, using original names
        # If there's a name conflict, append upload_id to make it unique
        base_path = os.path.join(target_dir, metadata.original_name)
        
        # Check if file with same name already exists
        if os.path.exists(base_path):
            # Append upload_id to make it unique
            name_parts = os.path.splitext(metadata.original_name)
            unique_name = f"{name_parts[0]}_{metadata.upload_id.hex[:8]}{name_parts[1]}"
            destination_path = os.path.join(target_dir, unique_name)
        else:
            destination_path = base_path
        
        metadata = materialize_attachment(
            object_name,
            destination_path,
            metadata=metadata,
        )
        downloaded.append(metadata)

    return downloaded
