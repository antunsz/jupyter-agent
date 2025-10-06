"""Utility helpers for persisting notebook artifacts in MinIO."""
from __future__ import annotations

import io
import json
import logging
from typing import Any, Dict, List, Optional

from minio import Minio
from minio.error import S3Error

from app.config import settings

logger = logging.getLogger(__name__)


def _client() -> Minio:
    return Minio(
        settings.MINIO_ENDPOINT,
        access_key=settings.MINIO_ACCESS_KEY,
        secret_key=settings.MINIO_SECRET_KEY,
        secure=settings.MINIO_SECURE,
    )


def _object_prefix(workspace_id: str | Any, notebook_id: str | Any) -> str:
    return f"workspaces/{workspace_id}/{notebook_id}"


def ensure_bucket_exists() -> None:
    client = _client()
    bucket = settings.MINIO_BUCKET_NAME
    exists = client.bucket_exists(bucket)
    if exists:
        return

    try:
        client.make_bucket(bucket)
        logger.info("Created MinIO bucket '%s'", bucket)
    except S3Error as exc:
        if exc.code not in {"BucketAlreadyOwnedByYou", "BucketAlreadyExists"}:
            raise


def save_notebook_files(
    workspace_id: str | Any,
    notebook_id: str | Any,
    notebook_json: Dict[str, Any],
    notebook_html: Optional[str] = None,
    message_history: Optional[List[Dict[str, Any]]] = None,
) -> None:
    """Persist notebook JSON (and optional HTML render) to MinIO."""
    client = _client()
    ensure_bucket_exists()
    prefix = _object_prefix(workspace_id, notebook_id)

    json_bytes = json.dumps(notebook_json, ensure_ascii=False, indent=2).encode("utf-8")
    client.put_object(
        settings.MINIO_BUCKET_NAME,
        f"{prefix}.ipynb",
        io.BytesIO(json_bytes),
        length=len(json_bytes),
        content_type="application/json",
    )

    if notebook_html is not None:
        html_bytes = notebook_html.encode("utf-8")
        client.put_object(
            settings.MINIO_BUCKET_NAME,
            f"{prefix}.html",
            io.BytesIO(html_bytes),
            length=len(html_bytes),
            content_type="text/html",
        )

    if message_history is not None:
        messages_bytes = json.dumps(message_history, ensure_ascii=False, indent=2).encode("utf-8")
        client.put_object(
            settings.MINIO_BUCKET_NAME,
            f"{prefix}.messages.json",
            io.BytesIO(messages_bytes),
            length=len(messages_bytes),
            content_type="application/json",
        )

    logger.info(
        "Persisted notebook %s/%s to MinIO bucket '%s'",
        workspace_id,
        notebook_id,
        settings.MINIO_BUCKET_NAME,
    )


def load_notebook_json(workspace_id: str | Any, notebook_id: str | Any) -> Dict[str, Any]:
    client = _client()
    prefix = _object_prefix(workspace_id, notebook_id)
    try:
        response = client.get_object(settings.MINIO_BUCKET_NAME, f"{prefix}.ipynb")
    except S3Error as exc:
        if exc.code == "NoSuchKey":
            logger.warning(
                "Notebook JSON not found in MinIO for %s/%s",
                workspace_id,
                notebook_id,
            )
            raise FileNotFoundError(f"Notebook JSON not found for {workspace_id}/{notebook_id}") from exc
        raise

    try:
        data = response.read()
        return json.loads(data.decode("utf-8"))
    finally:
        response.close()
        response.release_conn()


def load_notebook_messages(workspace_id: str | Any, notebook_id: str | Any) -> List[Dict[str, Any]]:
    client = _client()
    prefix = _object_prefix(workspace_id, notebook_id)
    try:
        response = client.get_object(settings.MINIO_BUCKET_NAME, f"{prefix}.messages.json")
    except S3Error as exc:
        if exc.code == "NoSuchKey":
            logger.info(
                "Notebook messages not found in MinIO for %s/%s",
                workspace_id,
                notebook_id,
            )
            raise FileNotFoundError(f"Notebook messages not found for {workspace_id}/{notebook_id}") from exc
        raise

    try:
        data = response.read().decode("utf-8")
        return json.loads(data)
    finally:
        response.close()
        response.release_conn()


def load_notebook_html(workspace_id: str | Any, notebook_id: str | Any) -> str:
    client = _client()
    prefix = _object_prefix(workspace_id, notebook_id)
    try:
        response = client.get_object(settings.MINIO_BUCKET_NAME, f"{prefix}.html")
    except S3Error as exc:
        if exc.code == "NoSuchKey":
            logger.info(
                "Notebook HTML not found in MinIO for %s/%s",
                workspace_id,
                notebook_id,
            )
            return ""
        raise

    try:
        return response.read().decode("utf-8")
    finally:
        response.close()
        response.release_conn()


def delete_notebook_files(workspace_id: str | Any, notebook_id: str | Any) -> None:
    client = _client()
    prefix = _object_prefix(workspace_id, notebook_id)
    for suffix in (".ipynb", ".html", ".messages.json"):
        object_name = f"{prefix}{suffix}"
        try:
            client.remove_object(settings.MINIO_BUCKET_NAME, object_name)
        except S3Error as exc:
            if exc.code != "NoSuchKey":
                logger.warning("Failed to delete object %s: %s", object_name, exc)
