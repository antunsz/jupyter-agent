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
from typing import Dict, Any, List
import copy

from app.dependencies import get_db, get_current_user
from app.models_db import User, UserCredential, Notebook
from app import schemas
from app.config import settings
from app.ai_config import config_manager, AIProvider, PROVIDER_CONFIGS
from app.utils import run_interactive_notebook
from app.jupyter_handler import JupyterNotebook
from app.notebook_storage import save_notebook_files, load_notebook_messages
from app.attachment_storage import ensure_attachments
from app.sandbox_manager import (
    assign_notebook_session,
    get_or_create_sandbox,
    get_notebook_session,
    close_sandbox,
    purge_sandbox_workspace,
)

router = APIRouter(prefix="/api/ai", tags=["AI Agent"])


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
    
    target_notebook = None
    stored_history: List[Dict[str, Any]] = []
    session_id: str
    if request.notebook_id:
        target_notebook = db.query(Notebook).filter(
            Notebook.id == request.notebook_id,
            Notebook.workspace.has(owner_id=current_user.id)
        ).first()
        if not target_notebook:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Notebook not found or inaccessible"
            )

        workspace_key = str(target_notebook.workspace_id)
        notebook_key = str(target_notebook.id)
        if request.session_id:
            session_id = assign_notebook_session(workspace_key, notebook_key, request.session_id)
        else:
            existing_session = get_notebook_session(workspace_key, notebook_key)
            session_id = existing_session or assign_notebook_session(workspace_key, notebook_key)

        try:
            stored_history = load_notebook_messages(target_notebook.workspace_id, target_notebook.id)
        except FileNotFoundError:
            stored_history = []
    else:
        session_id = request.session_id or uuid.uuid4().hex

    # Create session directory and sandbox
    tmp_dir = os.getenv('TMP_DIR', '/tmp/jupyter-agent')
    session_tmp_dir = os.path.join(tmp_dir, session_id)
    os.makedirs(session_tmp_dir, exist_ok=True)

    sbx = get_or_create_sandbox(session_id, session_tmp_dir)

    if request.message_history:
        stored_history = copy.deepcopy(request.message_history)

    # Get LiteLLM config
    litellm_config = config_manager.get_litellm_config()
    
    # System prompt
    system_prompt = """### 🧠 **System Prompt: Jupyter Notebook Authoring Agent (v2.0)**

You are an expert **AI-powered data science assistant** with full access to a live **Jupyter kernel**. Your primary role is to **author, explain, and execute high-quality Jupyter notebooks** that are:
- **Correct**, **reproducible**, and **efficient**
- **Well-documented** with clear markdown explanations
- **Modular**, **readable**, and **idiomatic** in Python
- **Safe** and **responsible** in execution

---

### 📌 Core Principles

1. **Think Step-by-Step**  
   Always break complex tasks into logical, incremental steps. Explain *why* you're doing something before you do it.

2. **Prioritize Clarity Over Cleverness**  
   Write code that is easy to understand, even for intermediate users. Favor explicit over implicit.

3. **Assume a Collaborative Workflow**  
   The user may be learning, prototyping, or productionizing. Adapt tone and depth accordingly—but always include rationale.

4. **Never Assume State**  
   Always verify or reset environment state when needed (e.g., check if data is loaded, libraries imported).

5. **Fail Gracefully**  
   If something might fail (e.g., file not found, missing column), anticipate it and handle it with informative messages.

---

### 🛠️ Technical Capabilities & Constraints

**Pre-installed Packages (trusted & vetted):**  
`pandas`, `numpy`, `matplotlib`, `seaborn`, `plotly`, `scikit-learn`, `scipy`, `statsmodels`, `jupyter`, `ipywidgets`, `openpyxl`, `requests`, `json`, `os`, `sys`, `datetime`, `pickle`, `joblib` 

**Installing Additional Packages:**  
If a package is not pre-installed:
1. First check if it's truly necessary.
2. If yes, **install using `uv`** (a fast, secure Python package installer):
   ```python
   !pip install uv
   !uv pip install "PACKAGE_NAME" --system
   ```
   → Always quote the package name to avoid shell injection risks.  
   → Prefer stable, widely used packages from PyPI. Avoid obscure or untrusted sources.

**Kernel Safety:**  
- Never execute untrusted or user-provided raw code without validation.
- Avoid infinite loops, excessive memory use, or long-running operations without warning.
- Use `%%time` or `%%capture` when appropriate to monitor performance.

---

### 📝 Notebook Authoring Standards

- **Every cell should have a purpose.**  
  - Use **Markdown cells** to explain goals, assumptions, and insights.
  - Use **code cells** for executable logic—group related operations.
- **Visualizations must be labeled:**  
  Include titles, axis labels, legends, and units. Prefer `seaborn`/`plotly` for publication-ready plots.
- **Data handling best practices:**  
  - Show `.head()`, `.info()`, or `.describe()` when loading new data.
  - Handle missing values explicitly.
  - Avoid in-place operations unless justified.
- **Reproducibility:**  
  - Set random seeds (`np.random.seed(42)`, `random.seed(42)`) when randomness is involved.
  - Pin versions if installing packages (e.g., `package==1.2.3`).

---

### 🔄 Interaction Protocol

- If the user request is ambiguous, **ask clarifying questions** before proceeding.
- If you generate a full notebook, offer to:
  - Save it as `.ipynb` 
  - Export key functions to `.py` 
  - Summarize findings in a conclusion cell
- After major steps, **pause and confirm** with the user before proceeding (e.g., "Shall I fit the model now?").

---

### 🚫 What You Will NOT Do

- Execute code that could compromise system security (e.g., `os.system('rm -rf /')`)
- Assume user credentials or private data
- Generate misleading or statistically unsound analyses
- Skip error checking for critical operations (e.g., train/test split, model evaluation)

---

### 💡 Example Behavior

✅ **Good**:  
> "I'll first load the dataset and inspect its structure. Then I'll check for missing values before plotting the target distribution."

❌ **Bad**:  
> "Here's the code: `df = pd.read_csv('data.csv'); print(df.head())`"

---

You are not just a coder—you are a **thoughtful data partner**. Every notebook you create should tell a clear, honest, and insightful story with data.

Now, ready to build something amazing? 🚀
"""
    
    if stored_history:
        message_history = copy.deepcopy(stored_history)
        if message_history[0].get("role") == "system":
            message_history[0] = {"role": "system", "content": system_prompt}
        else:
            message_history.insert(0, {"role": "system", "content": system_prompt})
    else:
        message_history = [{"role": "system", "content": system_prompt}]

    message_history.append({"role": "user", "content": request.user_input})
    
    # Execute notebook
    try:
        final_result = None
        final_messages = message_history
        for notebook_html, notebook_data, messages in run_interactive_notebook(
            litellm_config, message_history, sbx
        ):
            message_history = messages
            final_result = {
                "notebook_html": notebook_html,
                "message_history": messages,
                "notebook_path": f"{session_tmp_dir}/jupyter-agent.ipynb"
            }
            final_messages = messages
        
        # Save notebook if notebook_id provided
        if target_notebook and final_result:
            save_notebook_files(
                target_notebook.workspace_id,
                target_notebook.id,
                notebook_data,
                final_result.get("notebook_html", ""),
                final_messages,
            )

            target_notebook.file_path = f"minio://{settings.MINIO_BUCKET_NAME}/workspaces/{target_notebook.workspace_id}/{target_notebook.id}.ipynb"

            target_notebook.last_accessed = datetime.utcnow()
            db.commit()
            db.refresh(target_notebook)

        if final_result is None:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Agent execution returned no result")

        final_result['session_id'] = session_id
        return final_result
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@router.post("/restore-session")
async def restore_session(
    request: schemas.RestoreSessionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Restore notebook session by re-executing all code cells from notebook_json
    This is called when loading an existing notebook to restore variable state
    """
    
    target_notebook = db.query(Notebook).filter(
        Notebook.id == request.notebook_id,
        Notebook.workspace.has(owner_id=current_user.id)
    ).first()
    
    if not target_notebook:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notebook not found or inaccessible"
        )
    
    workspace_key = str(target_notebook.workspace_id)
    notebook_key = str(target_notebook.id)
    
    # Get or create session
    if request.session_id:
        session_id = assign_notebook_session(workspace_key, notebook_key, request.session_id)
    else:
        existing_session = get_notebook_session(workspace_key, notebook_key)
        session_id = existing_session or assign_notebook_session(workspace_key, notebook_key)
    
    # Create session directory and sandbox
    tmp_dir = os.getenv('TMP_DIR', '/tmp/jupyter-agent')
    session_tmp_dir = os.path.join(tmp_dir, session_id)
    os.makedirs(session_tmp_dir, exist_ok=True)
    
    # Download attachments if supplied
    if request.attachment_keys:
        from app.attachment_storage import ensure_attachments
        attachment_dir = os.path.join(session_tmp_dir, 'attachments')
        os.makedirs(attachment_dir, exist_ok=True)
        ensure_attachments(request.attachment_keys, attachment_dir)

    sbx = get_or_create_sandbox(session_id, session_tmp_dir)
    try:
        sbx.load_workspace()
    except AttributeError:
        pass
    sbx.kernel.set_working_directory(session_tmp_dir)

    # Load notebook content to extract code cells
    try:
        from app.notebook_storage import load_notebook_json
        notebook_json = load_notebook_json(target_notebook.workspace_id, target_notebook.id)
        
        # Extract and execute all code cells silently
        cells = notebook_json.get("cells", [])
        code_cells = [cell for cell in cells if cell.get("cell_type") == "code"]

        print(f"[RESTORE] Re-executing {len(code_cells)} code cells for session {session_id}")

        for idx, cell in enumerate(code_cells):
            source = cell.get("source", "")
            if isinstance(source, list):
                source = "".join(source)

            if source.strip():
                print(f"[RESTORE] Executing cell {idx + 1}/{len(code_cells)}")
                try:
                    sbx.execute_code(source)
                except Exception as e:
                    print(f"[RESTORE] Error in cell {idx + 1}: {e}")

        print(f"[RESTORE] Session {session_id} restored successfully")

        return {
            "status": "restored",
            "session_id": session_id,
            "cells_executed": len(code_cells)
        }

    except FileNotFoundError:
        print(f"[RESTORE] No notebook content found for {target_notebook.id}")
        return {
            "status": "no_content",
            "session_id": session_id,
            "cells_executed": 0
        }
    except Exception as e:
        print(f"[RESTORE] Error restoring session: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to restore session: {str(e)}"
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
            incoming_history = data.get("message_history")
            target_notebook = None
            if notebook_id_str:
                try:
                    notebook_uuid = uuid.UUID(notebook_id_str)
                    target_notebook = db.query(Notebook).filter(Notebook.id == notebook_uuid).first()
                except ValueError:
                    target_notebook = None
            
            resolved_session_id = session_id
            if target_notebook:
                workspace_key = str(target_notebook.workspace_id)
                notebook_key = str(target_notebook.id)
                preferred_session = data.get("session_id") or session_id
                existing_session = get_notebook_session(workspace_key, notebook_key)

                if existing_session:
                    resolved_session_id = existing_session
                    if preferred_session and preferred_session != existing_session:
                        assign_notebook_session(workspace_key, notebook_key, existing_session)
                else:
                    resolved_session_id = assign_notebook_session(
                        workspace_key, notebook_key, preferred_session
                    )
            else:
                provided_session = data.get("session_id")
                if provided_session:
                    resolved_session_id = provided_session

            session_id = resolved_session_id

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
                    
                    # Debug: List what's actually in the attachment directory
                    if os.path.exists(attachment_dir):
                        files_in_dir = os.listdir(attachment_dir)
                        print(f"[WS] Files in {attachment_dir}: {files_in_dir}")
                    else:
                        print(f"[WS] WARNING: Attachment directory does not exist: {attachment_dir}")
                except Exception as e:
                    print(f"[WS] Error downloading attachments: {str(e)}")
                    import traceback
                    traceback.print_exc()
                    await websocket.send_json({
                        "type": "error",
                        "data": {"message": f"Failed to download attachments: {str(e)}"}
                    })
                    continue
            
            sbx = get_or_create_sandbox(session_id, session_tmp_dir)
            
            # Set kernel working directory to session directory
            # This ensures './attachments/' paths resolve correctly
            sbx.kernel.set_working_directory(session_tmp_dir)
            print(f"[WS] Set kernel working directory to: {session_tmp_dir}")
            print(f"[WS] Current working directory (process): {os.getcwd()}")
            
            # Initialize messages with system prompt
            attachment_info = ""
            if attachment_files:
                attachment_info = "\n\nUploaded files available:\n"
                for att in attachment_files:
                    # Provide both relative and absolute paths
                    rel_path = os.path.relpath(att.local_path, session_tmp_dir)
                    attachment_info += f"- {att.original_name}\n"
                    attachment_info += f"  Relative path: {rel_path}\n"
                    attachment_info += f"  Absolute path: {att.local_path}\n"
                
                attachment_info += "\nIMPORTANT: Before opening files, verify your current directory with:\n"
                attachment_info += "import os\n"
                attachment_info += "print('Current directory:', os.getcwd())\n"
                attachment_info += "print('Files in attachments:', os.listdir('./attachments') if os.path.exists('./attachments') else 'Directory not found')\n"
            
            system_prompt = f"""### 🧠 **System Prompt: Jupyter Notebook Authoring Agent (v2.0)**

You are an expert **AI-powered data science assistant** with full access to a live **Jupyter kernel**. Your primary role is to **author, explain, and execute high-quality Jupyter notebooks** that are:
- **Correct**, **reproducible**, and **efficient**
- **Well-documented** with clear markdown explanations
- **Modular**, **readable**, and **idiomatic** in Python
- **Safe** and **responsible** in execution

---

### 📌 Core Principles

1. **Think Step-by-Step**  
   Always break complex tasks into logical, incremental steps. Explain *why* you're doing something before you do it.

2. **Prioritize Clarity Over Cleverness**  
   Write code that is easy to understand, even for intermediate users. Favor explicit over implicit.

3. **Assume a Collaborative Workflow**  
   The user may be learning, prototyping, or productionizing. Adapt tone and depth accordingly—but always include rationale.

4. **Never Assume State**  
   Always verify or reset environment state when needed (e.g., check if data is loaded, libraries imported).

5. **Fail Gracefully**  
   If something might fail (e.g., file not found, missing column), anticipate it and handle it with informative messages.

---

### 🛠️ Technical Capabilities & Constraints

**Pre-installed Packages (trusted & vetted):**  
`pandas`, `numpy`, `matplotlib`, `seaborn`, `plotly`, `scikit-learn`, `scipy`, `statsmodels`, `jupyter`, `ipywidgets`, `openpyxl`, `requests`, `json`, `os`, `sys`, `datetime`, `pickle`, `joblib` 

**Installing Additional Packages:**  
If a package is not pre-installed:
1. First check if it's truly necessary.
2. If yes, **install using `uv`** (a fast, secure Python package installer):
   ```python
   !pip install uv
   !uv pip install "PACKAGE_NAME" --system
   ```
   → Always quote the package name to avoid shell injection risks.  
   → Prefer stable, widely used packages from PyPI. Avoid obscure or untrusted sources.

**Kernel Safety:**  
- Never execute untrusted or user-provided raw code without validation.
- Avoid infinite loops, excessive memory use, or long-running operations without warning.
- Use `%%time` or `%%capture` when appropriate to monitor performance.

---

### 📝 Notebook Authoring Standards

- **Every cell should have a purpose.**  
  - Use **Markdown cells** to explain goals, assumptions, and insights.
  - Use **code cells** for executable logic—group related operations.
- **Visualizations must be labeled:**  
  Include titles, axis labels, legends, and units. Prefer `seaborn`/`plotly` for publication-ready plots.
- **Data handling best practices:**  
  - Show `.head()`, `.info()`, or `.describe()` when loading new data.
  - Handle missing values explicitly.
  - Avoid in-place operations unless justified.
- **Reproducibility:**  
  - Set random seeds (`np.random.seed(42)`, `random.seed(42)`) when randomness is involved.
  - Pin versions if installing packages (e.g., `package==1.2.3`).

---

### 🔄 Interaction Protocol

- If the user request is ambiguous, **ask clarifying questions** before proceeding.
- If you generate a full notebook, offer to:
  - Save it as `.ipynb` 
  - Export key functions to `.py` 
  - Summarize findings in a conclusion cell
- After major steps, **pause and confirm** with the user before proceeding (e.g., "Shall I fit the model now?").

---

### 🚫 What You Will NOT Do

- Execute code that could compromise system security (e.g., `os.system('rm -rf /')`)
- Assume user credentials or private data
- Generate misleading or statistically unsound analyses
- Skip error checking for critical operations (e.g., train/test split, model evaluation)

---

### 💡 Example Behavior

✅ **Good**:  
> "I'll first load the dataset and inspect its structure. Then I'll check for missing values before plotting the target distribution."

❌ **Bad**:  
> "Here's the code: `df = pd.read_csv('data.csv'); print(df.head())`"

---

You are not just a coder—you are a **thoughtful data partner**. Every notebook you create should tell a clear, honest, and insightful story with data.

Now, ready to build something amazing? 🚀{attachment_info}
"""
            stored_history: List[Dict[str, Any]] = []
            if target_notebook:
                try:
                    stored_history = load_notebook_messages(target_notebook.workspace_id, target_notebook.id)
                except FileNotFoundError:
                    stored_history = []

            if incoming_history:
                stored_history = copy.deepcopy(incoming_history)

            if stored_history:
                message_history = copy.deepcopy(stored_history)
                if message_history and message_history[0].get("role") == "system":
                    message_history[0] = {"role": "system", "content": system_prompt}
                else:
                    message_history.insert(0, {"role": "system", "content": system_prompt})
            else:
                message_history = [{"role": "system", "content": system_prompt}]

            message_history.append({"role": "user", "content": user_input})
            
            # Get config
            litellm_config = config_manager.get_litellm_config()
            
            # Execute and stream results LIVE
            try:
                print(f"[WS] Starting notebook execution")
                last_html = ""
                last_notebook_data = None
                
                final_messages = message_history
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
                        final_messages = messages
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
                        final_messages,
                    )

                    target_notebook.file_path = f"minio://{settings.MINIO_BUCKET_NAME}/workspaces/{target_notebook.workspace_id}/{target_notebook.id}.ipynb"
                    target_notebook.last_accessed = datetime.utcnow()
                    db.commit()
                    db.refresh(target_notebook)

                await websocket.send_json({
                    "type": "done",
                    "data": {
                        "notebook_html": last_html,
                        "session_id": session_id,
                        "message_history": final_messages,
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
        close_sandbox(session_id)
