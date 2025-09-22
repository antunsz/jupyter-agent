import os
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
from user_manager import user_manager

if not get_space():
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except (ImportError, ModuleNotFoundError):
        pass

from utils import (
    run_interactive_notebook,
)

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
    
    workspace_id = user_manager.create_workspace(username, workspace_name, workspace_description)
    workspaces = user_manager.get_user_workspaces(username)
    
    return f"Workspace '{workspace_name}' created successfully!", format_workspaces_for_cards(workspaces), []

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
        notebook_count = len(ws.get('notebooks', []))
        formatted.append({
            'id': ws['id'],
            'name': ws['name'],
            'description': ws['description'],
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
    
    notebooks = user_manager.get_workspace_notebooks(workspace_id, username)
    notebooks_html = generate_notebooks_html(notebooks)
    
    return (
        f"Entered workspace: **{workspace['name']}**",
        notebooks_html,
        workspace['name'],
        workspace_id
    )

def create_notebook_in_workspace(session_token, workspace_id, notebook_name):
    """Create a new notebook in the current workspace"""
    is_valid, username = validate_session(session_token)
    if not is_valid:
        return "Session expired. Please login again.", ""
    
    if not notebook_name:
        return "Please enter a notebook name.", ""
    
    notebook_id = user_manager.create_notebook(workspace_id, username, notebook_name)
    if notebook_id:
        notebooks = user_manager.get_workspace_notebooks(workspace_id, username)
        notebooks_html = generate_notebooks_html(notebooks)
        return f"Notebook '{notebook_name}' created successfully!", notebooks_html
    else:
        return "Failed to create notebook. Please check workspace access.", ""

def delete_notebook(session_token, workspace_id, notebook_id):
    """Delete a notebook from workspace"""
    is_valid, username = validate_session(session_token)
    if not is_valid:
        return "Session expired. Please login again.", ""
    
    if user_manager.delete_notebook(notebook_id, workspace_id, username):
        notebooks = user_manager.get_workspace_notebooks(workspace_id, username)
        notebooks_html = generate_notebooks_html(notebooks)
        return "Notebook deleted successfully!", notebooks_html
    else:
        return "Failed to delete notebook.", ""

def open_notebook(session_token, workspace_id, notebook_id):
    """Open a notebook by navigating to AI Agent page"""
    is_valid, username = validate_session(session_token)
    if not is_valid:
        return "Session expired. Please login again.", gr.update(visible=True), gr.update(visible=False), gr.update(visible=False), "", "", ""
    
    # Get notebook details for context
    notebooks_data = user_manager._load_data(user_manager.notebooks_file)
    if notebook_id in notebooks_data:
        notebook = notebooks_data[notebook_id]
        notebook_name = notebook['name']
        created_date = notebook['created_at'][:10] if notebook.get('created_at') else 'Unknown'
        updated_date = notebook['updated_at'][:10] if notebook.get('updated_at') else 'Unknown'
        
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
        
        # Create a contextual prompt for the AI
        contextual_prompt = f"I'm working on a notebook called '{notebook_name}'. Please help me with data analysis, visualization, and code execution for this project."
        
        message = f"✅ Opened notebook: **{notebook_name}**"
        
        # Return navigation updates: hide dashboard, hide workspace_detail, show ai_agent_page
        return message, gr.update(visible=False), gr.update(visible=False), gr.update(visible=True), notebook_context, contextual_prompt, notebook_name
    else:
        return "Notebook not found.", gr.update(visible=True), gr.update(visible=True), gr.update(visible=False), "", "", ""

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
    if workspace and user_manager.delete_workspace(workspace_id, username):
        updated_workspaces = user_manager.get_user_workspaces(username)
        return f"Workspace '{workspace['name']}' deleted successfully!", format_workspaces_for_cards(updated_workspaces)
    else:
        return "Failed to delete workspace.", []

def generate_notebooks_html(notebooks):
    """Generate HTML for notebook list display"""
    if not notebooks:
        return '''
        <div style="text-align: center; padding: 40px; color: #666;">
            <div style="font-size: 48px; margin-bottom: 16px;">📝</div>
            <h3>No notebooks yet</h3>
            <p>Create your first notebook to get started!</p>
        </div>
        '''
    
    notebooks_html = '<div style="display: flex; flex-direction: column; gap: 12px;">'
    
    for notebook in notebooks:
        # Format the date
        created_date = notebook['created_at'][:10] if notebook.get('created_at') else 'Unknown'
        updated_date = notebook['updated_at'][:10] if notebook.get('updated_at') else 'Unknown'
        
        notebooks_html += f'''
        <div class="notebook-item" style="background: white; border: 1px solid #e1e5e9; border-radius: 12px; padding: 16px; transition: all 0.2s ease;">
            <div style="display: flex; justify-content: space-between; align-items: center;">
                <div>
                    <h4 style="margin: 0 0 8px 0; color: #333; font-size: 16px;">📓 {notebook['name']}</h4>
                    <div style="font-size: 12px; color: #666;">
                        <span>Created: {created_date}</span> • 
                        <span>Updated: {updated_date}</span>
                    </div>
                </div>
                <div style="display: flex; gap: 8px;">
                    <button class="notebook-btn open-btn" data-notebook-id="{notebook['id']}" data-action="open" style="background: #667eea; color: white; border: none; padding: 6px 12px; border-radius: 6px; font-size: 12px; cursor: pointer;">
                        Open
                    </button>
                    <button class="notebook-btn delete-btn" data-notebook-id="{notebook['id']}" data-action="delete" style="background: #dc3545; color: white; border: none; padding: 6px 12px; border-radius: 6px; font-size: 12px; cursor: pointer;">
                        Delete
                    </button>
                </div>
            </div>
        </div>
        '''
    
    notebooks_html += '</div>'
    return notebooks_html
DEFAULT_MAX_TOKENS = 512
SANDBOXES = {}
SANDBOX_TIMEOUT = 300
TMP_DIR = './tmp/'
init_notebook = JupyterNotebook()

if not os.path.exists(TMP_DIR):
    os.makedirs(TMP_DIR)

with open(TMP_DIR+"jupyter-agent.ipynb", 'w', encoding='utf-8') as f:
    json.dump(JupyterNotebook().data, f, indent=2)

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
        
        # Get session info to load user credential
        session_token = request.session_hash  # Gradio session
        # We need to get the actual user session token from somewhere...
        # For now, let's try to load credential if provided
        
        if credential_id:
            # Try to find credential by ID (we'll need to iterate through users)
            # This is a simplified approach - in production you'd want better user session management
            credential = None
            try:
                # Load all credentials and find the one with matching ID
                credentials_data = user_manager._load_data(user_manager.credentials_file)
                for username, user_creds in credentials_data.items():
                    if credential_id in user_creds:
                        credential = user_creds[credential_id]
                        break
                
                if credential:
                    # Set API key and base URL from credential
                    config_manager.set_api_key(provider, credential['api_key'])
                    if credential.get('base_url'):
                        config_manager.set_base_url(provider, credential['base_url'])
            except Exception as e:
                print(f"Error loading credential: {e}")
        
        # Set current provider and model
        config_manager.set_current_provider(provider, model_selection)
        
    except Exception as e:
        error_msg = f"Configuration error: {str(e)}"
        yield init_notebook.render(), message_history, TMP_DIR+"jupyter-agent.ipynb", error_msg
        return

    if request.session_hash not in SANDBOXES:
        SANDBOXES[request.session_hash] = create_sandbox()
    sbx = SANDBOXES[request.session_hash]

    save_dir = os.path.join(TMP_DIR, request.session_hash)
    os.makedirs(save_dir, exist_ok=True)
    save_dir = os.path.join(save_dir, 'jupyter-agent.ipynb')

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
                print(f"uploading {filepath}...")
                sbx.files.write(filpath.name, file)
                filenames.append(filpath.name)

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
#component-0 {
    height: 100vh;
    overflow-y: auto;
    padding: 20px;
}

.gradio-container {
    height: 100vh !important;
}

.contain {
    height: 100vh !important;
}

/* Workspace Cards Styling */
.workspace-card {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    border-radius: 16px;
    padding: 24px;
    margin: 12px;
    color: white;
    box-shadow: 0 8px 32px rgba(0, 0, 0, 0.1);
    transition: all 0.3s ease;
    cursor: pointer;
    position: relative;
    overflow: hidden;
}

.workspace-card:hover {
    transform: translateY(-4px);
    box-shadow: 0 12px 40px rgba(0, 0, 0, 0.15);
}

.workspace-card.analytics {
    background: linear-gradient(135deg, #4facfe 0%, #00f2fe 100%);
}

.workspace-card.marketing {
    background: linear-gradient(135deg, #43e97b 0%, #38f9d7 100%);
}

.workspace-card.sales {
    background: linear-gradient(135deg, #fa709a 0%, #fee140 100%);
}

.workspace-card.default {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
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
    grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
    gap: 20px;
    padding: 20px 0;
}

.create-workspace-card {
    background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%);
    border: 2px dashed rgba(255, 255, 255, 0.3);
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    min-height: 200px;
    text-align: center;
}

.create-workspace-card:hover {
    border-color: rgba(255, 255, 255, 0.6);
}

.workspace-header {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    color: white;
    padding: 24px;
    border-radius: 16px;
    margin-bottom: 24px;
}

.workspace-header h2 {
    margin: 0;
    font-size: 28px;
    font-weight: 600;
}

.workspace-header p {
    margin: 8px 0 0 0;
    opacity: 0.9;
    font-size: 16px;
}

.notebook-item {
    background: white;
    border: 1px solid #e1e5e9;
    border-radius: 12px;
    padding: 16px;
    margin: 8px 0;
    transition: all 0.2s ease;
}

.notebook-item:hover {
    border-color: #667eea;
    box-shadow: 0 4px 12px rgba(102, 126, 234, 0.1);
}

.back-button {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    color: white;
    border: none;
    padding: 12px 24px;
    border-radius: 8px;
    font-weight: 500;
    cursor: pointer;
    transition: all 0.2s ease;
}

.back-button:hover {
    transform: translateY(-2px);
    box-shadow: 0 4px 12px rgba(102, 126, 234, 0.3);
}

/* Notebook Context Display */
#current_notebook_display {
    margin-bottom: 16px;
}

.notebook-context-card {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    color: white;
    padding: 16px;
    border-radius: 12px;
    margin-bottom: 16px;
    box-shadow: 0 4px 12px rgba(102, 126, 234, 0.15);
}

.notebook-context-header {
    display: flex;
    align-items: center;
    gap: 12px;
    margin-bottom: 8px;
}

.notebook-context-icon {
    font-size: 24px;
}

.notebook-context-title {
    margin: 0;
    font-size: 18px;
    font-weight: 600;
}

.notebook-context-meta {
    font-size: 12px;
    opacity: 0.9;
}

.notebook-context-description {
    font-size: 13px;
    opacity: 0.8;
    margin-top: 8px;
}

/* Modal Styling */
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
}

#credentials_modal_content {
    background: white !important;
    border-radius: 16px !important;
    max-width: 600px !important;
    width: 90vw !important;
    max-height: 80vh !important;
    overflow-y: auto !important;
    padding: 24px !important;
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
    top: 16px !important;
    right: 16px !important;
    background: #dc3545 !important;
    color: white !important;
    border: none !important;
    border-radius: 50% !important;
    width: 32px !important;
    height: 32px !important;
    font-size: 16px !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    cursor: pointer !important;
    z-index: 10000 !important;
}

#modal_close_btn:hover {
    background: #c82333 !important;
    transform: scale(1.1) !important;
}

/* Ensure modal content is responsive */
@media (max-width: 768px) {
    #credentials_modal_content {
        width: 95vw !important;
        padding: 16px !important;
        max-height: 90vh !important;
    }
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
    
    with gr.Column(visible=True) as login_page:
        gr.Markdown("# 🔐 Jupyter Agent 2 - Login")
        
        with gr.Row():
            with gr.Column(scale=1):
                pass  # Empty column for centering
            
            with gr.Column(scale=2):
                with gr.Tabs() as auth_tabs:
                    with gr.Tab("Login"):
                        gr.Markdown("### Welcome back! Please sign in to your account.")
                        login_username = gr.Textbox(label="Username", placeholder="Enter your username")
                        login_password = gr.Textbox(label="Password", type="password", placeholder="Enter your password")
                        login_btn = gr.Button("Sign In", variant="primary", size="lg")
                        login_message = gr.Markdown("")
                    
                    with gr.Tab("Register"):
                        gr.Markdown("### Create a new account to get started.")
                        reg_username = gr.Textbox(label="Username", placeholder="Choose a username")
                        reg_password = gr.Textbox(label="Password", type="password", placeholder="Choose a password (min 6 characters)")
                        reg_confirm_password = gr.Textbox(label="Confirm Password", type="password", placeholder="Confirm your password")
                        register_btn = gr.Button("Create Account", variant="secondary", size="lg")
                        register_message = gr.Markdown("")
            
            with gr.Column(scale=1):
                pass  # Empty column for centering
    
    with gr.Column(visible=False) as main_app:
        # Header with user info and logout
        with gr.Row():
            with gr.Column(scale=3):
                gr.Markdown("# 🚀 Jupyter Agent 2 - Dashboard")
            with gr.Column(scale=1):
                with gr.Row():
                    user_display = gr.Markdown("Welcome!")
                    logout_btn = gr.Button("Logout", size="sm", variant="secondary")
        
        # Single Content Container - No tabs!
        with gr.Column() as content_container:
            # Page state to track current view
            page_state = gr.State("dashboard")
            
            # Dashboard View
        with gr.Column(visible=True) as workspace_dashboard:
            with gr.Row():
                gr.HTML("""
                <div class="workspace-header">
                    <h2>🌟 Good morning</h2>
                    <p>Find and share actionable insights to make data-driven decisions</p>
                </div>
                """)
            
            gr.Markdown("### 📊 Your Workspaces")
            
            # Workspace Cards Container
            workspace_cards = gr.HTML("")
            
            with gr.Row():
                with gr.Column(scale=2):
                    workspace_message = gr.Markdown("")
                with gr.Column(scale=1):
                    with gr.Row():
                        refresh_workspaces_btn = gr.Button("🔄 Refresh", size="sm")
                        create_new_workspace_btn = gr.Button("➕ New Workspace", variant="primary", size="sm")
        
        # Workspace Detail View
        with gr.Column(visible=False) as workspace_detail:
            with gr.Row():
                back_to_dashboard_btn = gr.Button("← Back to Dashboard", size="sm")
                workspace_detail_title = gr.Markdown("## Workspace Details")
            
                # Notebooks Section
                with gr.Group():
                    gr.Markdown("### 📓 Notebooks in this workspace")
                    with gr.Row():
                        with gr.Column(scale=2):
                            notebooks_list = gr.HTML("")
                        
                        with gr.Column(scale=1):
                            gr.Markdown("### Create New Notebook")
                            new_notebook_name = gr.Textbox(
                                label="Notebook Name", 
                                placeholder="My Analysis Notebook"
                            )
                            create_notebook_btn = gr.Button("📝 Create Notebook", variant="primary")
                            notebook_message = gr.Markdown("")
                
                
        # AI Agent Page (peer level with workspace_detail)
        with gr.Column(visible=False) as ai_agent_page:
            with gr.Row():
                back_to_notebooks_btn = gr.Button("← Back to Notebooks", size="sm")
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
                    model_dropdown = gr.Dropdown(
                        choices=["gpt-4o-mini"],
                        value="gpt-4o-mini",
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
                    manage_credentials_btn = gr.Button("⚙️ Manage Credentials", variant="secondary", size="sm")
                
            
            with gr.Group():
                gr.Markdown("#### Chat Interface")
                user_input = gr.Textbox(
                    value="Solve the Lotka-Volterra equation and plot the results.",
                    label="Agent task",
                    lines=3
                )
                files = gr.File(label="Upload files", file_count="multiple")
                
                with gr.Row():
                    generate_btn = gr.Button("🚀 Generate", variant="primary")
                    clear_btn = gr.Button("🗑️ Clear")
            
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
                        cancel_cred_btn = gr.Button("Cancel", variant="secondary")
                        save_cred_btn = gr.Button("Save Credential", variant="primary")
                    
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
                cancel_create_btn = gr.Button("Cancel", variant="secondary")
                confirm_create_btn = gr.Button("Create Workspace", variant="primary")
            
            create_workspace_message = gr.Markdown("")
        
        # Hidden elements for operations (rendered but visually hidden via JS)
        with gr.Row(visible=True):
            enter_workspace_btn = gr.Button("Enter Workspace", visible=True, elem_id="enter_workspace_btn")
            selected_workspace_id = gr.Textbox("", visible=True, elem_id="selected_workspace_id")
            open_notebook_btn = gr.Button("Open Notebook", visible=True, elem_id="open_notebook_btn")
            delete_notebook_btn = gr.Button("Delete Notebook", visible=True, elem_id="delete_notebook_btn")
            selected_notebook_id = gr.Textbox("", visible=True, elem_id="selected_notebook_id")
        
        gr.Markdown("""
        <p style="text-align: center; margin-top: 20px;">
             <img style="max-height:100px; max-width:100%; height:auto;"src="https://huggingface.co/spaces/lvwerra/jupyter-agent-2/resolve/main/powered-by.png" alt="Powered by" />
        </p>""")
    
    # Helper function to generate workspace cards HTML
    def generate_workspace_cards_html(workspaces):
        if not workspaces:
            return '''
            <div class="workspace-grid">
                <div class="workspace-card create-workspace-card" data-action="create">
                    <div style="font-size: 48px; margin-bottom: 16px;">➕</div>
                    <h3>Create Your First Workspace</h3>
                    <p>Get started by creating a workspace for your projects</p>
                </div>
            </div>
            '''
        
        cards_html = '<div class="workspace-grid">'
        
        # Add create new workspace card
        cards_html += '''
        <div class="workspace-card create-workspace-card" data-action="create">
            <div style="font-size: 48px; margin-bottom: 16px;">➕</div>
            <h3>New Workspace</h3>
            <p>Create a new workspace</p>
        </div>
        '''
        
        # Add existing workspace cards
        for i, ws in enumerate(workspaces):
            # Determine card style based on workspace name
            card_class = "default"
            icon = "📊"
            
            if "analytic" in ws['name'].lower() or "data" in ws['name'].lower():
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
        message, workspaces, _ = create_workspace(token, name, description)
        cards_html = generate_workspace_cards_html(workspaces)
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
    
    # Function to clear notebook context when switching tabs or workspaces
    def clear_notebook_context():
        return (
            "",                       # Clear current_notebook_display content
            gr.update(visible=False), # Hide ai_agent_page
            "",                       # Clear user_input
            "",                       # Clear current_notebook_id
            ""                        # Clear current_notebook_name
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
    create_notebook_btn.click(
        fn=create_notebook_in_workspace,
        inputs=[session_token, current_workspace_id, new_notebook_name],
        outputs=[notebook_message, notebooks_list]
    )
    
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

    def update_model_suggestions(provider):
        """Update model dropdown based on selected provider"""
        if provider in [p.value for p in AIProvider]:
            provider_enum = AIProvider(provider)
            # Get dynamic models from configuration manager
            try:
                models = config_manager.get_all_models_for_provider(provider_enum)
                if models:
                    return gr.update(choices=models, value=models[0])
            except Exception as e:
                print(f"Error loading models: {e}")
                # Fall back to static models
                models = PROVIDER_CONFIGS[provider_enum].models
                if models:
                    return gr.update(choices=models, value=models[0])
        return gr.update(choices=[], value=None)
    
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
                    choices = [(f"{cred['name']} {'(Default)' if cred.get('is_default') else ''}", cred['id']) for cred in credentials]
                    # Auto-select default credential if available
                    default_cred = user_manager.get_default_credential(username, provider_enum.value)
                    default_value = default_cred['id'] if default_cred else (credentials[0]['id'] if credentials else None)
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
                
                # Clear form fields
                return message, credentials_html, "", AIProvider.OPENAI.value, "", "", False
            else:
                return "❌ Failed to save credential.", "", "", "", "", False, ""
        except Exception as e:
            return f"❌ Error saving credential: {str(e)}", "", "", "", "", False, ""
    
    def refresh_credential_select_after_save(session_token, current_provider):
        """Refresh the credential select dropdown after saving"""
        return load_user_credentials_for_provider(session_token, current_provider)
    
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
                provider_name = cred['provider'].title()
                is_default = cred.get('is_default', False)
                default_badge = '<span style="background: #28a745; color: white; padding: 2px 6px; border-radius: 3px; font-size: 10px; margin-left: 8px;">DEFAULT</span>' if is_default else ''
                
                masked_key = f"{cred['api_key'][:8]}..." if len(cred['api_key']) > 8 else "***"
                
                html += f'''
                <div class="credential-item" style="background: white; border: 1px solid #e1e5e9; border-radius: 12px; padding: 16px;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <div>
                            <h4 style="margin: 0 0 8px 0; color: #333; font-size: 16px;">🔑 {cred['name']}{default_badge}</h4>
                            <div style="font-size: 12px; color: #666;">
                                <span>Provider: {provider_name}</span> • 
                                <span>Key: {masked_key}</span> • 
                                <span>Created: {cred['created_at'][:10]}</span>
                            </div>
                        </div>
                        <div style="display: flex; gap: 8px;">
                            <button class="cred-btn edit-btn" data-cred-id="{cred['id']}" style="background: #6c757d; color: white; border: none; padding: 6px 12px; border-radius: 6px; font-size: 12px; cursor: pointer;">
                                Edit
                            </button>
                            <button class="cred-btn delete-btn" data-cred-id="{cred['id']}" style="background: #dc3545; color: white; border: none; padding: 6px 12px; border-radius: 6px; font-size: 12px; cursor: pointer;">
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
        inputs=[provider_dropdown],
        outputs=[model_dropdown]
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
        
        // Add event listener for workspace card clicks
        document.addEventListener('click', handleWorkspaceCardClick);
         
         // Add event listener for notebook button clicks
         document.addEventListener('click', handleNotebookButtonClick);
    }
    
    function handleWorkspaceCardClick(event) {
        console.log('Workspace card clicked!', event.target);
        
        // Ignore clicks on hidden buttons and notebook buttons to prevent conflicts
        if (event.target.classList.contains('hidden-workspace-enter-btn') || 
            event.target.id === 'enter_workspace_btn' ||
            event.target.classList.contains('notebook-btn') ||
            event.target.classList.contains('open-btn') ||
            event.target.classList.contains('delete-btn')) {
            console.log('Ignoring click on button');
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
        // Check if clicked on a notebook button
        if (!event.target.classList.contains('notebook-btn')) {
            return;
        }
        
        event.stopPropagation(); // Reativado
        event.preventDefault();  // Reativado
        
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

demo.launch(ssr_mode=False)
