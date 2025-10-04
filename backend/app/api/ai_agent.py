"""
AI Agent execution endpoints
"""
from fastapi import APIRouter, Depends, HTTPException, status, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
import uuid
import json
import os
import asyncio
from datetime import datetime
from typing import Dict, Any

from app.dependencies import get_db, get_current_user
from app.models_db import User, UserCredential, Notebook
from app import schemas
from app.config import settings
from app.ai_config import config_manager, AIProvider, PROVIDER_CONFIGS
from app.local_jupyter import create_sandbox
from app.utils import run_interactive_notebook
from app.jupyter_handler import JupyterNotebook
from app.notebook_storage import save_notebook_files
from app.attachment_storage import ensure_attachments

router = APIRouter(prefix="/api/ai", tags=["AI Agent"])

# Store active sandboxes per session
SANDBOXES: Dict[str, Any] = {}


@router.get("/providers", response_model=list[schemas.AIProvider])
async def list_providers(
    current_user: User = Depends(get_current_user)
):
    """Get list of available AI providers"""
    providers = []
    
    for provider_enum, config in PROVIDER_CONFIGS.items():
        is_configured = config_manager.is_provider_configured(provider_enum)
        
        providers.append(schemas.AIProvider(
            name=config.name,
            display_name=config.display_name,
            models=config.models,
            requires_api_key=config.requires_api_key,
            is_configured=is_configured
        ))
    
    return providers


@router.get("/providers/{provider}/models")
async def list_provider_models(
    provider: str,
    current_user: User = Depends(get_current_user)
):
    """Get available models for a specific provider"""
    try:
        provider_enum = AIProvider(provider)
        models = config_manager.get_provider_models(provider_enum)
        return {"provider": provider, "models": models}
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Provider '{provider}' not found"
        )


@router.post("/execute")
async def execute_ai_agent(
    request: schemas.AIExecuteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Execute AI agent with code execution capabilities
    
    - **user_input**: User's message/question
    - **notebook_id**: Optional notebook ID to associate execution
    - **provider**: AI provider name
    - **model**: Model name
    - **credential_id**: Optional credential ID (uses default if not provided)
    - **files**: Optional list of file paths to upload
    """
    try:
        # Get provider enum
        provider_enum = AIProvider(request.provider)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid provider: {request.provider}"
        )
    
    # Load credential if provided
    if request.credential_id:
        credential = db.query(UserCredential).filter(
            UserCredential.id == request.credential_id,
            UserCredential.user_id == current_user.id
        ).first()
        
        if not credential:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Credential not found"
            )
        
        # Set API key and base URL from credential
        config_manager.set_api_key(provider_enum, credential.api_key)
        if credential.base_url:
            config_manager.set_base_url(provider_enum, credential.base_url)
    
    # Set current provider and model
    try:
        config_manager.set_current_provider(provider_enum, request.model)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Configuration error: {str(e)}"
        )
    
    # Create session directory
    session_id = str(uuid.uuid4())
    tmp_dir = os.getenv('TMP_DIR', '/tmp/jupyter-agent')
    session_tmp_dir = os.path.join(tmp_dir, session_id)
    os.makedirs(session_tmp_dir, exist_ok=True)
    
    # Create or get sandbox
    if session_id not in SANDBOXES:
        SANDBOXES[session_id] = create_sandbox(session_tmp_dir)
    sbx = SANDBOXES[session_id]
    
    # Initialize message history
    message_history = []
    
    # Get LiteLLM config
    litellm_config = config_manager.get_litellm_config()
    
    # System prompt
    system_prompt = """You are a coding agent with access to a Jupyter Kernel. 
When possible break down tasks step-by-step.
Available packages: pandas, numpy, matplotlib, seaborn, plotly, scikit-learn, and more.
If you need to install additional packages:
1. install uv first with `pip install uv` 
2. then use uv to install the package with `uv pip install PACKAGE_NAME --system`.
"""
    
    message_history.append({"role": "system", "content": system_prompt})
    message_history.append({"role": "user", "content": request.user_input})
    
    # Execute notebook
    try:
        final_result = None
        for notebook_html, notebook_data, messages in run_interactive_notebook(
            litellm_config, message_history, sbx
        ):
            message_history = messages
            final_result = {
                "notebook_html": notebook_html,
                "message_history": messages,
                "notebook_path": f"{session_tmp_dir}/jupyter-agent.ipynb"
            }
        
        # Save notebook if notebook_id provided
        if request.notebook_id and final_result:
            notebook = db.query(Notebook).filter(
                Notebook.id == request.notebook_id,
                Notebook.workspace.has(owner_id=current_user.id)
            ).first()
            if notebook:
                save_notebook_files(
                    notebook.workspace_id,
                    notebook.id,
                    notebook_data,
                    final_result.get("notebook_html", ""),
                )

                notebook.file_path = f"minio://{settings.MINIO_BUCKET_NAME}/workspaces/{notebook.workspace_id}/{notebook.id}.ipynb"

                notebook.last_accessed = datetime.utcnow()
                db.commit()

        return final_result
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@router.websocket("/ws/{session_id}")
async def websocket_endpoint(
    websocket: WebSocket,
    session_id: str,
    db: Session = Depends(get_db)
):
    """
    WebSocket endpoint for real-time AI agent execution with live streaming
    
    Receives: {"user_input": str, "provider": str, "model": str, "credential_id": str}
    Sends: {"type": "notebook_update", "data": {...}}
    """
    await websocket.accept()
    print(f"[WS] Client connected: {session_id}")
    
    try:
        while True:
            # Receive message
            data = await websocket.receive_json()
            print(f"[WS] Received data: {data.keys()}")
            
            user_input = data.get("user_input")
            provider = data.get("provider", "openai")
            model = data.get("model", "gpt-4o-mini")
            credential_id = data.get("credential_id")
            notebook_id_str = data.get("notebook_id")
            attachment_keys = data.get("attachment_keys", [])
            target_notebook = None
            if notebook_id_str:
                try:
                    notebook_uuid = uuid.UUID(notebook_id_str)
                    target_notebook = db.query(Notebook).filter(Notebook.id == notebook_uuid).first()
                except ValueError:
                    target_notebook = None
            
            if not user_input:
                await websocket.send_json({
                    "type": "error",
                    "data": {"message": "user_input is required"}
                })
                continue
            
            # Load credential from database if provided
            if credential_id:
                try:
                    credential = db.query(UserCredential).filter(
                        UserCredential.id == credential_id
                    ).first()
                    
                    if credential:
                        print(f"[WS] Loaded credential: {credential.name}")
                        provider_enum = AIProvider(credential.provider)
                        config_manager.set_api_key(provider_enum, credential.api_key)
                        if credential.base_url:
                            config_manager.set_base_url(provider_enum, credential.base_url)
                    else:
                        await websocket.send_json({
                            "type": "error",
                            "data": {"message": "Credential not found"}
                        })
                        continue
                except Exception as e:
                    print(f"[WS] Error loading credential: {str(e)}")
                    await websocket.send_json({
                        "type": "error",
                        "data": {"message": f"Failed to load credential: {str(e)}"}
                    })
                    continue
            
            # Setup provider
            try:
                provider_enum = AIProvider(provider)
                config_manager.set_current_provider(provider_enum, model)
            except Exception as e:
                await websocket.send_json({
                    "type": "error",
                    "data": {"message": f"Configuration error: {str(e)}"}
                })
                continue
            
            # Create sandbox
            tmp_dir = os.getenv('TMP_DIR', '/tmp/jupyter-agent')
            session_tmp_dir = os.path.join(tmp_dir, session_id)
            os.makedirs(session_tmp_dir, exist_ok=True)
            
            # Download attachments if provided
            attachment_dir = os.path.join(session_tmp_dir, 'attachments')
            attachment_files = []
            if attachment_keys:
                try:
                    print(f"[WS] Downloading {len(attachment_keys)} attachments")
                    downloaded = ensure_attachments(attachment_keys, attachment_dir)
                    attachment_files = downloaded
                    print(f"[WS] Downloaded {len(downloaded)} attachments to {attachment_dir}")
                except Exception as e:
                    print(f"[WS] Error downloading attachments: {str(e)}")
                    await websocket.send_json({
                        "type": "error",
                        "data": {"message": f"Failed to download attachments: {str(e)}"}
                    })
                    continue
            
            if session_id not in SANDBOXES:
                SANDBOXES[session_id] = create_sandbox(session_tmp_dir)
            sbx = SANDBOXES[session_id]
            
            # Initialize messages with system prompt
            attachment_info = ""
            if attachment_files:
                attachment_info = "\n\nUploaded files available in './attachments/' directory:\n"
                for att in attachment_files:
                    attachment_info += f"- {att.original_name} (path: {att.local_path})\n"
            
            system_prompt = f"""You are a coding agent with access to a Jupyter Kernel. 
When possible break down tasks step-by-step.
Available packages: pandas, numpy, matplotlib, seaborn, plotly, scikit-learn, and more.
If you need to install additional packages:
1. install uv first with `pip install uv` 
2. then use uv to install the package with `uv pip install PACKAGE_NAME --system`.{attachment_info}
"""
            message_history = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_input}
            ]
            
            # Get config
            litellm_config = config_manager.get_litellm_config()
            
            # Execute and stream results LIVE
            try:
                print(f"[WS] Starting notebook execution")
                last_html = ""
                last_notebook_data = None
                
                for notebook_html, notebook_data, messages in run_interactive_notebook(
                    litellm_config, message_history, sbx
                ):
                    # Only send if HTML changed (avoid duplicate sends)
                    if notebook_html != last_html:
                        print(f"[WS] Sending notebook update ({len(notebook_html)} chars)")
                        await websocket.send_json({
                            "type": "notebook_update",
                            "data": {
                                "notebook_html": notebook_html,
                                "mode": "generating"
                            }
                        })
                        last_html = notebook_html
                        last_notebook_data = notebook_data
                        # Small delay to allow frontend to update
                        await asyncio.sleep(0.1)
                
                # Send completion
                print(f"[WS] Execution complete, sending done")
                if target_notebook and last_notebook_data is not None:
                    save_notebook_files(
                        target_notebook.workspace_id,
                        target_notebook.id,
                        last_notebook_data,
                        last_html,
                    )

                    target_notebook.file_path = f"minio://{settings.MINIO_BUCKET_NAME}/workspaces/{target_notebook.workspace_id}/{target_notebook.id}.ipynb"
                    target_notebook.last_accessed = datetime.utcnow()
                    db.commit()
                    db.refresh(target_notebook)

                await websocket.send_json({
                    "type": "done",
                    "data": {
                        "notebook_html": last_html,
                        "session_id": session_id
                    }
                })
                
            except Exception as e:
                print(f"[WS] Execution error: {str(e)}")
                import traceback
                traceback.print_exc()
                await websocket.send_json({
                    "type": "error",
                    "data": {"message": f"Execution error: {str(e)}"}
                })
    
    except WebSocketDisconnect:
        print(f"[WS] Client disconnected: {session_id}")
        # Cleanup sandbox when client disconnects
        if session_id in SANDBOXES:
            try:
                SANDBOXES[session_id].close()
                del SANDBOXES[session_id]
            except:
                pass
