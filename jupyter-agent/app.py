import os

# Configure LiteLLM before import to prevent startup validation
os.environ["LITELLM_LOG"] = "ERROR"
os.environ["LITELLM_DROP_PARAMS"] = "true"

import gradio as gr
from gradio.utils import get_space
from huggingface_hub import InferenceClient
from local_jupyter import create_sandbox
from pathlib import Path
from transformers import AutoTokenizer
import json
from openai import OpenAI
import litellm
from huggingface_hub import HfApi, HfFolder
from jupyter_handler import JupyterNotebook
from config import config_manager, AIProvider, PROVIDER_CONFIGS
from user_manager import get_user_manager
from i18n import i18n, t, set_language, get_available_languages

if not get_space():
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except (ImportError, ModuleNotFoundError):
        pass

from utils import (
    run_interactive_notebook,
)

# Initialize user manager
user_manager = get_user_manager()

# Remove E2B_API_KEY requirement since we're using local execution
# E2B_API_KEY = os.environ.get("E2B_API_KEY", "")
# Authentication functions
def login_user(username, password):
    """Handle user login"""
    if not username or not password:
        return False, "Please enter both username and password", "", ""
    
    session_token = user_manager.authenticate_user(username, password)
    if session_token:
        return True, f"Welcome back, {username}!", session_token, username
    else:
        return False, "Invalid username or password", "", ""

def register_user(username, password, confirm_password):
    """Handle user registration"""
    if not username or not password:
        return False, "Please enter both username and password"
    
    if password != confirm_password:
        return False, "Passwords do not match"
    
    if len(password) < 6:
        return False, "Password must be at least 6 characters long"
    
    if user_manager.create_user(username, password):
        return True, f"Account created successfully for {username}!"
    else:
        return False, "Username already exists"

def logout_user(session_token):
    """Handle user logout"""
    if session_token:
        user_manager.logout_user(session_token)
    return "", "", False

def validate_session(session_token):
    """Validate user session"""
    if not session_token:
        return False, ""
    
    username = user_manager.validate_session(session_token)
    if username:
        return True, username
    else:
        return False, ""

# Workspace management functions
def create_workspace(session_token, workspace_name, workspace_description):
    """Create a new workspace"""
    is_valid, username = validate_session(session_token)
    if not is_valid:
        return "Session expired. Please login again.", [], []
    
    if not workspace_name:
        return "Please enter a workspace name.", [], []
    
    workspace_id = user_manager.create_workspace(workspace_name, workspace_description, username)
    print(f"DEBUG: Created workspace_id: {workspace_id}")  # Debug log
    
    workspaces = user_manager.get_user_workspaces(username)
    print(f"DEBUG: Retrieved workspaces count: {len(workspaces) if workspaces else 0}")  # Debug log
    print(f"DEBUG: Workspaces data: {workspaces}")  # Debug log
    
    formatted_workspaces = format_workspaces_for_cards(workspaces)
    print(f"DEBUG: Formatted workspaces count: {len(formatted_workspaces) if formatted_workspaces else 0}")  # Debug log
    
    return f"Workspace '{workspace_name}' created successfully!", formatted_workspaces, []

def get_user_workspaces(session_token):
    """Get user's workspaces"""
    is_valid, username = validate_session(session_token)
    if not is_valid:
        return [], []
    
    workspaces = user_manager.get_user_workspaces(username)
    return format_workspaces_for_cards(workspaces), []

def format_workspaces_for_cards(workspaces):
    """Format workspaces for card display"""
    if not workspaces:
        return []
    
    formatted = []
    for ws in workspaces:
        # Handle dataclass objects (Workspace)
        if hasattr(ws, 'id') and hasattr(ws, 'name'):
            notebook_count = len(getattr(ws, 'notebooks', []))
            formatted.append({
                'id': str(ws.id),
                'name': ws.name,
                'description': ws.description or '',
                'color': getattr(ws, 'color', 'default'),  # Include color field
                'notebook_count': notebook_count,
                'updated_at': str(ws.updated_at)[:10] if ws.updated_at else '',
                'created_at': str(ws.created_at)[:10] if ws.created_at else ''
            })
        # Handle dictionary objects (legacy support)
        elif isinstance(ws, dict):
            notebook_count = len(ws.get('notebooks', []))
            formatted.append({
                'id': ws['id'],
                'name': ws['name'],
                'description': ws['description'],
                'color': ws.get('color', 'default'),  # Include color field
                'notebook_count': notebook_count,
                'updated_at': ws['updated_at'][:10],
                'created_at': ws['created_at'][:10]
            })
    
    return formatted

def format_workspaces_for_display(workspaces):
    """Format workspaces for display in Gradio table (legacy)"""
    if not workspaces:
        return [["No workspaces found. Create your first workspace!"]]
    
    formatted = []
    for ws in workspaces:
        notebook_count = len(ws.get('notebooks', []))
        formatted.append([
            ws['name'],
            ws['description'][:50] + "..." if len(ws['description']) > 50 else ws['description'],
            f"{notebook_count} notebooks",
            ws['updated_at'][:10]  # Just the date part
        ])
    
    return formatted

def enter_workspace(session_token, workspace_id):
    """Enter a workspace and show its details"""
    is_valid, username = validate_session(session_token)
    if not is_valid:
        return "Session expired. Please login again.", "", "", ""
    
    workspace = user_manager.get_workspace(workspace_id, username)
    if not workspace:
        return "Workspace not found or access denied.", "", "", ""
    
    notebooks = user_manager.get_workspace_notebooks(workspace_id)
    notebooks_html = generate_notebooks_html(notebooks)
    
    # Handle both dataclass and dictionary workspace objects
    workspace_name = workspace.name if hasattr(workspace, 'name') else workspace['name']
    
    return (
        "",  # Remove the "Entered workspace" message
        notebooks_html,
        workspace_name,
        workspace_id
    )

def create_notebook_in_workspace(session_token, workspace_id, notebook_name):
    """Create a new notebook in the current workspace"""
    print(f"\n=== CREATE NOTEBOOK FUNCTION CALLED ===")
    print(f"Session token: {session_token[:16] if session_token else 'None'}...")
    print(f"Workspace ID: '{workspace_id}' (type: {type(workspace_id)})")
    print(f"Notebook name: '{notebook_name}'")
    print(f"========================================\n")
    
    is_valid, username = validate_session(session_token)
    if not is_valid:
        print(f"DEBUG: Session validation failed")
        return "Session expired. Please login again.", ""
    
    if not notebook_name:
        print(f"DEBUG: Empty notebook name")
        return "Please enter a notebook name.", ""
    
    # Debug logging
    print(f"DEBUG: create_notebook_in_workspace called")
    print(f"DEBUG: notebook_name='{notebook_name}', workspace_id='{workspace_id}' (type: {type(workspace_id)}), username='{username}'")
    
    # Validate workspace_id is not empty
    if not workspace_id or workspace_id.strip() == "":
        print(f"DEBUG: Empty workspace_id detected: '{workspace_id}'")
        return "Error: No workspace selected. Please select a workspace first.", ""
    
    # Create file path for the notebook
    file_path = f"workspaces/{workspace_id}/{notebook_name}.ipynb"
    print(f"DEBUG: Calling user_manager.create_notebook with file_path='{file_path}'")
    
    notebook_id = user_manager.create_notebook(notebook_name, workspace_id, file_path)
    print(f"DEBUG: user_manager.create_notebook returned: '{notebook_id}' (type: {type(notebook_id)})")
    
    if notebook_id:
        print(f"DEBUG: Notebook creation successful, getting workspace notebooks")
        notebooks = user_manager.get_workspace_notebooks(workspace_id)
        print(f"DEBUG: Found {len(notebooks) if notebooks else 0} notebooks in workspace")
        notebooks_html = generate_notebooks_html(notebooks)
        print(f"DEBUG: Generated notebooks HTML, length: {len(notebooks_html)}")
        return f"Notebook '{notebook_name}' created successfully!", notebooks_html
    else:
        print(f"DEBUG: Notebook creation failed, notebook_id was: {notebook_id}")
        return "Failed to create notebook. Please check workspace access.", ""

def delete_notebook(session_token, workspace_id, notebook_id):
    """Delete a notebook from workspace"""
    is_valid, username = validate_session(session_token)
    if not is_valid:
        return "Session expired. Please login again.", ""
    
    if user_manager.delete_notebook(notebook_id):
        notebooks = user_manager.get_workspace_notebooks(workspace_id)
        notebooks_html = generate_notebooks_html(notebooks)
        return "Notebook deleted successfully!", notebooks_html
    else:
        return "Failed to delete notebook.", ""

def update_workspace_color(session_token, workspace_id, color):
    """Update workspace color"""
    is_valid, username = validate_session(session_token)
    if not is_valid:
        return "Session expired. Please login again.", []
    
    if not workspace_id or not color:
        return "Invalid workspace ID or color.", []
    
    # Update the color in the database
    success = user_manager.update_workspace_color(workspace_id, color)
    if success:
        # Get updated workspaces and regenerate cards
        workspaces = user_manager.get_user_workspaces(username)
        updated_workspaces = format_workspaces_for_cards(workspaces)
        return f"✅ Workspace color updated to {color}!", updated_workspaces
    else:
        return "❌ Failed to update workspace color.", []

def open_notebook(session_token, workspace_id, notebook_id):
    """Open a notebook by navigating to AI Agent page (DB-backed)."""
    is_valid, username = validate_session(session_token)
    if not is_valid:
        return "Session expired. Please login again.", gr.update(visible=True), gr.update(visible=False), gr.update(visible=False), "", "", ""

    try:
        # Load notebook from DB
        nb = user_manager.get_notebook(notebook_id)
        if not nb:
            return "Notebook not found.", gr.update(visible=True), gr.update(visible=True), gr.update(visible=False), "", "", ""

        # Optionally update last accessed timestamp
        try:
            user_manager.update_notebook_access(notebook_id)
        except Exception:
            pass

        notebook_name = nb.name
        created_date = (nb.created_at[:10] if getattr(nb, 'created_at', None) else 'Unknown')
        updated_date = (nb.updated_at[:10] if getattr(nb, 'updated_at', None) else 'Unknown')

        # Create context display for the notebook
        notebook_context = f"""
        <div class="notebook-context-card">
            <div class="notebook-context-header">
                <div class="notebook-context-icon">📓</div>
                <div>
                    <h3 class="notebook-context-title">Working on: {notebook_name}</h3>
                    <div class="notebook-context-meta">
                        Created: {created_date} • Updated: {updated_date}
                    </div>
                </div>
            </div>
            <div class="notebook-context-description">
                🚀 Use the AI agent below to analyze data, create visualizations, and execute code for this notebook.
            </div>
        </div>
        """

        contextual_prompt = (
            f"I'm working on a notebook called '{notebook_name}'. Please help me with data analysis, visualization, and code execution for this project."
        )

        message = f"✅ Opened notebook: **{notebook_name}**"
        # Hide dashboard, hide workspace_detail, show ai_agent_page
        return (
            message,
            gr.update(visible=False),
            gr.update(visible=False),
            gr.update(visible=True),
            notebook_context,
            contextual_prompt,
            notebook_name,
        )
    except Exception as e:
        return (
            f"Error opening notebook: {str(e)}",
            gr.update(visible=True),
            gr.update(visible=True),
            gr.update(visible=False),
            "",
            "",
            "",
        )

def back_to_notebooks(session_token):
    """Navigate back from AI Agent page to notebooks page"""
    is_valid, username = validate_session(session_token)
    if not is_valid:
        return gr.update(visible=True), gr.update(visible=False), gr.update(visible=False)  # Back to dashboard
    
    # Hide AI Agent page, show workspace detail page, hide dashboard
    return gr.update(visible=False), gr.update(visible=True), gr.update(visible=False)

def delete_workspace(session_token, workspace_id):
    """Delete selected workspace"""
    is_valid, username = validate_session(session_token)
    if not is_valid:
        return "Session expired. Please login again.", []
    
    if not workspace_id:
        return "Please select a workspace to delete.", []
    
    workspace = user_manager.get_workspace(workspace_id, username)
    if workspace and user_manager.delete_workspace(workspace_id):
        updated_workspaces = user_manager.get_user_workspaces(username)
        return f"Workspace '{workspace['name']}' deleted successfully!", format_workspaces_for_cards(updated_workspaces)
    else:
        return "Failed to delete workspace.", []

def generate_notebooks_html(notebooks):
    """Generate HTML for notebook card display - similar to workspace cards"""
    print(f"DEBUG: generate_notebooks_html called with {len(notebooks) if notebooks else 0} notebooks")
    print(f"DEBUG: notebooks type: {type(notebooks)}, content: {notebooks}")
    
    if not notebooks:
        print(f"DEBUG: No notebooks found, returning create first notebook card")
        return '''
        <div class="notebook-list">
            <div class="notebook-card create-notebook-card" data-action="create">
                <div style="font-size: 48px; margin-bottom: 16px; color: var(--color-primary-500);">📓</div>
                <h3 style="color: var(--text-primary); margin-bottom: 8px;">Create Your First Notebook</h3>
                <p style="color: var(--text-muted); margin: 0;">Start analyzing data with AI-powered notebooks</p>
            </div>
        </div>
        '''
    
    notebooks_html = '<div class="notebook-list">'
    
    # Color options for notebooks (cycling through them)
    colors = ['blue', 'green', 'purple', 'orange', 'teal', 'pink', 'indigo', 'red']
    
    for i, notebook in enumerate(notebooks):
        print(f"DEBUG: Processing notebook {i}: type={type(notebook)}, content={notebook}")
        
        try:
            # Handle both dataclass and dictionary notebook objects
            if hasattr(notebook, 'name'):  # Dataclass object
                notebook_name = notebook.name
                notebook_id = notebook.id
                created_at = notebook.created_at
                updated_at = notebook.updated_at
            else:  # Dictionary object
                notebook_name = notebook['name']
                notebook_id = notebook['id']
                created_at = notebook.get('created_at', '')
                updated_at = notebook.get('updated_at', '')
            
            # Format the date
            created_date = created_at[:10] if created_at else 'Unknown'
            updated_date = updated_at[:10] if updated_at else 'Unknown'
            
            # Assign color based on index
            color = colors[i % len(colors)]
            
            print(f"DEBUG: Formatted notebook - name='{notebook_name}', id='{notebook_id}', created='{created_date}', updated='{updated_date}'")
            
            notebooks_html += f'''
            <div class="notebook-card color-{color}" data-notebook-id="{notebook_id}">
                <div class="notebook-card-icon">📓</div>
                <div class="notebook-card-title">{notebook_name}</div>
                <div class="notebook-card-stats">
                    <span>Created: {created_date}</span>
                    <span>Updated: {updated_date}</span>
                </div>
                <div class="notebook-actions" role="group" aria-label="Notebook actions">
                    <button class="notebook-btn open-btn btn btn-primary" data-notebook-id="{notebook_id}" data-action="open" type="button">
                        Open
                    </button>
                    <button class="notebook-btn delete-btn btn btn-secondary" data-notebook-id="{notebook_id}" data-action="delete" type="button">
                        Delete
                    </button>
                </div>
            </div>
            '''
            
        except Exception as e:
            print(f"DEBUG: Error processing notebook {i}: {e}")
            print(f"DEBUG: Notebook object: {notebook}")
    
    # Add "Create New Notebook" card at the end
    notebooks_html += '''
    <div class="notebook-card create-notebook-card" data-action="create">
        <div style="font-size: 48px; margin-bottom: 16px; color: var(--color-primary-500);">➕</div>
        <h3 style="color: var(--text-primary); margin-bottom: 8px;">Create New Notebook</h3>
        <p style="color: var(--text-muted); margin: 0;">Add another notebook to this workspace</p>
    </div>
    '''
    
    notebooks_html += '</div>'
    print(f"DEBUG: Final HTML length: {len(notebooks_html)}")
    return notebooks_html
DEFAULT_MAX_TOKENS = 512
SANDBOXES = {}
SANDBOX_TIMEOUT = 300
TMP_DIR = os.path.abspath(os.getenv('TMP_DIR', './tmp/')) + '/'
init_notebook = JupyterNotebook()

if not os.path.exists(TMP_DIR):
    try:
        os.makedirs(TMP_DIR, mode=0o755, exist_ok=True)
    except Exception as e:
        print(f"Warning: Could not create TMP_DIR {TMP_DIR}: {e}")

# Create default notebook file with proper error handling
try:
    notebook_path = os.path.join(TMP_DIR, "jupyter-agent.ipynb")
    with open(notebook_path, 'w', encoding='utf-8') as f:
        json.dump(JupyterNotebook().data, f, indent=2)
except PermissionError:
    print(f"Warning: Could not create default notebook at {notebook_path}. Will create when needed.")
except Exception as e:
    print(f"Warning: Error creating default notebook: {e}")

# Ensure tmp directory has correct permissions
try:
    os.chmod(TMP_DIR, 0o755)
except Exception as e:
    print(f"Warning: Could not chmod TMP_DIR {TMP_DIR}: {e}")

with open("ds-system-prompt.txt", "r") as f:
    DEFAULT_SYSTEM_PROMPT = f.read()
DEFAULT_SYSTEM_PROMPT = """You are a coding agent with access to a Jupyter Kernel. \
When possible break down tasks step-by-step. \
The following files are available (if any):
{}

List of available packages:
# Jupyter server requirements
jupyter-server==2.16.0
ipykernel==6.29.5
ipython==9.2.0

orjson==3.10.18
pandas==2.2.3
matplotlib==3.10.3
pillow==11.3.0

# Latest version for
e2b_charts

# Other packages
aiohttp==3.12.14
beautifulsoup4==4.13.4
bokeh==3.7.3
gensim==4.3.3 # unmaintained, blocking numpy and scipy bump
imageio==2.37.0
joblib==1.5.0
librosa==0.11.0
nltk==3.9.1
numpy==1.26.4 # bump blocked by gensim
numba==0.61.2
opencv-python==4.11.0.86
openpyxl==3.1.5
plotly==6.0.1
kaleido==1.0.0
pytest==8.3.5
python-docx==1.1.2
pytz==2025.2
requests==2.32.4
scikit-image==0.25.2
scikit-learn==1.6.1
scipy==1.13.1 # bump blocked by gensim
seaborn==0.13.2
soundfile==0.13.1
spacy==3.8.2 # doesn't work on 3.13.x
textblob==0.19.0
tornado==6.5.1
urllib3==2.5.0
xarray==2025.4.0
xlrd==2.0.1
sympy==1.14.0

If you need to install additional packages:
1. install uv first with `pip install uv` 
2. then use uv to install the package with `uv pip install PACKAGE_NAME --system`.

"""

def execute_jupyter_agent(
    user_input, files, message_history, provider_selection, model_selection, credential_id, request: gr.Request
):
    # Update configuration based on user inputs
    try:
        provider = AIProvider(provider_selection)

        # If a credential was selected, load it from DB and set api key/base url
        if credential_id:
            try:
                cred = user_manager.get_user_credential_by_id(credential_id)
                if cred is not None:
                    # cred may be dataclass or dict
                    api_key = getattr(cred, 'api_key', None) if hasattr(cred, 'api_key') else (cred.get('api_key') if isinstance(cred, dict) else None)
                    base_url = getattr(cred, 'base_url', None) if hasattr(cred, 'base_url') else (cred.get('base_url') if isinstance(cred, dict) else None)
                    if api_key:
                        config_manager.set_api_key(provider, api_key)
                    if base_url:
                        config_manager.set_base_url(provider, base_url)
            except Exception as e:
                print(f"Error loading credential from DB: {e}")

        # Set current provider and model (validates availability and model list)
        config_manager.set_current_provider(provider, model_selection)

    except Exception as e:
        error_msg = f"Configuration error: {str(e)}"
        yield init_notebook.render(), message_history, TMP_DIR+"jupyter-agent.ipynb", error_msg
        return

    # Determine a per-session working directory for sandbox and outputs
    session_tmp_dir = os.path.join(TMP_DIR, request.session_hash)
    try:
        os.makedirs(session_tmp_dir, exist_ok=True)
    except PermissionError:
        # Fallback to /tmp inside container
        fallback_root = os.path.abspath('/tmp/jupyter-agent')
        try:
            os.makedirs(fallback_root, exist_ok=True)
            os.chmod(fallback_root, 0o777)
        except Exception:
            pass
        session_tmp_dir = os.path.join(fallback_root, request.session_hash)
        os.makedirs(session_tmp_dir, exist_ok=True)

    if request.session_hash not in SANDBOXES:
        SANDBOXES[request.session_hash] = create_sandbox(session_tmp_dir)
    sbx = SANDBOXES[request.session_hash]
    # Ensure sandbox writes into the per-session directory (override if needed)
    try:
        sbx.files.working_dir = session_tmp_dir
        os.makedirs(sbx.files.working_dir, exist_ok=True)
    except Exception as e:
        print(f"Warning: could not set sandbox working_dir to {session_tmp_dir}: {e}")

    save_dir = os.path.join(session_tmp_dir, 'jupyter-agent.ipynb')

    with open(save_dir, 'w', encoding='utf-8') as f:
        json.dump(init_notebook.data, f, indent=2)
    yield init_notebook.render(), message_history, save_dir, ""

    # Configure LiteLLM
    litellm_config = config_manager.get_litellm_config()
    
    filenames = []
    if files is not None:
        for filepath in files:
            filpath = Path(filepath)
            with open(filepath, "rb") as file:
                print(f"uploading {filepath} to {sbx.files.working_dir}...")
                written_path = sbx.files.write(filpath.name, file)
                print(f"file written to: {written_path}")
                filenames.append(filpath.name)
        
        # Set working directory in kernel namespace so code can access files
        if filenames:
            print(f"Setting working directory in kernel to: {sbx.files.working_dir}")
            sbx.kernel.set_working_directory(sbx.files.working_dir)

    sytem_prompt = DEFAULT_SYSTEM_PROMPT
    # Initialize message_history if it doesn't exist
    if len(message_history) == 0:
        if files is None:
            sytem_prompt = sytem_prompt.format("- None")
        else:
            sytem_prompt = sytem_prompt.format("- " + "\n- ".join(filenames))

        message_history.append(
            {
                "role": "system",
                "content": sytem_prompt,
            }
        )
    message_history.append({"role": "user", "content": user_input})

    #print("history:", message_history)

    for notebook_html, notebook_data, messages in run_interactive_notebook(
        litellm_config, message_history, sbx,
    ):
        message_history = messages
        
        yield notebook_html, message_history, TMP_DIR+"jupyter-agent.ipynb", ""
    
    with open(save_dir, 'w', encoding='utf-8') as f:
        json.dump(notebook_data, f, indent=2)
    yield notebook_html, message_history, save_dir, ""

def clear(msg_state, request: gr.Request):
    if request.session_hash in SANDBOXES:
        SANDBOXES[request.session_hash].close()
        del SANDBOXES[request.session_hash]
    return [], JupyterNotebook().render(), TMP_DIR+"jupyter-agent.ipynb"


css = """
/* CSS Variables for Modern Blue Design System */
:root {
    /* Primary Blue Colors - Modern Platform Theme */
    --color-primary-50: #eff6ff;
    --color-primary-100: #dbeafe;
    --color-primary-200: #bfdbfe;
    --color-primary-300: #93c5fd;
    --color-primary-400: #60a5fa;
    --color-primary-500: #3b82f6;  /* Main brand blue */
    --color-primary-600: #2563eb;
    --color-primary-700: #1d4ed8;
    --color-primary-800: #1e40af;
    --color-primary-900: #1e3a8a;
    
    /* Secondary Colors */
    --color-secondary-500: #6366f1;  /* Indigo */
    --color-secondary-600: #4f46e5;
    
    /* Semantic Colors */
    --color-success: #10b981;
    --color-warning: #f59e0b;
    --color-error: #ef4444;
    --color-info: --color-primary-500;
    
    /* Neutral Colors - Professional */
    --color-gray-50: #f9fafb;
    --color-gray-100: #f3f4f6;
    --color-gray-200: #e5e7eb;
    --color-gray-300: #d1d5db;
    --color-gray-400: #9ca3af;
    --color-gray-500: #6b7280;
    --color-gray-600: #4b5563;
    --color-gray-700: #374151;
    --color-gray-800: #1f2937;
    --color-gray-900: #111827;
    
    /* Text Colors - High Contrast */
    --text-primary: #111827;
    --text-secondary: #374151;
    --text-muted: #6b7280;
    --text-inverse: #ffffff;
    --text-brand: var(--color-primary-600);
    
    /* Background Colors */
    --bg-primary: #ffffff;
    --bg-secondary: #f9fafb;
    --bg-muted: #f3f4f6;
    --bg-brand: var(--color-primary-500);
    --bg-brand-light: var(--color-primary-50);
    
    /* Modern Blue Gradients */
    --gradient-primary: linear-gradient(135deg, #3b82f6 0%, #1d4ed8 100%);
    --gradient-hero: linear-gradient(135deg, #1e3a8a 0%, #3b82f6 50%, #2563eb 100%);
    --gradient-subtle: linear-gradient(135deg, #eff6ff 0%, #dbeafe 100%);
    --gradient-glass: linear-gradient(145deg, rgba(255,255,255,0.1) 0%, rgba(255,255,255,0.05) 100%);
    
    /* Spacing System */
    --space-1: 0.25rem;   /* 4px */
    --space-2: 0.5rem;    /* 8px */
    --space-3: 0.75rem;   /* 12px */
    --space-4: 1rem;      /* 16px */
    --space-5: 1.25rem;   /* 20px */
    --space-6: 1.5rem;    /* 24px */
    --space-8: 2rem;      /* 32px */
    --space-10: 2.5rem;   /* 40px */
    --space-12: 3rem;     /* 48px */
    --space-16: 4rem;     /* 64px */
    --space-20: 5rem;     /* 80px */
    
    /* Border Radius */
    --radius-sm: 0.375rem;  /* 6px */
    --radius-md: 0.5rem;    /* 8px */
    --radius-lg: 0.75rem;   /* 12px */
    --radius-xl: 1rem;      /* 16px */
    --radius-2xl: 1.5rem;   /* 24px */
    --radius-full: 50%;
    
    /* Shadows - Modern */
    --shadow-sm: 0 1px 2px 0 rgba(0, 0, 0, 0.05);
    --shadow-md: 0 4px 6px -1px rgba(0, 0, 0, 0.1), 0 2px 4px -1px rgba(0, 0, 0, 0.06);
    --shadow-lg: 0 10px 15px -3px rgba(0, 0, 0, 0.1), 0 4px 6px -2px rgba(0, 0, 0, 0.05);
    --shadow-xl: 0 20px 25px -5px rgba(0, 0, 0, 0.1), 0 10px 10px -5px rgba(0, 0, 0, 0.04);
    --shadow-2xl: 0 25px 50px -12px rgba(0, 0, 0, 0.25);
    --shadow-brand: 0 10px 25px -5px rgba(59, 130, 246, 0.3);
    
    /* Transitions */
    --transition-fast: 0.15s ease;
    --transition-base: 0.2s ease;
    --transition-slow: 0.3s ease;
    
    /* Typography */
    --font-primary: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
    --font-mono: 'SF Mono', Monaco, 'Cascadia Code', 'Fira Code', monospace;
    
    /* Font Sizes - Modern Scale */
    --text-xs: 0.75rem;     /* 12px */
    --text-sm: 0.875rem;    /* 14px */
    --text-base: 1rem;      /* 16px */
    --text-lg: 1.125rem;    /* 18px */
    --text-xl: 1.25rem;     /* 20px */
    --text-2xl: 1.5rem;     /* 24px */
    --text-3xl: 1.875rem;   /* 30px */
    --text-4xl: 2.25rem;    /* 36px */
    --text-5xl: 3rem;       /* 48px */
    
    /* Font Weights */
    --weight-light: 300;
    --weight-regular: 400;
    --weight-medium: 500;
    --weight-semibold: 600;
    --weight-bold: 700;
    --weight-extrabold: 800;
}

/* Global Styles */
* {
    box-sizing: border-box;
}

body {
    font-family: var(--font-primary);
    background-color: var(--bg-secondary);
    color: var(--text-primary);
    line-height: 1.6;
}

#component-0 {
    height: 100vh;
    overflow-y: auto;
    padding: 0;
    background: var(--bg-secondary);
}

.gradio-container {
    min-height: 100vh !important;
    max-width: 100% !important;
}

.contain {
    height: 100vh !important;
    max-width: 100% !important;
    padding: 0 !important;
}

/* Login Page Styling - Modern Platform Design */
.login-container {
    min-height: 100vh;
    display: flex;
    background: var(--gradient-hero);
    position: relative;
    overflow: hidden;
}

.login-left {
    flex: 1;
    display: flex;
    flex-direction: column;
    justify-content: center;
    padding: var(--space-16) var(--space-12);
    position: relative;
    z-index: 2;
}

.login-right {
    flex: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: var(--space-8);
    background: var(--bg-primary);
    box-shadow: var(--shadow-2xl);
}

/* Animated background elements */
.login-container::before {
    content: '';
    position: absolute;
    top: -50%;
    left: -50%;
    width: 200%;
    height: 200%;
    background: repeating-linear-gradient(
        45deg,
        transparent,
        transparent 2px,
        rgba(255, 255, 255, 0.03) 2px,
        rgba(255, 255, 255, 0.03) 4px
    );
    animation: drift 20s linear infinite;
    z-index: 1;
}

@keyframes drift {
    0% { transform: translate(-50%, -50%) rotate(0deg); }
    100% { transform: translate(-50%, -50%) rotate(360deg); }
}

/* Brand section */
.brand-section {
    color: var(--text-inverse);
}

.brand-logo {
    width: 80px;
    height: 80px;
    background: rgba(255, 255, 255, 0.15);
    border-radius: var(--radius-2xl);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: var(--text-4xl);
    margin-bottom: var(--space-8);
    backdrop-filter: blur(10px);
    border: 1px solid rgba(255, 255, 255, 0.1);
}

.brand-title {
    font-size: var(--text-5xl);
    font-weight: var(--weight-bold);
    margin-bottom: var(--space-4);
    line-height: 1.1;
}

.brand-subtitle {
    font-size: var(--text-xl);
    font-weight: var(--weight-medium);
    margin-bottom: var(--space-6);
    opacity: 0.9;
    line-height: 1.4;
}

.brand-description {
    font-size: var(--text-lg);
    opacity: 0.8;
    line-height: 1.6;
    max-width: 500px;
}

/* Form section */
.form-section {
    width: 100%;
    max-width: 400px;
    padding: var(--space-8);
    background: var(--bg-primary) !important;
}

/* Fix Gradio container backgrounds - Remove ALL grey backgrounds */
.gradio-container, .gradio-container > div {
    background: transparent !important;
}

/* Ensure tab containers have clean backgrounds */
.tab-nav, .tabitem {
    background: var(--bg-primary) !important;
}

/* Remove any unwanted grey backgrounds from ALL Gradio components */
.gr-box, .gr-form, .gr-panel, .gr-block, .gr-group {
    background: var(--bg-primary) !important;
    border: none !important;
}

/* Target specific Gradio containers that may have grey backgrounds */
[class*="gradio"], [class*="gr-"] {
    background-color: var(--bg-primary) !important;
}

/* Force clean white background on all form containers */
.tab-nav, .tab-content, .tabitem, [role="tabpanel"] {
    background: var(--bg-primary) !important;
    background-color: var(--bg-primary) !important;
}

/* Override any inherited backgrounds from Gradio */
.login-right * {
    background-color: transparent !important;
}

.form-section * {
    background-color: transparent !important;
}

/* Specifically target the Tab content areas */
.gr-tabs .gr-tab-content {
    background: var(--bg-primary) !important;
}

.form-header {
    text-align: center;
    margin-bottom: var(--space-8);
    background: transparent !important;
}

.form-title {
    font-size: var(--text-3xl);
    font-weight: var(--weight-bold);
    color: var(--text-primary);
    margin-bottom: var(--space-2);
}

.form-subtitle {
    font-size: var(--text-base);
    color: var(--text-muted);
    margin-bottom: var(--space-8);
}

/* Language selector */
.language-selector {
    position: fixed !important;
    top: var(--space-6) !important;
    right: var(--space-6) !important;
    z-index: 1000 !important;
    pointer-events: auto !important;
}

.language-globe-btn {
    background: rgba(255, 255, 255, 0.15) !important;
    border: 1px solid rgba(255, 255, 255, 0.3) !important;
    color: white !important;
    padding: var(--space-3) !important;
    border-radius: var(--radius-full) !important;
    font-size: var(--text-lg) !important;
    cursor: pointer !important;
    transition: all var(--transition-base) !important;
    backdrop-filter: blur(10px) !important;
    width: 44px !important;
    height: 44px !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    min-height: unset !important;
    min-width: unset !important;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1) !important;
    pointer-events: auto !important;
}

.language-globe-btn svg {
    color: white !important;
    stroke: white !important;
    fill: none !important;
    width: 20px !important;
    height: 20px !important;
    display: block !important;
    pointer-events: none !important;
}

.language-globe-btn:hover {
    background: rgba(255, 255, 255, 0.25) !important;
    border-color: rgba(255, 255, 255, 0.5) !important;
    transform: scale(1.08) !important;
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15) !important;
}

.language-globe-btn:active {
    transform: scale(0.95) !important;
}

.language-globe-btn:focus {
    outline: 2px solid rgba(255, 255, 255, 0.6) !important;
    outline-offset: 2px !important;
}

/* Hide the old language button styles */
.language-btn {
    display: none;
}

/* Modern Form Inputs */
.modern-input {
    background: var(--bg-primary) !important;
    border: 1px solid var(--color-gray-300) !important;
    border-radius: var(--radius-lg) !important;
    padding: var(--space-4) !important;
    font-size: var(--text-base) !important;
    transition: all var(--transition-base) !important;
    margin-bottom: var(--space-4) !important;
}

.modern-input:focus {
    border-color: var(--color-primary-500) !important;
    box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.1) !important;
    outline: none !important;
}

/* Button Styles */
.btn {
    padding: var(--space-4) var(--space-6);
    border-radius: var(--radius-lg);
    font-weight: var(--weight-medium);
    font-size: var(--text-base);
    transition: all var(--transition-base);
    cursor: pointer;
    border: none;
    min-height: 48px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: var(--space-2);
    font-family: var(--font-primary);
}

.btn-primary {
    background: var(--gradient-primary);
    color: var(--text-inverse);
    box-shadow: var(--shadow-brand);
}

.btn-primary:hover {
    transform: translateY(-2px);
    box-shadow: 0 15px 30px -5px rgba(59, 130, 246, 0.4);
}

.btn-secondary {
    background: var(--bg-primary);
    color: var(--text-primary);
    border: 1px solid var(--color-gray-300);
}

.btn-secondary:hover {
    background: var(--bg-muted);
    border-color: var(--color-gray-400);
    transform: translateY(-1px);
}

.btn-full {
    width: 100%;
}

.btn-google {
    background: var(--bg-primary) !important;
    border: 1px solid var(--color-gray-300) !important;
    color: var(--text-primary) !important;
}

.btn-google:hover {
    background: var(--bg-muted) !important;
    border-color: var(--color-primary-300) !important;
}

/* Text Links */
.text-link {
    color: var(--color-primary-600);
    text-decoration: none;
    font-weight: var(--weight-medium);
    transition: color var(--transition-base);
}

.text-link:hover {
    color: var(--color-primary-700);
    text-decoration: underline;
}

/* Terms text */
.terms-text {
    font-size: var(--text-sm);
    color: var(--text-muted);
    text-align: center;
    margin-top: var(--space-6);
    line-height: 1.5;
}

/* Message styling */
.message {
    margin-top: var(--space-4);
    padding: var(--space-3);
    border-radius: var(--radius-md);
    font-size: var(--text-sm);
}

/* Tab styling */
.tab-nav {
    border-bottom: 1px solid var(--color-gray-200) !important;
}

.tab-nav button {
    color: var(--text-muted) !important;
    border-bottom: 2px solid transparent !important;
    font-weight: var(--weight-medium) !important;
}

.tab-nav button[aria-selected="true"] {
    color: var(--color-primary-600) !important;
    border-bottom-color: var(--color-primary-600) !important;
}

/* Responsive Design */
@media (max-width: 1024px) {
    .login-container {
        flex-direction: column;
    }
    
    .login-left {
        padding: var(--space-8);
        text-align: center;
    }
    
    .login-right {
        padding: var(--space-6);
    }
    
    .brand-title {
        font-size: var(--text-4xl);
    }
    
    .brand-subtitle {
        font-size: var(--text-lg);
    }
}

@media (max-width: 768px) {
    .login-left {
        padding: var(--space-6);
    }
    
    .brand-title {
        font-size: var(--text-3xl);
    }
    
    .brand-subtitle {
        font-size: var(--text-base);
    }
    
    .form-section {
        padding: var(--space-6);
    }
}

/* Language Modal Styling */
.language-modal {
    position: fixed !important;
    top: 0 !important;
    left: 0 !important;
    width: 100% !important;
    height: 100% !important;
    background: rgba(0, 0, 0, 0.5) !important;
    display: none !important;
    align-items: center !important;
    justify-content: center !important;
    z-index: 9999 !important;
    backdrop-filter: blur(4px);
}

.language-modal.active {
    display: flex !important;
}

.language-modal-content {
    background: var(--bg-primary) !important;
    border-radius: var(--radius-xl) !important;
    padding: var(--space-6) !important;
    min-width: 280px !important;
    box-shadow: var(--shadow-2xl) !important;
    animation: modalSlideIn 0.3s ease-out;
}

.language-modal-title {
    text-align: center;
    margin-bottom: var(--space-4);
    font-size: var(--text-lg);
    font-weight: var(--weight-semibold);
    color: var(--text-primary);
}

.language-options {
    display: flex;
    flex-direction: column;
    gap: var(--space-2);
}

.language-option-btn {
    background: transparent !important;
    border: 1px solid var(--color-gray-200) !important;
    color: var(--text-primary) !important;
    padding: var(--space-3) var(--space-4) !important;
    border-radius: var(--radius-lg) !important;
    font-size: var(--text-base) !important;
    cursor: pointer !important;
    transition: all var(--transition-base) !important;
    text-align: left !important;
    width: 100% !important;
    justify-content: flex-start !important;
}

.language-option-btn:hover {
    background: var(--bg-brand-light) !important;
    border-color: var(--color-primary-300) !important;
    color: var(--color-primary-700) !important;
}

/* Focus Management for Accessibility */
*:focus {
    outline: 2px solid var(--color-primary-500);
    outline-offset: 2px;
}

/* Button Reset */
button {
    outline: none;
}

button:focus {
    outline: 2px solid var(--color-primary-500);
    outline-offset: 2px;
}

/* Workspace Cards Styling - Modern Clean Design */
.workspace-card {
    background: var(--bg-primary);
    border: 1px solid var(--color-gray-200);
    border-radius: var(--radius-xl);
    padding: var(--space-6);
    color: var(--text-primary);
    cursor: pointer;
    transition: all var(--transition-base);
    position: relative;
    overflow: hidden;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.04);
}

.workspace-card:hover {
    border-color: var(--color-primary-300);
    box-shadow: 0 8px 25px rgba(59, 130, 246, 0.15);
    transform: translateY(-2px);
}

.workspace-card:hover .workspace-edit-btn {
    opacity: 1;
    visibility: visible;
}

.workspace-card:focus {
    outline: 2px solid var(--color-primary-500);
    outline-offset: 2px;
}

/* Color Edit Button */
.workspace-edit-btn {
    position: absolute;
    top: var(--space-3);
    right: var(--space-3);
    background: rgba(255, 255, 255, 0.9);
    border: 1px solid var(--color-gray-300);
    border-radius: var(--radius-full);
    width: 32px;
    height: 32px;
    display: flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
    opacity: 0;
    visibility: hidden;
    transition: all var(--transition-base);
    z-index: 10;
    font-size: 14px;
    color: var(--text-secondary);
}

.workspace-edit-btn:hover {
    background: var(--bg-primary);
    border-color: var(--color-primary-400);
    color: var(--color-primary-600);
    transform: scale(1.1);
}

/* Color Picker Modal */
#color_picker_modal_container,
.color-picker-modal-overlay {
    position: fixed !important;
    top: 0 !important;
    left: 0 !important;
    width: 100vw !important;
    height: 100vh !important;
    background: rgba(0, 0, 0, 0.5) !important;
    display: none !important; /* Hidden by default */
    align-items: center !important;
    justify-content: center !important;
    z-index: 1000 !important;
    backdrop-filter: blur(4px);
}

#color_picker_modal_container.show,
.color-picker-modal-overlay.show {
    display: flex !important; /* Show when needed */
}

.color-picker-content {
    background: var(--bg-primary) !important;
    border-radius: var(--radius-xl) !important;
    padding: var(--space-6) !important;
    min-width: 320px !important;
    box-shadow: var(--shadow-2xl) !important;
    animation: modalSlideIn 0.3s ease-out;
}

.color-picker-title {
    text-align: center;
    margin-bottom: var(--space-4);
    font-size: var(--text-lg);
    font-weight: var(--weight-semibold);
    color: var(--text-primary);
}

.color-options {
    display: grid;
    grid-template-columns: repeat(5, 1fr);
    gap: var(--space-3);
    margin-bottom: var(--space-4);
}

.color-option {
    width: 48px;
    height: 48px;
    border-radius: var(--radius-lg);
    cursor: pointer;
    border: 2px solid transparent;
    transition: all var(--transition-base);
    position: relative;
}

.color-option:hover {
    transform: scale(1.1);
    border-color: var(--color-gray-400);
}

.color-option.selected {
    border-color: var(--text-primary);
    transform: scale(1.1);
}

.color-option.selected::after {
    content: '✓';
    position: absolute;
    top: 50%;
    left: 50%;
    transform: translate(-50%, -50%);
    color: white;
    font-weight: bold;
    text-shadow: 0 1px 2px rgba(0, 0, 0, 0.5);
}

/* Predefined workspace colors */
.workspace-card.color-blue {
    border-left: 4px solid #3b82f6;
}

.workspace-card.color-green {
    border-left: 4px solid #10b981;
}

.workspace-card.color-purple {
    border-left: 4px solid #8b5cf6;
}

.workspace-card.color-orange {
    border-left: 4px solid #f59e0b;
}

.workspace-card.color-red {
    border-left: 4px solid #ef4444;
}

.workspace-card.color-pink {
    border-left: 4px solid #ec4899;
}

.workspace-card.color-indigo {
    border-left: 4px solid #6366f1;
}

.workspace-card.color-teal {
    border-left: 4px solid #14b8a6;
}

.workspace-card.color-yellow {
    border-left: 4px solid #eab308;
}

.workspace-card.color-gray {
    border-left: 4px solid #6b7280;
}

/* Workspace category styling with left border accent */
.workspace-card.analytics {
    border-left: 4px solid #10b981;
}

.workspace-card.marketing {
    border-left: 4px solid #f59e0b;
}

.workspace-card.sales {
    border-left: 4px solid #8b5cf6;
}

.workspace-card.default {
    border-left: 4px solid var(--color-primary-500);
}
    transition: all var(--transition-slow);
    cursor: pointer;
    position: relative;
    overflow: hidden;
    min-height: 200px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
}

.workspace-card:hover {
    transform: translateY(-2px);
    box-shadow: 0 8px 24px rgba(102, 126, 234, 0.2);
}

.workspace-card:focus {
    outline: 3px solid var(--color-primary-100);
    outline-offset: 2px;
}

.workspace-card.analytics {
    background: var(--gradient-analytics);
}

.workspace-card.marketing {
    background: var(--gradient-marketing);
}

.workspace-card.sales {
    background: var(--gradient-sales);
}

.workspace-card.default {
    background: var(--gradient-primary);
}

.workspace-card-icon {
    width: 60px;
    height: 60px;
    background: rgba(255, 255, 255, 0.2);
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 24px;
    margin-bottom: 16px;
}

.workspace-card-title {
    font-size: 18px;
    font-weight: 600;
    margin-bottom: 8px;
    line-height: 1.2;
}

.workspace-card-description {
    font-size: 14px;
    opacity: 0.9;
    margin-bottom: 16px;
    line-height: 1.4;
}

.workspace-card-stats {
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 12px;
    opacity: 0.8;
}

.workspace-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
    gap: var(--space-5);
    padding: var(--space-5) 0;
}

@media (max-width: 640px) {
    .workspace-grid {
        grid-template-columns: 1fr;
        gap: var(--space-4);
    }
}

.create-workspace-card {
    background: var(--bg-primary);
    border: 2px dashed var(--color-gray-300);
    color: var(--text-primary);
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    min-height: 200px;
    text-align: center;
    transition: all var(--transition-base);
}

.create-workspace-card:hover {
    border-color: var(--color-primary-400);
    color: var(--color-primary-600);
    transform: translateY(-2px);
    box-shadow: 0 8px 25px rgba(59, 130, 246, 0.1);
}

.create-workspace-card:focus {
    outline: 3px solid var(--color-primary-100);
    outline-offset: 2px;
}

.workspace-header {
    background: var(--gradient-primary);
    color: var(--text-inverse);
    padding: var(--space-6);
    border-radius: var(--radius-xl);
    margin-bottom: var(--space-6);
    text-align: center;
}

.workspace-header h2 {
    margin: 0;
    font-size: var(--text-2xl);
    font-weight: var(--weight-semibold);
}

.workspace-header p {
    margin: var(--space-2) 0 0 0;
    opacity: 0.9;
    font-size: var(--text-base);
    max-width: 600px;
    margin-left: auto;
    margin-right: auto;
}

/* Notebook Grid Layout - Similar to Workspace Cards */
.notebook-list {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
    gap: var(--space-5);
    padding: var(--space-5) 0;
}

@media (max-width: 640px) {
    .notebook-list {
        grid-template-columns: 1fr;
        gap: var(--space-4);
    }
}

/* Notebook Card Styling - Similar to Workspace Card */
.notebook-card {
    background: var(--bg-primary);
    border: 1px solid var(--color-gray-200);
    border-radius: var(--radius-xl);
    padding: var(--space-6);
    color: var(--text-primary);
    cursor: pointer;
    transition: all var(--transition-base);
    position: relative;
    overflow: hidden;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.04);
    min-height: 200px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
}

.notebook-card:hover {
    border-color: var(--color-primary-300);
    box-shadow: 0 8px 25px rgba(59, 130, 246, 0.15);
    transform: translateY(-2px);
}

.notebook-card:focus {
    outline: 2px solid var(--color-primary-500);
    outline-offset: 2px;
}

/* Notebook card color variations */
.notebook-card.color-blue {
    border-left: 4px solid #3b82f6;
}

.notebook-card.color-green {
    border-left: 4px solid #10b981;
}

.notebook-card.color-purple {
    border-left: 4px solid #8b5cf6;
}

.notebook-card.color-orange {
    border-left: 4px solid #f59e0b;
}

.notebook-card.color-red {
    border-left: 4px solid #ef4444;
}

.notebook-card.color-pink {
    border-left: 4px solid #ec4899;
}

.notebook-card.color-indigo {
    border-left: 4px solid #6366f1;
}

.notebook-card.color-teal {
    border-left: 4px solid #14b8a6;
}

.notebook-card.color-yellow {
    border-left: 4px solid #eab308;
}

.notebook-card.color-gray {
    border-left: 4px solid #6b7280;
}

.notebook-card.default {
    border-left: 4px solid var(--color-primary-500);
}

.notebook-card-icon {
    width: 60px;
    height: 60px;
    background: var(--color-gray-100);
    border-radius: var(--radius-full);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 28px;
    margin-bottom: var(--space-4);
    color: var(--text-secondary);
}

.notebook-card-title {
    font-size: var(--text-lg);
    font-weight: var(--weight-semibold);
    margin-bottom: var(--space-2);
    line-height: 1.2;
    color: var(--text-primary);
}

.notebook-card-stats {
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: var(--text-xs);
    color: var(--text-muted);
    margin-top: auto;
    padding-top: var(--space-4);
}

.notebook-actions {
    display: flex;
    gap: var(--space-2);
    margin-top: var(--space-4);
}

.notebook-actions .btn {
    min-width: 44px;
    flex: 1;
}

/* Create Notebook Card */
.create-notebook-card {
    background: var(--bg-primary);
    border: 2px dashed var(--color-gray-300);
    color: var(--text-primary);
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    min-height: 200px;
    text-align: center;
    transition: all var(--transition-base);
    cursor: pointer;
}

.create-notebook-card:hover {
    border-color: var(--color-primary-400);
    color: var(--color-primary-600);
    transform: translateY(-2px);
    box-shadow: 0 8px 25px rgba(59, 130, 246, 0.1);
}

.create-notebook-card:focus {
    outline: 3px solid var(--color-primary-100);
    outline-offset: 2px;
}

.empty-state {
    text-align: center;
    padding: var(--space-8);
    color: var(--text-muted);
    display: flex;
    flex-direction: column;
    gap: var(--space-3);
    align-items: center;
    justify-content: center;
    border: 1px dashed var(--color-gray-300);
    border-radius: var(--radius-xl);
    background: var(--bg-primary);
}

.empty-state__icon {
    font-size: var(--text-4xl);
    line-height: 1;
}

.empty-state__title {
    margin: 0;
    font-size: var(--text-xl);
    font-weight: var(--weight-semibold);
    color: var(--text-primary);
}

.empty-state__description {
    margin: 0;
    font-size: var(--text-sm);
}

/* Button System */
.btn {
    padding: var(--space-3) var(--space-6);
    border-radius: var(--radius-md);
    font-weight: var(--weight-medium);
    font-size: var(--text-sm);
    transition: all var(--transition-base);
    cursor: pointer;
    border: none;
    min-height: 44px;
    min-width: 44px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: var(--space-2);
}

.btn-primary {
    background: var(--gradient-primary);
    color: var(--text-inverse);
}

.btn-primary:hover {
    transform: translateY(-1px);
    box-shadow: 0 4px 12px rgba(102, 126, 234, 0.3);
}

.btn-secondary {
    background: var(--color-gray-100);
    color: var(--color-gray-700);
}

.btn-secondary:hover {
    background: var(--color-gray-200);
    transform: translateY(-1px);
}

.btn-sm {
    padding: var(--space-2) var(--space-4);
    font-size: var(--text-xs);
    min-height: 36px;
}

.btn-lg {
    padding: var(--space-4) var(--space-8);
    font-size: var(--text-base);
    min-height: 48px;
}

.back-button {
    background: var(--gradient-primary);
    color: var(--text-inverse);
    border: none;
    padding: var(--space-3) var(--space-6);
    border-radius: var(--radius-md);
    font-weight: var(--weight-medium);
    cursor: pointer;
    transition: all var(--transition-base);
    min-height: 44px;
    display: inline-flex;
    align-items: center;
    gap: var(--space-2);
}

.back-button:hover {
    transform: translateY(-1px);
    box-shadow: 0 4px 12px rgba(102, 126, 234, 0.3);
}

/* Notebook Context Display */
#current_notebook_display {
    margin-bottom: var(--space-4);
    max-width: 100%;
}

.notebook-context-card {
    background: var(--gradient-primary);
    color: var(--text-inverse);
    padding: var(--space-4);
    border-radius: var(--radius-lg);
    margin-bottom: var(--space-4);
    box-shadow: 0 4px 12px rgba(102, 126, 234, 0.15);
    max-width: 800px;
    word-wrap: break-word;
}

.notebook-context-header {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    margin-bottom: var(--space-2);
}

.notebook-context-icon {
    font-size: var(--text-xl);
}

.notebook-context-title {
    margin: 0;
    font-size: var(--text-lg);
    font-weight: var(--weight-semibold);
}

.notebook-context-meta {
    font-size: var(--text-xs);
    opacity: 0.9;
    color: var(--text-secondary);
}

.notebook-context-description {
    font-size: var(--text-sm);
    opacity: 0.8;
    margin-top: var(--space-2);
    line-height: 1.5;
}

/* Modal Styling with Better UX */
#credentials_modal_container {
    position: fixed !important;
    top: 0 !important;
    left: 0 !important;
    width: 100vw !important;
    height: 100vh !important;
    background: rgba(0, 0, 0, 0.7) !important;
    display: flex !important;
    justify-content: center !important;
    align-items: center !important;
    z-index: 9999 !important;
    backdrop-filter: blur(4px);
    padding: var(--space-4);
}

#credentials_modal_content {
    background: white !important;
    border-radius: var(--radius-xl) !important;
    max-width: 600px !important;
    width: 90vw !important;
    max-height: 80vh !important;
    overflow-y: auto !important;
    padding: var(--space-8) !important;
    box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3) !important;
    position: relative !important;
    animation: modalSlideIn 0.3s ease-out;
}

@keyframes modalSlideIn {
    from {
        opacity: 0;
        transform: scale(0.9) translateY(-20px);
    }
    to {
        opacity: 1;
        transform: scale(1) translateY(0);
    }
}

#modal_close_btn {
    position: absolute !important;
    top: var(--space-4) !important;
    right: var(--space-4) !important;
    background: var(--color-error) !important;
    color: var(--text-inverse) !important;
    border: none !important;
    border-radius: var(--radius-full) !important;
    width: 44px !important;
    height: 44px !important;
    font-size: var(--text-base) !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    cursor: pointer !important;
    z-index: 10000 !important;
    transition: all var(--transition-base) !important;
}

#modal_close_btn:hover {
    background: #c82333 !important;
    transform: scale(1.05) !important;
}

#modal_close_btn:focus {
    outline: 2px solid var(--color-primary-500) !important;
    outline-offset: 2px !important;
}

/* Responsive Modal */
@media (max-width: 768px) {
    #credentials_modal_content {
        width: 95vw !important;
        padding: var(--space-4) !important;
        max-height: 90vh !important;
        margin: var(--space-4);
    }
    
    #modal_close_btn {
        top: var(--space-2) !important;
        right: var(--space-2) !important;
        width: 40px !important;
        height: 40px !important;
    }
}

@media (max-width: 480px) {
    #credentials_modal_content {
        width: 100vw !important;
        height: 100vh !important;
        max-height: 100vh !important;
        border-radius: 0 !important;
        margin: 0;
    }
}

/* Additional Hover Effects and Interactive States */
.notebook-btn:hover {
    transform: translateY(-1px) !important;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.15) !important;
}

.workspace-card:active {
    transform: translateY(0) !important;
}

/* Status Indicator Improvements */
.status-indicator {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    padding: var(--space-2) var(--space-3);
    border-radius: var(--radius-md);
    font-size: var(--text-xs);
    font-weight: var(--weight-medium);
    margin: var(--space-2) 0;
}

/* Better Input Focus States */
input:focus, textarea:focus, select:focus {
    outline: 2px solid var(--color-primary-500) !important;
    outline-offset: 2px !important;
    border-color: var(--color-primary-500) !important;
}

/* Card Grid Improvements */
.workspace-card-icon {
    width: 60px;
    height: 60px;
    background: var(--color-gray-100);
    border-radius: var(--radius-full);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: var(--text-xl);
    margin-bottom: var(--space-4);
    color: var(--text-secondary);
}

.workspace-card-title {
    font-size: var(--text-lg);
    font-weight: var(--weight-semibold);
    margin-bottom: var(--space-2);
    line-height: 1.2;
}

.workspace-card-description {
    font-size: var(--text-sm);
    opacity: 0.9;
    margin-bottom: var(--space-4);
    line-height: 1.4;
    flex-grow: 1;
}

.workspace-card-stats {
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: var(--text-xs);
    opacity: 0.8;
}

/* Loading States */
.loading {
    opacity: 0.6;
    pointer-events: none;
    transition: opacity var(--transition-base);
}

/* Error States */
.error {
    border-color: var(--color-error) !important;
    background-color: #fff5f5 !important;
}

/* Hidden elements for API calls */
#enter_workspace_btn,
#selected_workspace_id,
#open_notebook_btn,
#delete_notebook_btn,
#selected_notebook_id,
#apply_workspace_color_btn,
#color_workspace_id_input,
#color_value_input,
#selected_workspace_for_color,
#selected_color {
    display: none !important;
}

/* Success States */
.success {
    border-color: var(--color-success) !important;
    background-color: #f0fff4 !important;
}
"""


# Create the interface with authentication
with gr.Blocks(css=css, theme=gr.themes.Soft()) as demo:
    # Session state variables
    session_token = gr.State("")
    username = gr.State("")
    is_logged_in = gr.State(False)
    current_workspace_id = gr.State("")
    current_workspace_name = gr.State("")
    current_notebook_id = gr.State("")
    current_notebook_name = gr.State("")
    
# Create the interface with authentication and modern design
with gr.Blocks(css=css, theme=gr.themes.Soft(), title="DataLab - AI-Powered Data Analysis Platform") as demo:
    # Session state variables
    session_token = gr.State("")
    username = gr.State("")
    is_logged_in = gr.State(False)
    current_workspace_id = gr.State("")
    current_workspace_name = gr.State("")
    current_notebook_id = gr.State("")
    current_notebook_name = gr.State("")
    current_language = gr.State("en")
    
    with gr.Column(visible=True, elem_classes=["login-container"]) as login_page:
        # Language selector button - fixed position in top-right
        gr.HTML('''
        <div class="language-selector">
            <button class="language-globe-btn" id="language_toggle" title="Change Language" onclick="console.log('Globe clicked!')">
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="display: block;">
                    <circle cx="12" cy="12" r="10"></circle>
                    <line x1="2" y1="12" x2="22" y2="12"></line>
                    <path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"></path>
                </svg>
            </button>
        </div>
        ''')
        
        with gr.Row():
            # Left side - Brand section
            with gr.Column(scale=1, elem_classes=["login-left"]):
                with gr.Column(elem_classes=["brand-section"]):
                    # Brand logo
                    gr.HTML('''
                    <div class="brand-logo">
                        <svg width="40" height="40" viewBox="0 0 24 24" fill="currentColor">
                            <path d="M12 2L2 7v10c0 5.55 3.84 9.95 9 11 5.16-1.05 9-5.45 9-11V7l-10-5z"/>
                            <path d="m9 12 2 2 4-4" stroke="white" stroke-width="2" fill="none"/>
                        </svg>
                    </div>
                    ''')
                    
                    # Dynamic brand content using i18n
                    brand_title = gr.HTML(f'<h1 class="brand-title">{t("app.title")}</h1>')
                    brand_subtitle = gr.HTML(f'<p class="brand-subtitle">{t("app.subtitle")}</p>')
                    brand_description = gr.HTML(f'<p class="brand-description">{t("app.description")}</p>')
            
            # Right side - Form section
            with gr.Column(scale=1, elem_classes=["login-right"]):
                with gr.Column(elem_classes=["form-section"]):
                    with gr.Tabs() as auth_tabs:
                        with gr.Tab(t("auth.login.title"), id="login_tab"):
                            with gr.Column(elem_classes=["form-header"]):
                                login_title = gr.HTML(f'<h2 class="form-title">{t("auth.login.title")}</h2>')
                                login_subtitle = gr.HTML(f'<p class="form-subtitle">{t("auth.login.subtitle")}</p>')
                            
                            login_username = gr.Textbox(
                                label=t("auth.login.email_label"),
                                placeholder=t("auth.login.email_placeholder"),
                                elem_classes=["modern-input"]
                            )
                            login_password = gr.Textbox(
                                label=t("auth.login.password_label"),
                                type="password",
                                placeholder=t("auth.login.password_placeholder"),
                                elem_classes=["modern-input"]
                            )
                            login_btn = gr.Button(
                                t("auth.login.submit_button"),
                                variant="primary",
                                size="lg",
                                elem_classes=["btn", "btn-primary", "btn-full"]
                            )
                            
                            # Social login placeholder
                            gr.HTML('''
                            <div style="margin: 24px 0; text-align: center; position: relative;">
                                <div style="border-top: 1px solid #e5e7eb; position: relative;">
                                    <span style="background: white; padding: 0 16px; color: #6b7280; position: absolute; top: -10px; left: 50%; transform: translateX(-50%); font-size: 14px;">or</span>
                                </div>
                            </div>
                            ''')
                            
                            google_login_btn = gr.Button(
                                "🔍 " + t("auth.login.google_login"),
                                variant="secondary",
                                size="lg",
                                elem_classes=["btn", "btn-secondary", "btn-full", "btn-google"]
                            )
                            
                            with gr.Row():
                                forgot_password_link = gr.HTML(f'<a href="#" class="text-link">{t("auth.login.forgot_password")}</a>')
                            
                            login_message = gr.Markdown("", elem_classes=["message"])
                        
                        with gr.Tab(t("auth.register.title"), id="register_tab"):
                            with gr.Column(elem_classes=["form-header"]):
                                register_title = gr.HTML(f'<h2 class="form-title">{t("auth.register.title")}</h2>')
                                register_subtitle = gr.HTML(f'<p class="form-subtitle">{t("auth.register.subtitle")}</p>')
                            
                            reg_username = gr.Textbox(
                                label=t("auth.register.username_label"),
                                placeholder=t("auth.register.username_placeholder"),
                                elem_classes=["modern-input"]
                            )
                            reg_password = gr.Textbox(
                                label=t("auth.register.password_label"),
                                type="password",
                                placeholder=t("auth.register.password_placeholder"),
                                elem_classes=["modern-input"]
                            )
                            reg_confirm_password = gr.Textbox(
                                label=t("auth.register.confirm_password_label"),
                                type="password",
                                placeholder=t("auth.register.confirm_password_placeholder"),
                                elem_classes=["modern-input"]
                            )
                            register_btn = gr.Button(
                                t("auth.register.submit_button"),
                                variant="primary",
                                size="lg",
                                elem_classes=["btn", "btn-primary", "btn-full"]
                            )
                            
                            # Terms and privacy
                            gr.HTML(f'''
                            <p class="terms-text">
                                {t("auth.register.terms_text")} 
                                <a href="#" class="text-link">{t("auth.register.terms_link")}</a> 
                                and 
                                <a href="#" class="text-link">{t("auth.register.privacy_link")}</a>
                            </p>
                            ''')
                            
                            register_message = gr.Markdown("", elem_classes=["message"])
        
        # Language selection modal
        with gr.Column(visible=True, elem_classes=["language-modal"]) as language_modal:
            with gr.Column(elem_classes=["language-modal-content"]):
                gr.HTML('<h3 class="language-modal-title">Select Language</h3>')
                with gr.Column(elem_classes=["language-options"]):
                    for lang_code in get_available_languages():
                        lang_name = i18n.get_language_name(lang_code)
                        flag_emoji = {"en": "🇺🇸", "es": "🇪🇸", "pt": "🇧🇷"}.get(lang_code, "🌐")
                        gr.Button(
                            f"{flag_emoji} {lang_name}",
                            elem_classes=["language-option-btn"],
                            elem_id=f"lang_{lang_code}"
                        )
        
        # Hidden dropdown for language selection trigger
        with gr.Row(visible=False):
            language_dropdown = gr.Dropdown(
                choices=[(i18n.get_language_name(lang), lang) for lang in get_available_languages()],
                value="en",
                label="",
                show_label=False,
                container=False,
                visible=True,
                elem_id="language_dropdown_hidden"
            )
    
    with gr.Column(visible=False) as main_app:
        # Header with user info and logout
        with gr.Row():
            with gr.Column(scale=3):
                title_markdown = gr.Markdown(f"# 🚀 {t('app.title')} - {t('dashboard.title')}")
            with gr.Column(scale=1):
                with gr.Row():
                    user_display = gr.Markdown("Welcome!")
                    logout_btn = gr.Button("Logout", size="sm", variant="secondary", elem_classes=["btn", "btn-secondary"])
        
        # Single Content Container - No tabs!
        with gr.Column() as content_container:
            # Page state to track current view
            page_state = gr.State("dashboard")
            
            # Dashboard View
        with gr.Column(visible=True) as workspace_dashboard:
            # Remove the "Good morning" header section
            
            workspaces_title = gr.Markdown(f"### 📁 {t('dashboard.workspaces')}")
            
            # Workspace Cards Container
            workspace_cards = gr.HTML("")
            
            with gr.Row():
                with gr.Column(scale=2):
                    workspace_message = gr.Markdown("")
                with gr.Column(scale=1):
                    with gr.Row():
                        refresh_workspaces_btn = gr.Button(f"🔄 {t('dashboard.refresh')}", size="sm", elem_classes=["btn", "btn-secondary"])
                        create_new_workspace_btn = gr.Button(f"➕ {t('dashboard.new_workspace')}", variant="primary", size="sm", elem_classes=["btn", "btn-primary"])
        
        # Workspace Detail View
        with gr.Column(visible=False) as workspace_detail:
            with gr.Row():
                back_to_dashboard_btn = gr.Button("← Back to Dashboard", size="sm", elem_classes=["btn", "btn-secondary"])
                workspace_detail_title = gr.Markdown("## Workspace Details")
            
            # Notebooks Section
            gr.Markdown("### 📓 Notebooks")
            
            # Notebooks Grid (similar to workspace cards)
            notebooks_list = gr.HTML("")
            
            with gr.Row():
                with gr.Column(scale=2):
                    notebook_message = gr.Markdown("")
                with gr.Column(scale=1):
                    with gr.Row():
                        refresh_notebooks_btn = gr.Button("🔄 Refresh", size="sm", elem_classes=["btn", "btn-secondary"])
                        create_new_notebook_btn = gr.Button("➕ Create Notebook", variant="primary", size="sm", elem_classes=["btn", "btn-primary"])
                
                
        # AI Agent Page (peer level with workspace_detail)
        with gr.Column(visible=False) as ai_agent_page:
            with gr.Row():
                back_to_notebooks_btn = gr.Button("← Back to Notebooks", size="sm", elem_classes=["btn", "btn-secondary"])
                gr.Markdown("## 🤖 AI-Powered Jupyter Notebook")
            
            current_notebook_display = gr.HTML("")
            
            with gr.Group():
                gr.Markdown("#### AI Provider Configuration")
                with gr.Row():
                    provider_dropdown = gr.Dropdown(
                        choices=[provider.value for provider in AIProvider],
                        value=AIProvider.OPENAI.value,
                        label="AI Provider"
                    )
                    # Pre-populate models based on provider configuration
                    _initial_models = config_manager.get_all_models_for_provider(AIProvider.OPENAI)
                    _initial_model_value = _initial_models[0] if _initial_models else None
                    model_dropdown = gr.Dropdown(
                        choices=_initial_models,
                        value=_initial_model_value,
                        label="Model",
                        interactive=True
                    )
                
                with gr.Row():
                    credential_select = gr.Dropdown(
                        choices=[],
                        label="Select Credential",
                        value=None,
                        interactive=True,
                        info="Choose which credential to use for this provider"
                    )
                
                with gr.Row():
                    manage_credentials_btn = gr.Button("⚙️ Manage Credentials", variant="secondary", size="sm", elem_classes=["btn", "btn-secondary"])
                
            
            with gr.Group():
                gr.Markdown("#### Chat Interface")
                user_input = gr.Textbox(
                    value="Solve the Lotka-Volterra equation and plot the results.",
                    label="Agent task",
                    lines=3
                )
                files = gr.File(label="Upload files", file_count="multiple")
                
                with gr.Row():
                    generate_btn = gr.Button("🚀 Generate", variant="primary", elem_classes=["btn", "btn-primary"])
                    clear_btn = gr.Button("🗑️ Clear", elem_classes=["btn", "btn-secondary"])
            
            with gr.Group():
                gr.Markdown("#### Results")
                html_output = gr.HTML()
                error_display = gr.Markdown("")
                file = gr.File(label="Download Notebook")
            
            msg_state = gr.State([])
        
        # Credentials Management Modal (proper modal implementation)
        with gr.Column(visible=False, elem_id="credentials_modal_container") as credentials_modal:
            with gr.Column(elem_id="credentials_modal_content"):
                with gr.Row():
                    gr.Markdown("## ⚙️ Manage API Credentials")
                    close_credentials_btn = gr.Button("✖️", size="sm", elem_id="modal_close_btn")
                
                with gr.Tab("My Credentials"):
                    gr.Markdown("### Your saved credentials")
                    credentials_list = gr.HTML("")
                
                with gr.Tab("Add Credential"):
                    gr.Markdown("### Add new API credentials")
                    
                    cred_name = gr.Textbox(
                        label="Credential Name", 
                        placeholder="My OpenAI Key",
                        info="Give this credential set a name for easy identification"
                    )
                    cred_provider = gr.Dropdown(
                        choices=[provider.value for provider in AIProvider],
                        label="Provider",
                        value=AIProvider.OPENAI.value
                    )
                    cred_api_key = gr.Textbox(
                        type="password",
                        label="API Key", 
                        placeholder="sk-..."
                    )
                    cred_base_url = gr.Textbox(
                        label="Base URL (Optional)", 
                        placeholder="https://api.openai.com/v1"
                    )
                    cred_is_default = gr.Checkbox(
                        label="Set as default for this provider",
                        value=False
                    )
                    
                    with gr.Row():
                        cancel_cred_btn = gr.Button("Cancel", variant="secondary", elem_classes=["btn", "btn-secondary"])
                        save_cred_btn = gr.Button("Save Credential", variant="primary", elem_classes=["btn", "btn-primary"])
                    
                    credential_message = gr.Markdown("")
        
        # Create Workspace Modal
        with gr.Column(visible=False) as create_workspace_modal:
            gr.Markdown("## ➕ Create New Workspace")
            
            new_workspace_name = gr.Textbox(
                label="Workspace Name", 
                placeholder="My Data Science Workspace"
            )
            new_workspace_desc = gr.Textbox(
                label="Description", 
                placeholder="Describe your workspace purpose and goals...",
                lines=3
            )
            
            with gr.Row():
                cancel_create_btn = gr.Button("Cancel", variant="secondary", elem_classes=["btn", "btn-secondary"])
                confirm_create_btn = gr.Button("Create Workspace", variant="primary", elem_classes=["btn", "btn-primary"])
            
            create_workspace_message = gr.Markdown("")
        
        # Create Notebook Modal
        with gr.Column(visible=False) as create_notebook_modal:
            gr.Markdown("## 📓 Create New Notebook")
            
            new_notebook_name = gr.Textbox(
                label="Notebook Name", 
                placeholder="My Analysis Notebook",
                elem_classes=["modern-input"]
            )
            
            with gr.Row():
                cancel_notebook_btn = gr.Button("Cancel", variant="secondary", elem_classes=["btn", "btn-secondary"])
                confirm_notebook_btn = gr.Button("Create Notebook", variant="primary", elem_classes=["btn", "btn-primary"])
            
            create_notebook_message = gr.Markdown("")
        
        # Color Picker Modal (must be at root level for proper rendering)
        color_picker_modal = gr.Column(
            visible=True, 
            elem_id="color_picker_modal_container",
            elem_classes=["color-picker-modal-overlay"]
        )
        
        with color_picker_modal:
            with gr.Column(elem_classes=["color-picker-content"]):
                gr.HTML('<h3 class="color-picker-title">Change Workspace Color</h3>')
                
                # Color options as individual HTML elements
                color_buttons_html = '''
                <div class="color-options">
                    <div class="color-option" data-color="blue" style="background-color: #3b82f6;" onclick="selectColor('blue')" title="Blue"></div>
                    <div class="color-option" data-color="green" style="background-color: #10b981;" onclick="selectColor('green')" title="Green"></div>
                    <div class="color-option" data-color="purple" style="background-color: #8b5cf6;" onclick="selectColor('purple')" title="Purple"></div>
                    <div class="color-option" data-color="orange" style="background-color: #f59e0b;" onclick="selectColor('orange')" title="Orange"></div>
                    <div class="color-option" data-color="red" style="background-color: #ef4444;" onclick="selectColor('red')" title="Red"></div>
                    <div class="color-option" data-color="pink" style="background-color: #ec4899;" onclick="selectColor('pink')" title="Pink"></div>
                    <div class="color-option" data-color="indigo" style="background-color: #6366f1;" onclick="selectColor('indigo')" title="Indigo"></div>
                    <div class="color-option" data-color="teal" style="background-color: #14b8a6;" onclick="selectColor('teal')" title="Teal"></div>
                    <div class="color-option" data-color="yellow" style="background-color: #eab308;" onclick="selectColor('yellow')" title="Yellow"></div>
                    <div class="color-option" data-color="gray" style="background-color: #6b7280;" onclick="selectColor('gray')" title="Gray"></div>
                </div>
                '''
                
                gr.HTML(color_buttons_html)
                
                with gr.Row():
                    cancel_color_btn = gr.Button("Cancel", variant="secondary", elem_classes=["btn", "btn-secondary"])
                    apply_color_btn = gr.Button("Apply Color", variant="primary", elem_classes=["btn", "btn-primary"], elem_id="apply_color_btn")
                
                color_picker_message = gr.Markdown("")
        
        # Hidden state variables for color picker
        selected_workspace_for_color = gr.State("")
        selected_color = gr.State("")
        
        # Hidden elements for operations (rendered but visually hidden via JS)
        with gr.Row(visible=True):
            enter_workspace_btn = gr.Button("Enter Workspace", visible=True, elem_id="enter_workspace_btn")
            selected_workspace_id = gr.Textbox("", visible=True, elem_id="selected_workspace_id")
            open_notebook_btn = gr.Button("Open Notebook", visible=True, elem_id="open_notebook_btn")
            delete_notebook_btn = gr.Button("Delete Notebook", visible=True, elem_id="delete_notebook_btn")
            selected_notebook_id = gr.Textbox("", visible=True, elem_id="selected_notebook_id")
            # Inputs for color picker API calls - these will be accessible by JavaScript
            color_workspace_id_input = gr.Textbox("", visible=True, elem_id="color_workspace_id_input")
            color_value_input = gr.Textbox("", visible=True, elem_id="color_value_input")
            # Hidden button for color update API calls
            apply_workspace_color_btn = gr.Button("Apply Workspace Color", visible=True, elem_id="apply_workspace_color_btn")
    
    def update_dashboard_content(language):
        """Update dashboard content based on selected language"""
        set_language(language)
        return (
            f"# 🚀 {t('app.title')} - {t('dashboard.title')}",  # title_markdown
            f"### 📁 {t('dashboard.workspaces')}",  # workspaces_title
            f"🔄 {t('dashboard.refresh')}",  # refresh_workspaces_btn
            f"➕ {t('dashboard.new_workspace')}",  # create_new_workspace_btn
            language  # current_language state
        )
        
    # Helper functions for i18n updates
    def update_login_content(language):
        """Update login page content based on selected language"""
        set_language(language)
        return (
            f'<h1 class="brand-title">{t("app.title")}</h1>',  # brand_title
            f'<p class="brand-subtitle">{t("app.subtitle")}</p>',  # brand_subtitle 
            f'<p class="brand-description">{t("app.description")}</p>',  # brand_description
            f'<h2 class="form-title">{t("auth.login.title")}</h2>',  # login_title
            f'<p class="form-subtitle">{t("auth.login.subtitle")}</p>',  # login_subtitle
            f'<h2 class="form-title">{t("auth.register.title")}</h2>',  # register_title
            f'<p class="form-subtitle">{t("auth.register.subtitle")}</p>',  # register_subtitle
            language  # current_language state
        )
    def generate_workspace_cards_html(workspaces):
        from i18n import t  # Import t function for translations
        print(f"DEBUG: generate_workspace_cards_html called with {len(workspaces) if workspaces else 0} workspaces")  # Debug log
        print(f"DEBUG: workspaces data: {workspaces}")  # Debug log
        
        if not workspaces:
            print("DEBUG: No workspaces found, showing create first workspace card")  # Debug log
            return f'''
            <div class="workspace-grid">
                <div class="workspace-card create-workspace-card" data-action="create">
                    <div style="font-size: 48px; margin-bottom: 16px; color: var(--color-primary-500);">➕</div>
                    <h3 style="color: var(--text-primary); margin-bottom: 8px;">{t("workspace.create_first")}</h3>
                    <p style="color: var(--text-muted); margin: 0;">{t("workspace.create_first_desc")}</p>
                </div>
            </div>
            '''
        
        print(f"DEBUG: Found {len(workspaces)} workspaces, generating cards")  # Debug log
        
        cards_html = '<div class="workspace-grid">'
        
        # Add create new workspace card
        cards_html += f'''
        <div class="workspace-card create-workspace-card" data-action="create">
            <div style="font-size: 48px; margin-bottom: 16px; color: var(--color-primary-500);">➕</div>
            <h3 style="color: var(--text-primary); margin-bottom: 8px;">{t("dashboard.new_workspace")}</h3>
            <p style="color: var(--text-muted); margin: 0;">{t("dashboard.new_workspace_desc")}</p>
        </div>
        '''
        
        # Add existing workspace cards
        for i, ws in enumerate(workspaces):
            # Determine card style based on workspace name or saved color
            card_class = "default"
            icon = "📁"
            
            # Get saved color or use default based on name
            workspace_color = ws.get('color', None)
            if workspace_color:
                card_class = f"color-{workspace_color}"
            elif "analytic" in ws['name'].lower() or "data" in ws['name'].lower():
                card_class = "analytics"
                icon = "📈"
            elif "marketing" in ws['name'].lower():
                card_class = "marketing"
                icon = "📢"
            elif "sales" in ws['name'].lower():
                card_class = "sales"
                icon = "💰"
            
            cards_html += f'''
            <div class="workspace-card {card_class}" data-workspace-id="{ws['id']}" data-workspace-name="{ws['name']}">
                <button class="workspace-edit-btn" data-workspace-id="{ws['id']}" onclick="event.stopPropagation(); showColorPicker('{ws['id']}')" title="{t('workspace.change_color')}">
                    ✏️
                </button>
                <div class="workspace-card-icon">{icon}</div>
                <div class="workspace-card-title">{ws['name']}</div>
                <div class="workspace-card-description">{ws['description'][:80]}{'...' if len(ws['description']) > 80 else ''}</div>
                <div class="workspace-card-stats">
                    <span>{ws['notebook_count']} notebooks</span>
                    <span>Updated {ws['updated_at']}</span>
                </div>
            </div>
            '''
        
        cards_html += '</div>'
        
        return cards_html
    
    # Event handlers for authentication
    def handle_login(username_input, password_input):
        success, message, token, user = login_user(username_input, password_input)
        if success:
            workspaces, _ = get_user_workspaces(token)
            cards_html = generate_workspace_cards_html(workspaces)
            return (
                gr.update(visible=False),  # Hide login page
                gr.update(visible=True),   # Show main app
                gr.update(value=f"👋 Welcome, **{user}**!"),  # Update user display
                token,  # Update session token
                user,   # Update username
                True,   # Set logged in state
                gr.update(value=message),  # Login message
                cards_html,  # Load workspace cards
                gr.update(visible=True),   # Show dashboard
                gr.update(visible=False),  # Hide workspace detail
                gr.update(visible=False)   # Hide create modal
            )
        else:
            return (
                gr.update(visible=True),   # Keep login page visible
                gr.update(visible=False),  # Keep main app hidden
                gr.update(value="Welcome!"),  # Reset user display
                "",     # Clear session token
                "",     # Clear username
                False,  # Set logged out state
                gr.update(value=f"❌ {message}"),  # Show error message
                "",     # Empty workspace cards
                gr.update(visible=True),   # Show dashboard
                gr.update(visible=False),  # Hide workspace detail
                gr.update(visible=False)   # Hide create modal
            )
    
    def handle_register(username_input, password_input, confirm_password_input):
        success, message = register_user(username_input, password_input, confirm_password_input)
        if success:
            return gr.update(value=f"✅ {message}")
        else:
            return gr.update(value=f"❌ {message}")
    
    def handle_logout(token):
        logout_user(token)
        return (
            gr.update(visible=True),   # Show login page
            gr.update(visible=False),  # Hide main app
            gr.update(value="Welcome!"),  # Reset user display
            "",     # Clear session token
            "",     # Clear username
            False,  # Set logged out state
            []      # Clear message history
        )
    
    def handle_refresh_workspaces(token):
        workspaces, _ = get_user_workspaces(token)
        cards_html = generate_workspace_cards_html(workspaces)
        return cards_html, ""
    
    def handle_show_create_modal():
        return (
            gr.update(visible=False),  # Hide dashboard
            gr.update(visible=False),  # Hide workspace detail
            gr.update(visible=True)    # Show create modal
        )
    
    def handle_cancel_create():
        return (
            gr.update(visible=True),   # Show dashboard
            gr.update(visible=False),  # Hide workspace detail
            gr.update(visible=False),  # Hide create modal
            "",  # Clear name
            "",  # Clear description
            ""   # Clear message
        )
    
    def handle_create_workspace(token, name, description):
        print(f"DEBUG: handle_create_workspace called with name='{name}', description='{description}'")  # Debug log
        
        message, workspaces, _ = create_workspace(token, name, description)
        print(f"DEBUG: create_workspace returned: message='{message}', workspaces_count={len(workspaces) if workspaces else 0}")  # Debug log
        
        cards_html = generate_workspace_cards_html(workspaces)
        print(f"DEBUG: generate_workspace_cards_html returned HTML length: {len(cards_html)}")  # Debug log
        
        return (
            gr.update(visible=True),   # Show dashboard
            gr.update(visible=False),  # Hide workspace detail
            gr.update(visible=False),  # Hide create modal
            cards_html,  # Update workspace cards
            "",  # Clear name
            "",  # Clear description
            message  # Show message
        )
    
    def handle_enter_workspace(token, workspace_id):
        # This will be triggered by JavaScript, we need a hidden button
        message, notebooks, ws_name, ws_id = enter_workspace(token, workspace_id)
        return (
            gr.update(visible=False),  # Hide dashboard
            gr.update(visible=True),   # Show workspace detail
            gr.update(visible=False),  # Hide create modal
            f"## 📊 {ws_name}",  # Update workspace title
            message,  # Show enter message
            ws_id,    # Update current workspace ID
            ws_name   # Update current workspace name
        )
    
    def handle_back_to_dashboard():
        return (
            gr.update(visible=True),   # Show dashboard
            gr.update(visible=False),  # Hide workspace detail
            gr.update(visible=False)   # Hide create modal
        )
    
    def handle_show_create_notebook_modal():
        return (
            gr.update(visible=False),  # Hide workspace detail
            gr.update(visible=True)    # Show create notebook modal
        )
    
    def handle_cancel_create_notebook():
        return (
            gr.update(visible=True),   # Show workspace detail
            gr.update(visible=False),  # Hide create notebook modal
            "",  # Clear name
            ""   # Clear message
        )
    
    def handle_create_notebook(token, workspace_id, notebook_name):
        print(f"DEBUG: handle_create_notebook called with workspace_id='{workspace_id}', notebook_name='{notebook_name}'")
        
        message, notebooks_html = create_notebook_in_workspace(token, workspace_id, notebook_name)
        print(f"DEBUG: create_notebook_in_workspace returned: message='{message}', html_length={len(notebooks_html) if notebooks_html else 0}")
        
        return (
            gr.update(visible=True),   # Show workspace detail
            gr.update(visible=False),  # Hide create notebook modal
            notebooks_html,  # Update notebooks list
            "",  # Clear name
            message  # Show message in notebook_message
        )
    
    def handle_refresh_notebooks(token, workspace_id):
        notebooks = user_manager.get_workspace_notebooks(workspace_id)
        notebooks_html = generate_notebooks_html(notebooks)
        return notebooks_html, ""
    
    # Add event handler for workspace entry
    def handle_workspace_entry(token, workspace_id):
        if not workspace_id:
            return (
                gr.update(),  # No change to dashboard
                gr.update(),  # No change to workspace detail
                gr.update(),  # No change to create modal
                gr.update(),  # No change to workspace title
                "",           # Clear message
                "",           # Clear current workspace ID
                "",           # Clear current workspace name
                ""            # Clear notebooks list
            )
        
        message, notebooks_html, ws_name, ws_id = enter_workspace(token, workspace_id)
        return (
            gr.update(visible=False),  # Hide dashboard
            gr.update(visible=True),   # Show workspace detail
            gr.update(visible=False),  # Hide create modal
            f"## 📊 {ws_name}",        # Update workspace title
            message,                   # Show enter message
            ws_id,                     # Update current workspace ID
            ws_name,                   # Update current workspace name
            notebooks_html             # Update notebooks list
        )
    
    # Bind the hidden enter workspace button
    enter_workspace_btn.click(
        fn=handle_workspace_entry,
        inputs=[session_token, selected_workspace_id],
        outputs=[workspace_dashboard, workspace_detail, create_workspace_modal, 
                workspace_detail_title, workspace_message, current_workspace_id, current_workspace_name, notebooks_list]
    )
    
    # Function to handle opening notebooks (navigate to AI Agent page)
    def handle_open_notebook_action(token, workspace_id, notebook_id):
        """Handle opening a notebook and navigate to AI Agent page"""
        message, dashboard_visibility, workspace_detail_visibility, ai_agent_page_visibility, notebook_context, contextual_prompt, notebook_name = open_notebook(token, workspace_id, notebook_id)
        
        # Also load credentials for the default provider when opening AI agent page
        credential_options = load_user_credentials_for_provider(token, AIProvider.OPENAI.value)
        
        return (
            message,                       # notebook_message  
            dashboard_visibility,          # workspace_dashboard visibility
            workspace_detail_visibility,   # workspace_detail visibility
            ai_agent_page_visibility,      # ai_agent_page visibility
            notebook_context,              # current_notebook_display content
            contextual_prompt,             # user_input (set context prompt)
            notebook_id,                  # current_notebook_id (state)
            notebook_name,                 # current_notebook_name (state)
            credential_options             # credential_select options
        )
    
    # Bind the hidden open notebook button
    open_notebook_btn.click(
        fn=handle_open_notebook_action,
        inputs=[session_token, current_workspace_id, selected_notebook_id],
        outputs=[notebook_message, workspace_dashboard, workspace_detail, ai_agent_page, current_notebook_display, user_input, current_notebook_id, current_notebook_name, credential_select]
    )
    
    # Function to handle deleting notebooks
    def handle_delete_notebook_action(token, workspace_id, notebook_id):
        """Handle deleting a notebook"""
        message, notebooks_html = delete_notebook(token, workspace_id, notebook_id)
        return message, notebooks_html
    
    # Bind the hidden delete notebook button
    delete_notebook_btn.click(
        fn=handle_delete_notebook_action,
        inputs=[session_token, current_workspace_id, selected_notebook_id],
        outputs=[notebook_message, notebooks_list]
    )
    
    # Function to handle workspace color updates via inputs
    def handle_apply_workspace_color(token, workspace_id, color):
        """Handle workspace color update with direct inputs"""
        print(f"DEBUG: Color update called with workspace_id='{workspace_id}', color='{color}'")
        
        if not workspace_id or not color:
            print(f"DEBUG: Missing workspace_id or color")
            workspaces, _ = get_user_workspaces(token)
            cards_html = generate_workspace_cards_html(workspaces)
            return "Missing workspace ID or color", cards_html
            
        # Call the update function
        message, updated_workspaces = update_workspace_color(token, workspace_id, color)
        print(f"DEBUG: Update result - message: '{message}'")

        # Ensure the second output is rendered HTML, not raw workspace dicts/list
        cards_html = (
            generate_workspace_cards_html(updated_workspaces)
            if isinstance(updated_workspaces, list)
            else updated_workspaces
        )

        return message, cards_html
    
    # Bind the hidden color update button with the new inputs
    apply_workspace_color_btn.click(
        fn=handle_apply_workspace_color,
        inputs=[session_token, color_workspace_id_input, color_value_input],
        outputs=[workspace_message, workspace_cards]
    )
    
    # Function to clear notebook context when switching tabs or workspaces
    def clear_notebook_context():
        return (
            "",                       # Clear current_notebook_display content
            gr.update(visible=False), # Hide ai_agent_page
            "",                       # Clear user_input
            "",                       # Clear current_notebook_id
            ""                        # Clear current_notebook_name
    )
    
    # Language change event - updated to work with hidden dropdown
    language_dropdown.change(
        fn=update_login_content,
        inputs=[language_dropdown],
        outputs=[brand_title, brand_subtitle, brand_description, login_title, login_subtitle, register_title, register_subtitle, current_language]
    )
    
    # Update dashboard content when language changes (if in main app)
    language_dropdown.change(
        fn=update_dashboard_content,
        inputs=[language_dropdown],
        outputs=[title_markdown, workspaces_title, refresh_workspaces_btn, create_new_workspace_btn, current_language]
    )
    
    # Bind authentication events
    login_btn.click(
        fn=handle_login,
        inputs=[login_username, login_password],
        outputs=[login_page, main_app, user_display, session_token, username, is_logged_in, 
                login_message, workspace_cards, workspace_dashboard, workspace_detail, create_workspace_modal]
    )
    
    register_btn.click(
        fn=handle_register,
        inputs=[reg_username, reg_password, reg_confirm_password],
        outputs=[register_message]
    )
    
    logout_btn.click(
        fn=handle_logout,
        inputs=[session_token],
        outputs=[login_page, main_app, user_display, session_token, username, is_logged_in, msg_state]
    )
    
    # Workspace management events
    refresh_workspaces_btn.click(
        fn=handle_refresh_workspaces,
        inputs=[session_token],
        outputs=[workspace_cards, workspace_message]
    )
    
    create_new_workspace_btn.click(
        fn=handle_show_create_modal,
        outputs=[workspace_dashboard, workspace_detail, create_workspace_modal]
    )
    
    cancel_create_btn.click(
        fn=handle_cancel_create,
        outputs=[workspace_dashboard, workspace_detail, create_workspace_modal, 
                new_workspace_name, new_workspace_desc, create_workspace_message]
    )
    
    confirm_create_btn.click(
        fn=handle_create_workspace,
        inputs=[session_token, new_workspace_name, new_workspace_desc],
        outputs=[workspace_dashboard, workspace_detail, create_workspace_modal, 
                workspace_cards, new_workspace_name, new_workspace_desc, workspace_message]
    )
    
    def handle_back_to_dashboard_with_clear():
        dashboard_result = handle_back_to_dashboard()
        clear_result = clear_notebook_context()
        return dashboard_result + clear_result
    
    back_to_dashboard_btn.click(
        fn=handle_back_to_dashboard_with_clear,
        outputs=[workspace_dashboard, workspace_detail, create_workspace_modal, 
                current_notebook_display, ai_agent_page, user_input, current_notebook_id, current_notebook_name]
    )
    
    # Notebook management
    create_new_notebook_btn.click(
        fn=handle_show_create_notebook_modal,
        outputs=[workspace_detail, create_notebook_modal]
    )
    
    cancel_notebook_btn.click(
        fn=handle_cancel_create_notebook,
        outputs=[workspace_detail, create_notebook_modal, new_notebook_name, create_notebook_message]
    )
    
    confirm_notebook_btn.click(
        fn=handle_create_notebook,
        inputs=[session_token, current_workspace_id, new_notebook_name],
        outputs=[workspace_detail, create_notebook_modal, notebooks_list, new_notebook_name, notebook_message]
    )
    
    refresh_notebooks_btn.click(
        fn=handle_refresh_notebooks,
        inputs=[session_token, current_workspace_id],
        outputs=[notebooks_list, notebook_message]
    )
    
    # Test function to check current state
    # Debug button binding
    # Hidden notebook operations
    def handle_open_notebook(token, workspace_id, notebook_id):
        message, dashboard_visibility, workspace_detail_visibility, ai_agent_page_visibility, notebook_context, contextual_prompt, notebook_name = open_notebook(token, workspace_id, notebook_id)
        
        return (
            message,                       # notebook_message
            dashboard_visibility,          # workspace_dashboard visibility
            workspace_detail_visibility,   # workspace_detail visibility
            ai_agent_page_visibility,      # ai_agent_page visibility
            notebook_context,              # current_notebook_display content
            contextual_prompt,             # user_input (set context prompt)
            notebook_id,                  # current_notebook_id (state)
            notebook_name                  # current_notebook_name (state)
        )
    
    # Duplicate handlers removed (bindings already defined above)
    
    # Back to notebooks button from AI Agent page
    back_to_notebooks_btn.click(
        fn=back_to_notebooks,
        inputs=[session_token],
        outputs=[workspace_dashboard, workspace_detail, ai_agent_page]
    )
    
    # Jupyter Agent events (existing functionality)
    generate_btn.click(
        fn=execute_jupyter_agent,
        inputs=[user_input, files, msg_state, provider_dropdown, model_dropdown, credential_select],
        outputs=[html_output, msg_state, file, error_display],
        show_progress="hidden",
    )

    clear_btn.click(fn=clear, inputs=[msg_state], outputs=[msg_state, html_output, file])

    def update_model_suggestions(provider, session_token):
        """Update model dropdown based on selected provider and preload credentials if any"""
        if provider in [p.value for p in AIProvider]:
            provider_enum = AIProvider(provider)
            # Get static models only (avoid API calls at startup)
            try:
                models = config_manager.get_provider_models(provider_enum)
                model_update = gr.update(choices=models or [], value=(models[0] if models else None))
            except Exception as e:
                print(f"Error loading models: {e}")
                models = ["gpt-4o-mini"]  # Fallback to basic model
                model_update = gr.update(choices=models or [], value=(models[0] if models else None))

            # Also refresh credential select for this provider
            cred_update = load_user_credentials_for_provider(session_token, provider)
            return model_update, cred_update
        return gr.update(choices=[], value=None), gr.update(choices=[], value=None)
    
    def load_user_credentials_for_provider(session_token, provider):
        """Load user credentials for the selected provider"""
        is_valid, username = validate_session(session_token)
        if not is_valid:
            return gr.update(choices=[], value=None)
        
        try:
            provider_enum = AIProvider(provider) if provider else None
            if provider_enum:
                credentials = user_manager.get_user_credentials(username, provider_enum.value)
                if credentials:
                    # Handle dataclass or dict
                    def as_tuple(cred):
                        if hasattr(cred, 'name'):
                            label = f"{cred.name} {'(Default)' if getattr(cred, 'is_default', False) else ''}"
                            return (label, getattr(cred, 'id', None))
                        else:
                            return (f"{cred.get('name')} {'(Default)' if cred.get('is_default') else ''}", cred.get('id'))
                    choices = [as_tuple(cred) for cred in credentials]
                    # Auto-select default credential if available
                    default_cred = user_manager.get_default_credential(username, provider_enum.value)
                    if default_cred is not None:
                        default_value = getattr(default_cred, 'id', None) if hasattr(default_cred, 'id') else default_cred.get('id')
                    else:
                        first = credentials[0]
                        default_value = getattr(first, 'id', None) if hasattr(first, 'id') else first.get('id')
                    return gr.update(choices=choices, value=default_value)
        except Exception as e:
            print(f"Error loading credentials: {e}")
        
        return gr.update(choices=[], value=None)
    
    
    # Credential Management Functions
    def show_credentials_modal(session_token):
        """Show the credentials management modal and load credentials"""
        credentials_html = generate_credentials_html(session_token)
        return gr.update(visible=True), credentials_html
    
    def hide_credentials_modal():
        """Hide the credentials management modal"""
        return gr.update(visible=False)
    
    def save_user_credential(session_token, name, provider, api_key, base_url, is_default):
        """Save a new user credential"""
        is_valid, username = validate_session(session_token)
        if not is_valid:
            return "Session expired. Please login again.", "", "", "", "", False, ""
        
        if not name or not provider or not api_key:
            return "Please fill in all required fields.", "", "", "", "", False, ""
        
        try:
            credential_id = user_manager.create_user_credential(
                username=username,
                name=name,
                provider=provider,
                api_key=api_key,
                base_url=base_url if base_url else None,
                is_default=is_default
            )
            
            if credential_id:
                # Refresh credentials list
                credentials_html = generate_credentials_html(session_token)
                message = f"✅ Credential '{name}' saved successfully!"
                
                # Update config manager in-memory so provider becomes available immediately
                try:
                    provider_enum = AIProvider(provider)
                    config_manager.set_api_key(provider_enum, api_key)
                    if base_url:
                        config_manager.set_base_url(provider_enum, base_url)
                except Exception as e:
                    print(f"Warning: could not set config manager keys: {e}")

                # Clear form fields
                return message, credentials_html, "", provider, "", "", False
            else:
                return "❌ Failed to save credential.", "", "", "", "", False, ""
        except Exception as e:
            return f"❌ Error saving credential: {str(e)}", "", "", "", "", False, ""
    
    def refresh_credential_select_after_save(session_token, current_provider):
        """Refresh the credential select dropdown after saving"""
        return load_user_credentials_for_provider(session_token, current_provider)

    def on_credential_change(credential_id, provider):
        """No-op hook to allow future reactive side-effects when credential changes"""
        # We don't fetch secret again here; it's applied at generation time
        return gr.update()
    
    def generate_credentials_html(session_token):
        """Generate HTML for displaying user credentials"""
        is_valid, username = validate_session(session_token)
        if not is_valid:
            return ""
        
        try:
            all_credentials = user_manager.get_user_credentials(username)
            
            if not all_credentials:
                return '''
                <div style="text-align: center; padding: 40px; color: #666;">
                    <div style="font-size: 48px; margin-bottom: 16px;">🔑</div>
                    <h3>No credentials saved</h3>
                    <p>Add your first API credential to get started!</p>
                </div>
                '''
            
            html = '<div style="display: flex; flex-direction: column; gap: 12px;">'
            
            for cred in all_credentials:
                if hasattr(cred, 'provider'):
                    provider_name = str(getattr(cred, 'provider', '')).title()
                    is_default = bool(getattr(cred, 'is_default', False))
                    name = getattr(cred, 'name', '')
                    api_key = getattr(cred, 'api_key', '')
                    created_at = getattr(cred, 'created_at', '')
                    cred_id = getattr(cred, 'id', '')
                else:
                    provider_name = str(cred.get('provider', '')).title()
                    is_default = bool(cred.get('is_default', False))
                    name = cred.get('name', '')
                    api_key = cred.get('api_key', '')
                    created_at = cred.get('created_at', '')
                    cred_id = cred.get('id', '')
                default_badge = '<span style="background: #28a745; color: white; padding: 2px 6px; border-radius: 3px; font-size: 10px; margin-left: 8px;">DEFAULT</span>' if is_default else ''
                masked_key = f"{api_key[:8]}..." if isinstance(api_key, str) and len(api_key) > 8 else "***"
                created_date = created_at[:10] if isinstance(created_at, str) and len(created_at) >= 10 else ''
                
                html += f'''
                <div class="credential-item" style="background: white; border: 1px solid #e1e5e9; border-radius: 12px; padding: 16px;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <div>
                            <h4 style="margin: 0 0 8px 0; color: #333; font-size: 16px;">🔑 {name}{default_badge}</h4>
                            <div style="font-size: 12px; color: #666;">
                                <span>Provider: {provider_name}</span> • 
                                <span>Key: {masked_key}</span> • 
                                <span>Created: {created_date}</span>
                            </div>
                        </div>
                        <div style="display: flex; gap: 8px;">
                            <button class="cred-btn edit-btn" data-cred-id="{cred_id}" style="background: #6c757d; color: white; border: none; padding: 6px 12px; border-radius: 6px; font-size: 12px; cursor: pointer;">
                                Edit
                            </button>
                            <button class="cred-btn delete-btn" data-cred-id="{cred_id}" style="background: #dc3545; color: white; border: none; padding: 6px 12px; border-radius: 6px; font-size: 12px; cursor: pointer;">
                                Delete
                            </button>
                        </div>
                    </div>
                </div>
                '''
            
            html += '</div>'
            return html
        except Exception as e:
            return f"<p>Error loading credentials: {str(e)}</p>"

    provider_dropdown.change(
        fn=update_model_suggestions,
        inputs=[provider_dropdown, session_token],
        outputs=[model_dropdown, credential_select]
    )

    # When credential changes, keep selection (placeholder for future side-effects)
    credential_select.change(
        fn=on_credential_change,
        inputs=[credential_select, provider_dropdown],
        outputs=[credential_message]
    )
    
    # Update credential dropdown when provider changes
    provider_dropdown.change(
        fn=load_user_credentials_for_provider,
        inputs=[session_token, provider_dropdown],
        outputs=[credential_select]
    )
    
    
    # Credential management event handlers
    manage_credentials_btn.click(
        fn=show_credentials_modal,
        inputs=[session_token],
        outputs=[credentials_modal, credentials_list]
    )
    
    close_credentials_btn.click(
        fn=hide_credentials_modal,
        outputs=[credentials_modal]
    ).then(
        fn=load_user_credentials_for_provider,
        inputs=[session_token, provider_dropdown],
        outputs=[credential_select]
    )
    
    cancel_cred_btn.click(
        fn=hide_credentials_modal,
        outputs=[credentials_modal]
    )
    
    save_cred_btn.click(
        fn=save_user_credential,
        inputs=[session_token, cred_name, cred_provider, cred_api_key, cred_base_url, cred_is_default],
        outputs=[credential_message, credentials_list, cred_name, cred_provider, cred_api_key, cred_base_url, cred_is_default]
    ).then(
        fn=load_user_credentials_for_provider,
        inputs=[session_token, provider_dropdown],
        outputs=[credential_select]
    ).then(
        fn=update_model_suggestions,
        inputs=[provider_dropdown, session_token],
        outputs=[model_dropdown, credential_select]
    )
    

    demo.load(
        fn=None,
        inputs=None,
        outputs=None,
        js=""" () => {
    if (document.querySelectorAll('.dark').length) {
        document.querySelectorAll('.dark').forEach(el => el.classList.remove('dark'));
    }
    
    // Hide the enter workspace button visually while keeping it in DOM
    const enterBtn = document.querySelector('#enter_workspace_btn') ||
                     document.querySelector('button[id="enter_workspace_btn"]') ||
                     document.querySelector('button[data-testid*="enter_workspace_btn"]') ||
                     Array.from(document.querySelectorAll('button')).find(btn => btn.textContent.trim() === 'Enter Workspace');
    if (enterBtn) {
        enterBtn.style.display = 'none';
        // Add a class for easier identification
        enterBtn.classList.add('hidden-workspace-enter-btn');
    } else {
        console.log('Enter workspace button not found during setup');
    }
    
    // Hide the selected workspace id input
    const hiddenInputElem = document.querySelector('#selected_workspace_id') ||
                            document.querySelector('input[id="selected_workspace_id"]') ||
                            document.querySelector('input[data-testid*="selected_workspace_id"]') ||
                            Array.from(document.querySelectorAll('input')).find(input => 
                                input.getAttribute('aria-label')?.includes('Selected Workspace ID'));
    if (hiddenInputElem) {
        hiddenInputElem.style.display = 'none';
        // Add a class for easier identification
        hiddenInputElem.classList.add('hidden-workspace-id-input');
    } else {
        console.log('Selected workspace ID input not found during setup');
    }
    
    // Hide notebook operation elements
    const openNotebookBtn = document.querySelector('#open_notebook_btn') ||
                           Array.from(document.querySelectorAll('button')).find(btn => 
                               btn.textContent.trim() === 'Open Notebook');
    if (openNotebookBtn) {
        openNotebookBtn.style.display = 'none';
        openNotebookBtn.classList.add('hidden-open-notebook-btn');
    }
    
    const deleteNotebookBtn = document.querySelector('#delete_notebook_btn') ||
                             Array.from(document.querySelectorAll('button')).find(btn => 
                                 btn.textContent.trim() === 'Delete Notebook');
    if (deleteNotebookBtn) {
        deleteNotebookBtn.style.display = 'none';
        deleteNotebookBtn.classList.add('hidden-delete-notebook-btn');
    }
    
    const selectedNotebookInput = document.querySelector('#selected_notebook_id') ||
                                 Array.from(document.querySelectorAll('input')).find(input => 
                                     input.getAttribute('aria-label')?.includes('Selected Notebook ID'));
    if (selectedNotebookInput) {
        selectedNotebookInput.style.display = 'none';
        selectedNotebookInput.classList.add('hidden-notebook-id-input');
    }
    
    
    // Set up workspace card click handlers using event delegation
    function setupWorkspaceCardHandlers() {
        // Remove any existing listeners to prevent duplicates
        document.removeEventListener('click', handleWorkspaceCardClick);
        document.removeEventListener('click', handleNotebookButtonClick);
        
        // Add event listener for workspace card clicks with more specific targeting
        document.addEventListener('click', function(event) {
            // Skip if clicking notebook cards - let handleNotebookButtonClick handle it
            if (event.target.closest('.notebook-card')) {
                console.log('Click on notebook card - letting handleNotebookButtonClick handle it');
                return;
            }
            // Skip if clicking inside create-notebook-section - let Gradio handle it
            if (event.target.closest('.create-notebook-section')) {
                console.log('Click inside create-notebook-section - ignoring for Gradio');
                return;
            }
            handleWorkspaceCardClick(event);
        });
         
        // Add event listener for notebook button clicks
        document.addEventListener('click', handleNotebookButtonClick);
    }
    
    function handleWorkspaceCardClick(event) {
        console.log('Workspace card clicked!', event.target);
        
        // Ignore clicks on hidden buttons and notebook buttons to prevent conflicts
        // Ignore clicks on specific buttons and inputs to prevent interference with Gradio events
        if (event.target.classList.contains('hidden-workspace-enter-btn') || 
            event.target.id === 'enter_workspace_btn' ||
            event.target.id === 'language_toggle' ||
            event.target.closest('#language_toggle') ||
            event.target.classList.contains('language-globe-btn') ||
            event.target.closest('.language-globe-btn') ||
            event.target.classList.contains('notebook-btn') ||
            event.target.classList.contains('open-btn') ||
            event.target.classList.contains('delete-btn') ||
            event.target.textContent.includes('Create Notebook') ||
            event.target.textContent.includes('Debug State') ||
            event.target.closest('button')?.textContent.includes('Create Notebook') ||
            event.target.closest('button')?.textContent.includes('Debug State') ||
            event.target.closest('.create-notebook-section')) {
            console.log('Ignoring click on button or input element - letting Gradio handle it');
            return;
        }
        
        // Check if clicked on a workspace card or its child elements
        const card = event.target.closest('.workspace-card');
        if (!card) {
            console.log('No workspace card found');
            return;
        }
        
        console.log('Found workspace card:', card);
        console.log('Card dataset:', card.dataset);
        
        // Handle create new workspace card
        if (card.dataset.action === 'create') {
            console.log('Create workspace card clicked');
            const createBtn = document.querySelector('button[data-testid="create_new_workspace_btn"]') || 
                             Array.from(document.querySelectorAll('button')).find(btn => btn.textContent.includes('New Workspace'));
            if (createBtn) {
                console.log('Found create button, clicking...');
                createBtn.click();
            } else {
                console.log('Create button not found');
            }
            return;
        }
        
        // Handle existing workspace cards
        if (card.dataset.workspaceId) {
            const workspaceId = card.dataset.workspaceId;
            const workspaceName = card.dataset.workspaceName;
            console.log('Existing workspace card clicked:', workspaceId, workspaceName);
            
            // Debug: List all possible input elements
            console.log('All inputs:', Array.from(document.querySelectorAll('input')));
            console.log('All textboxes:', Array.from(document.querySelectorAll('[data-testid*="textbox"]')));
            
            // Store the workspace ID in the hidden input
            // Find the Gradio textbox container
            const hiddenInputContainer = document.querySelector('#selected_workspace_id') ||
                                        document.querySelector('.hidden-workspace-id-input');
            
            // Find the actual input/textarea inside the container
            const hiddenInput = hiddenInputContainer?.querySelector('textarea') ||
                               hiddenInputContainer?.querySelector('input') ||
                               document.querySelector('input[data-testid*="selected_workspace_id"]') ||
                               document.querySelector('textarea[data-testid*="selected_workspace_id"]');
            
            if (hiddenInput) {
                console.log('Found hidden input:', hiddenInput);
                console.log('Input type:', hiddenInput.tagName);
                hiddenInput.value = workspaceId;
                hiddenInput.focus();
                hiddenInput.dispatchEvent(new Event('input', { bubbles: true }));
                hiddenInput.dispatchEvent(new Event('change', { bubbles: true }));
                hiddenInput.blur();
                console.log('Set workspace ID to:', workspaceId);
            } else {
                console.log('Selected workspace ID input not found');
                console.log('Hidden input container:', hiddenInputContainer);
                if (hiddenInputContainer) {
                    console.log('Container contents:', hiddenInputContainer.innerHTML);
                }
            }
            
            // Wait a moment for the input to be processed, then click the button
            setTimeout(() => {
            // Find and click the hidden enter workspace button
                const enterBtn = document.querySelector('.hidden-workspace-enter-btn') ||
                                document.querySelector('#enter_workspace_btn') ||
                            document.querySelector('button[id="enter_workspace_btn"]') ||
                                document.querySelector('button[data-testid*="enter_workspace_btn"]') ||
                            Array.from(document.querySelectorAll('button')).find(btn => 
                                btn.textContent.trim() === 'Enter Workspace');
                
            if (enterBtn) {
                    console.log('Found enter button:', enterBtn);
                    console.log('Clicking enter button...');
                    
                    // Add event listener to prevent propagation when this button is clicked
                    enterBtn.addEventListener('click', function(e) {
                        e.stopPropagation();
                    }, { once: true });
                    
                enterBtn.click();
            } else {
                console.log('Enter workspace button not found');
                    console.log('Available buttons with testids:', 
                        Array.from(document.querySelectorAll('button[data-testid]')).map(b => b.getAttribute('data-testid')));
                    console.log('Button texts:', 
                        Array.from(document.querySelectorAll('button')).map(b => b.textContent.trim()));
                }
            }, 100);
        } else {
            console.log('No workspace ID found in card dataset');
        }
    }
    
    function handleNotebookButtonClick(event) {
        console.log('handleNotebookButtonClick triggered', event.target); // Debug log
        
        // Ignore language globe button clicks
        if (event.target.id === 'language_toggle' ||
            event.target.closest('#language_toggle') ||
            event.target.classList.contains('language-globe-btn') ||
            event.target.closest('.language-globe-btn')) {
            console.log('Ignoring language button click');
            return;
        }
        
        // Check if clicking on a notebook card
        const notebookCard = event.target.closest('.notebook-card');
        if (notebookCard) {
            console.log('Notebook card clicked');
            
            // Handle create new notebook card
            if (notebookCard.dataset.action === 'create') {
                console.log('Create notebook card clicked');
                const createBtn = document.querySelector('button[data-testid="create_new_notebook_btn"]') || 
                                 Array.from(document.querySelectorAll('button')).find(btn => 
                                    btn.textContent.includes('Create Notebook') && !btn.classList.contains('notebook-btn'));
                if (createBtn) {
                    console.log('Found create notebook button, clicking...');
                    createBtn.click();
                } else {
                    console.log('Create notebook button not found');
                }
                return;
            }
            
            // If clicking on an action button inside the card, handle it
            if (event.target.classList.contains('notebook-btn')) {
                console.log('Processing notebook action button inside card');
                event.stopPropagation(); 
                event.preventDefault();
                // Continue to the button handling logic below
            } else {
                // Clicking anywhere else on the card (not the create card, not action buttons) = open the notebook
                const notebookId = notebookCard.dataset.notebookId;
                if (notebookId) {
                    console.log('Opening notebook from card click:', notebookId);
                    // Find the Open button and trigger it
                    const openBtn = notebookCard.querySelector('.open-btn');
                    if (openBtn) {
                        openBtn.click();
                    }
                }
                return;
            }
        }
        
        // Only handle buttons with notebook-btn class (Open/Delete notebook buttons)
        if (!event.target.classList.contains('notebook-btn')) {
            console.log('Not a notebook-btn, ignoring');
            return;
        }
        
        // Don't handle the modal Create Notebook button - let Gradio handle it
        if (event.target.textContent.includes('Create Notebook') && 
            !event.target.classList.contains('open-btn') &&
            !event.target.classList.contains('delete-btn')) {
            console.log('Create notebook button - letting Gradio handle it');
            return;
        }
        
        console.log('Processing notebook action button');
        event.stopPropagation(); 
        event.preventDefault();  
        
        const notebookId = event.target.getAttribute('data-notebook-id');
        const action = event.target.getAttribute('data-action');
        
        console.log('Notebook button clicked:', action, 'for notebook:', notebookId);
        
        if (!notebookId || !action) {
            console.log('Missing notebook ID or action');
            return;
        }
        
        // Find and update the hidden notebook ID input
        const notebookInputContainer = document.querySelector('#selected_notebook_id') ||
                                      document.querySelector('.hidden-notebook-id-input');
        
        const notebookInput = notebookInputContainer?.querySelector('textarea') ||
                             notebookInputContainer?.querySelector('input') ||
                             document.querySelector('input[data-testid*="selected_notebook_id"]') ||
                             document.querySelector('textarea[data-testid*="selected_notebook_id"]');
        
        if (notebookInput) {
            console.log('Found notebook input:', notebookInput);
            notebookInput.value = notebookId;
            notebookInput.focus();
            notebookInput.dispatchEvent(new Event('input', { bubbles: true }));
            notebookInput.dispatchEvent(new Event('change', { bubbles: true }));
            notebookInput.blur();
            console.log('Set notebook ID to:', notebookId);
        } else {
            console.log('Notebook ID input not found');
            console.log('Notebook input container:', notebookInputContainer);
        }
        
        // Find and click the appropriate hidden button
        setTimeout(() => {
            let targetBtn;
            
            if (action === 'open') {
                targetBtn = document.querySelector('.hidden-open-notebook-btn') ||
                           document.querySelector('#open_notebook_btn') ||
                           Array.from(document.querySelectorAll('button')).find(btn => 
                               btn.textContent.trim() === 'Open Notebook');
            } else if (action === 'delete') {
                targetBtn = document.querySelector('.hidden-delete-notebook-btn') ||
                           document.querySelector('#delete_notebook_btn') ||
                           Array.from(document.querySelectorAll('button')).find(btn => 
                               btn.textContent.trim() === 'Delete Notebook');
            }
            
            if (targetBtn) {
                console.log('Found target button:', targetBtn);
                targetBtn.addEventListener('click', function(e) {
                    e.stopPropagation();
                }, { once: true });
                targetBtn.click();
            } else {
                console.log('Target button not found for action:', action);
            }
        }, 100);
    }
    
     // Function to verify elements exist and retry if needed
     function verifyElementsExist() {
         const enterBtn = document.querySelector('.hidden-workspace-enter-btn') ||
                         document.querySelector('#enter_workspace_btn') ||
                         Array.from(document.querySelectorAll('button')).find(btn => 
                             btn.textContent.trim() === 'Enter Workspace');
         
         const hiddenInput = document.querySelector('.hidden-workspace-id-input') ||
                            document.querySelector('#selected_workspace_id') ||
                            Array.from(document.querySelectorAll('input')).find(input => 
                                input.getAttribute('aria-label')?.includes('Selected Workspace ID'));
         
         const openNotebookBtn = document.querySelector('.hidden-open-notebook-btn') ||
                                document.querySelector('#open_notebook_btn');
         
         const deleteNotebookBtn = document.querySelector('.hidden-delete-notebook-btn') ||
                                  document.querySelector('#delete_notebook_btn');
         
         const notebookInput = document.querySelector('.hidden-notebook-id-input') ||
                              document.querySelector('#selected_notebook_id');
         
         const allFound = enterBtn && hiddenInput && openNotebookBtn && deleteNotebookBtn && notebookInput;
         
         if (!allFound) {
             console.log('Missing elements - Enter button:', !!enterBtn, 'Hidden input:', !!hiddenInput, 
                        'Open button:', !!openNotebookBtn, 'Delete button:', !!deleteNotebookBtn, 
                        'Notebook input:', !!notebookInput);
             // Retry after a short delay
             setTimeout(verifyElementsExist, 500);
         } else {
             console.log('All required elements found');
        }
    }
    
    // Set up handlers immediately
    setupWorkspaceCardHandlers();
    
    // Verify elements exist
    verifyElementsExist();
    
    // Also set up handlers whenever the DOM changes (for dynamically loaded content)
    const observer = new MutationObserver(function(mutations) {
        setupWorkspaceCardHandlers();
        // Re-hide elements if they appear again
        const enterBtn = document.querySelector('#enter_workspace_btn');
        if (enterBtn && !enterBtn.classList.contains('hidden-workspace-enter-btn')) {
            enterBtn.style.display = 'none';
            enterBtn.classList.add('hidden-workspace-enter-btn');
        }
        
        const hiddenInput = document.querySelector('#selected_workspace_id');
        if (hiddenInput && !hiddenInput.classList.contains('hidden-workspace-id-input')) {
            hiddenInput.style.display = 'none';
            hiddenInput.classList.add('hidden-workspace-id-input');
        }
        
        // Hide notebook operation elements if they appear
        const openNotebookBtn = document.querySelector('#open_notebook_btn');
        if (openNotebookBtn && !openNotebookBtn.classList.contains('hidden-open-notebook-btn')) {
            openNotebookBtn.style.display = 'none';
            openNotebookBtn.classList.add('hidden-open-notebook-btn');
        }
        
        const deleteNotebookBtn = document.querySelector('#delete_notebook_btn');
        if (deleteNotebookBtn && !deleteNotebookBtn.classList.contains('hidden-delete-notebook-btn')) {
            deleteNotebookBtn.style.display = 'none';
            deleteNotebookBtn.classList.add('hidden-delete-notebook-btn');
        }
        
         const notebookInput = document.querySelector('#selected_notebook_id');
         if (notebookInput && !notebookInput.classList.contains('hidden-notebook-id-input')) {
             notebookInput.style.display = 'none';
             notebookInput.classList.add('hidden-notebook-id-input');
         }
    });
    
    observer.observe(document.body, {
        childList: true,
        subtree: true
    });
    
    // Handle modal backdrop click to close and escape key
    function setupModalHandlers() {
        const modalContainer = document.getElementById('credentials_modal_container');
        if (modalContainer) {
            // Handle backdrop click
            modalContainer.addEventListener('click', function(e) {
                // Only close if clicking on the backdrop (not the modal content)
                if (e.target === modalContainer) {
                    const closeBtn = document.getElementById('modal_close_btn');
                    if (closeBtn) {
                        closeBtn.click();
                    }
                }
            });
            
            // Handle escape key
            document.addEventListener('keydown', function(e) {
                if (e.key === 'Escape' && modalContainer.style.visibility !== 'hidden') {
                    const closeBtn = document.getElementById('modal_close_btn');
                    if (closeBtn) {
                        closeBtn.click();
                    }
                }
            });
        }
    }
    
    // Language Globe Button Functionality
    let languageButtonSetup = false;
    function setupLanguageGlobeButton() {
        const globeBtn = document.getElementById('language_toggle');
        const languageModal = document.querySelector('.language-modal');
        const hiddenDropdown = document.getElementById('language_dropdown_hidden');
        
        // Skip if already set up or elements not found
        if (!globeBtn || !languageModal || languageButtonSetup) {
            return;
        }
        
        console.log('Setting up language globe button functionality');
        languageButtonSetup = true;
        
        // Globe button click handler - use capture phase to prevent other handlers
        globeBtn.addEventListener('click', function(e) {
                e.preventDefault();
                e.stopPropagation();
                e.stopImmediatePropagation();
                console.log('Globe button clicked! Showing language modal');
                
                // Show the modal
                languageModal.classList.add('active');
                languageModal.style.display = 'flex';
                
                // Focus first language option for accessibility
                const firstOption = languageModal.querySelector('.language-option-btn');
                if (firstOption) {
                    setTimeout(() => firstOption.focus(), 100);
                }
            });
            
            // Language option buttons click handlers
            const languageOptions = languageModal.querySelectorAll('.language-option-btn');
            languageOptions.forEach(btn => {
                btn.addEventListener('click', function(e) {
                    e.preventDefault();
                    e.stopPropagation();
                    
                    // Extract language code from button ID (e.g., "lang_en" -> "en")
                    const langCode = btn.id.replace('lang_', '');
                    console.log('Language selected:', langCode);
                    
                    // Update hidden dropdown to trigger Gradio language change
                    if (hiddenDropdown) {
                        // Find the correct choice value for the dropdown
                        const dropdownOptions = hiddenDropdown.querySelectorAll('option');
                        for (let option of dropdownOptions) {
                            if (option.value === langCode) {
                                hiddenDropdown.value = langCode;
                                // Trigger change event to notify Gradio
                                const changeEvent = new Event('change', { bubbles: true });
                                hiddenDropdown.dispatchEvent(changeEvent);
                                break;
                            }
                        }
                    }
                    
                    // Hide the modal
                    languageModal.classList.remove('active');
                    languageModal.style.display = 'none';
                });
            });
            
            // Modal backdrop click handler
            languageModal.addEventListener('click', function(e) {
                // Only close if clicking on the backdrop (not the modal content)
                if (e.target === languageModal) {
                    console.log('Modal backdrop clicked, hiding language modal');
                    languageModal.classList.remove('active');
                    languageModal.style.display = 'none';
                }
            });
            
            // Escape key handler for modal
            document.addEventListener('keydown', function(e) {
                if (e.key === 'Escape' && languageModal.classList.contains('active')) {
                    console.log('Escape key pressed, hiding language modal');
                    languageModal.classList.remove('active');
                    languageModal.style.display = 'none';
                }
            });
        }
    }
    
    // Color Picker Functionality
    let currentWorkspaceId = null;
    let selectedColor = null;
    
    window.showColorPicker = function(workspaceId) {
        console.log('Showing color picker for workspace:', workspaceId);
        currentWorkspaceId = workspaceId;
        
        // Search for modal immediately - it should be in DOM now
        const modal = document.querySelector('#color_picker_modal_container') || 
                     document.querySelector('[data-testid="color_picker_modal_container"]') ||
                     document.querySelector('.color-picker-modal-overlay');
        
        console.log('Found modal:', modal);
        if (modal) {
            // Show modal by adding the show class and setting display
            modal.classList.add('show');
            modal.style.display = 'flex';
            modal.style.position = 'fixed';
            modal.style.top = '0';
            modal.style.left = '0';
            modal.style.width = '100vw';
            modal.style.height = '100vh';
            modal.style.background = 'rgba(0, 0, 0, 0.5)';
            modal.style.alignItems = 'center';
            modal.style.justifyContent = 'center';
            modal.style.zIndex = '1000';
            modal.style.backdropFilter = 'blur(4px)';
            console.log('Modal should now be visible');
        } else {
            console.error('Color picker modal not found! Available elements:');
            console.log('IDs:', Array.from(document.querySelectorAll('[id]')).map(el => el.id));
            console.log('Classes with color:', Array.from(document.querySelectorAll('[class*="color"]')).map(el => el.className));
        }
    };
    
    window.selectColor = function(colorName) {
        console.log('Color selected:', colorName);
        selectedColor = colorName;
        
        // Update visual selection
        const colorOptions = document.querySelectorAll('.color-option');
        colorOptions.forEach(option => {
            option.classList.remove('selected');
            if (option.dataset.color === colorName) {
                option.classList.add('selected');
            }
        });
    };
    
    function hideColorPicker() {
        const modal = document.querySelector('#color_picker_modal_container') || 
                     document.querySelector('[data-testid="color_picker_modal_container"]') ||
                     document.querySelector('.color-picker-modal-overlay');
        if (modal) {
            modal.classList.remove('show');
            modal.style.display = 'none';
        }
        
        // Reset selection
        const colorOptions = document.querySelectorAll('.color-option');
        colorOptions.forEach(option => option.classList.remove('selected'));
        
        currentWorkspaceId = null;
        selectedColor = null;
    }
    
    function applyWorkspaceColor() {
        if (currentWorkspaceId && selectedColor) {
            console.log('Applying color', selectedColor, 'to workspace', currentWorkspaceId);
            
            // Find the workspace card and update its color class immediately for UI feedback
            const workspaceCard = document.querySelector(`[data-workspace-id="${currentWorkspaceId}"]`);
            if (workspaceCard) {
                // Remove existing color classes
                const colorClasses = ['analytics', 'marketing', 'sales', 'default', 
                    'color-blue', 'color-green', 'color-purple', 'color-orange', 
                    'color-red', 'color-pink', 'color-indigo', 'color-teal', 
                    'color-yellow', 'color-gray'];
                
                colorClasses.forEach(cls => workspaceCard.classList.remove(cls));
                
                // Add new color class
                workspaceCard.classList.add(`color-${selectedColor}`);
                console.log(`Workspace ${currentWorkspaceId} color updated to ${selectedColor}`);
            }
            
            // Set the values in the hidden input fields
            const workspaceIdInput = document.querySelector('#color_workspace_id_input textarea, #color_workspace_id_input input');
            const colorInput = document.querySelector('#color_value_input textarea, #color_value_input input');
            
            if (workspaceIdInput && colorInput) {
                console.log('Setting input values and triggering API call...');
                workspaceIdInput.value = currentWorkspaceId;
                colorInput.value = selectedColor;
                
                // Trigger change events to update Gradio state
                const triggerEvents = ['input', 'change'];
                triggerEvents.forEach(evtName => {
                    workspaceIdInput.dispatchEvent(new Event(evtName, { bubbles: true }));
                    colorInput.dispatchEvent(new Event(evtName, { bubbles: true }));
                });
                
                // Wait a bit for the state to update, then trigger the button
                setTimeout(() => {
                    const applyColorButton = document.querySelector('#apply_workspace_color_btn');
                    if (applyColorButton) {
                        console.log('Clicking apply color button...');
                        applyColorButton.click();
                    } else {
                        console.log('Apply color button not found');
                    }
                }, 100);
            } else {
                console.log('Input fields not found');
                console.log('Looking for:', '#color_workspace_id_input input', '#color_value_input input');
                console.log('Available inputs:', Array.from(document.querySelectorAll('input')).map(i => i.id || i.parentElement.id));
            }
            
            hideColorPicker();
        }
    }
    
    // Setup color picker event handlers
    function setupColorPicker() {
        // Use multiple selectors to find modal
        const modal = document.querySelector('#color_picker_modal_container') || 
                     document.querySelector('[data-testid="color_picker_modal_container"]') ||
                     document.querySelector('.color-picker-modal-overlay');
        
        if (!modal) {
            console.log('Color picker modal not found during setup, will retry later');
            // Log available elements for debugging
            console.log('Available IDs:', Array.from(document.querySelectorAll('[id]')).map(el => el.id));
            console.log('Available color-related classes:', Array.from(document.querySelectorAll('[class*="color"]')).map(el => el.className));
            return false; // Indicate setup failed
        }
        
        console.log('Color picker modal found during setup:', modal);
        
        // Cancel button
        const cancelBtn = modal.querySelector('.btn-secondary');
        if (cancelBtn) {
            // Remove existing listener to prevent duplicates
            cancelBtn.removeEventListener('click', hideColorPicker);
            cancelBtn.addEventListener('click', hideColorPicker);
            console.log('Cancel button handler set up');
        } else {
            console.log('Cancel button not found in modal');
        }
        
        // Apply button
        const applyBtn = modal.querySelector('.btn-primary');
        if (applyBtn) {
            // Remove existing listener to prevent duplicates
            applyBtn.removeEventListener('click', applyWorkspaceColor);
            applyBtn.addEventListener('click', applyWorkspaceColor);
            console.log('Apply button handler set up');
        } else {
            console.log('Apply button not found in modal');
        }
        
        // Modal backdrop click
        modal.removeEventListener('click', modalBackdropHandler); // Remove existing
        modal.addEventListener('click', modalBackdropHandler);
        
        // Escape key (only set up once globally)
        if (!window.colorPickerEscapeHandlerSet) {
            document.addEventListener('keydown', function(e) {
                if (e.key === 'Escape') {
                    const currentModal = document.querySelector('#color_picker_modal_container.show') || 
                                       document.querySelector('.color-picker-modal-overlay.show');
                    if (currentModal) {
                        hideColorPicker();
                    }
                }
            });
            window.colorPickerEscapeHandlerSet = true;
        }
        
        console.log('Color picker event handlers set up successfully');
        return true; // Indicate setup succeeded
    }
    
    // Separate backdrop handler function to avoid duplicates
    function modalBackdropHandler(e) {
        if (e.target === e.currentTarget) {
            hideColorPicker();
        }
    }
    
    // Setup color picker - try immediately and then retry if needed
    let colorPickerSetupSuccess = setupColorPicker();
    
    // Retry setup after DOM changes, but only if not already successful
    const colorPickerObserver = new MutationObserver(function(mutations) {
        if (!colorPickerSetupSuccess) {
            colorPickerSetupSuccess = setupColorPicker();
        }
    });
    
    colorPickerObserver.observe(document.body, {
        childList: true,
        subtree: true
    });
    
    // Also try again after a short delay in case of timing issues
    setTimeout(() => {
        if (!colorPickerSetupSuccess) {
            console.log('Retrying color picker setup after delay...');
            colorPickerSetupSuccess = setupColorPicker();
        }
    }, 1000);
    
    // Setup language functionality
    setupLanguageGlobeButton();
    
    // Try again after a delay if not successful
    setTimeout(() => {
        if (!languageButtonSetup) {
            setupLanguageGlobeButton();
        }
    }, 1000);
    
    // Set up modal handlers
    setupModalHandlers();
    
    // Re-setup modal handlers when content changes
    const modalObserver = new MutationObserver(function(mutations) {
        setupModalHandlers();
    });
    
    modalObserver.observe(document.body, {
        childList: true,
        subtree: true
    });
}
"""
    )

demo.launch(
    server_name=os.getenv("GRADIO_SERVER_NAME", "0.0.0.0"),
    server_port=int(os.getenv("GRADIO_SERVER_PORT", "7860")),
    ssr_mode=False,
    share=False
)
