"""
User Management System for Jupyter Agent 2
Handles user authentication, workspace management, and session handling
"""
import os
import json
import hashlib
import uuid
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
import secrets

@dataclass
class User:
    """User data model"""
    username: str
    password_hash: str
    created_at: str
    last_login: Optional[str] = None
    is_active: bool = True

@dataclass
class Workspace:
    """Workspace data model"""
    id: str
    name: str
    description: str
    owner: str
    created_at: str
    updated_at: str
    notebooks: List[str] = None
    
    def __post_init__(self):
        if self.notebooks is None:
            self.notebooks = []

@dataclass
class Notebook:
    """Notebook data model"""
    id: str
    name: str
    workspace_id: str
    file_path: str
    created_at: str
    updated_at: str
    last_accessed: Optional[str] = None

@dataclass
class UserCredential:
    """User credential data model for storing API keys and configurations"""
    id: str
    name: str  # User-friendly name for the credential set
    provider: str  # AI provider (openai, anthropic, etc.)
    api_key: str
    base_url: Optional[str] = None
    created_at: str = None
    updated_at: str = None
    is_default: bool = False  # Whether this is the default credential for the provider
    
    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.now().isoformat()
        if self.updated_at is None:
            self.updated_at = datetime.now().isoformat()

class UserManager:
    """Manages users, authentication, and workspaces"""
    
    def __init__(self, data_dir: str = "./user_data"):
        self.data_dir = data_dir
        self.users_file = os.path.join(data_dir, "users.json")
        self.workspaces_file = os.path.join(data_dir, "workspaces.json")
        self.notebooks_file = os.path.join(data_dir, "notebooks.json")
        self.sessions_file = os.path.join(data_dir, "sessions.json")
        self.credentials_file = os.path.join(data_dir, "credentials.json")
        
        # Create data directory if it doesn't exist
        os.makedirs(data_dir, exist_ok=True)
        
        # Initialize data files
        self._init_data_files()
        
        # In-memory session storage
        self.active_sessions: Dict[str, Dict] = {}
        self._load_sessions()
    
    def _init_data_files(self):
        """Initialize JSON data files if they don't exist"""
        for file_path in [self.users_file, self.workspaces_file, self.notebooks_file, self.sessions_file, self.credentials_file]:
            if not os.path.exists(file_path):
                with open(file_path, 'w') as f:
                    json.dump({}, f)
    
    def _load_data(self, file_path: str) -> Dict:
        """Load data from JSON file"""
        try:
            with open(file_path, 'r') as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return {}
    
    def _save_data(self, file_path: str, data: Dict):
        """Save data to JSON file"""
        with open(file_path, 'w') as f:
            json.dump(data, f, indent=2)
    
    def _hash_password(self, password: str) -> str:
        """Hash password using SHA-256"""
        return hashlib.sha256(password.encode()).hexdigest()
    
    def _generate_session_token(self) -> str:
        """Generate secure session token"""
        return secrets.token_urlsafe(32)
    
    def _load_sessions(self):
        """Load active sessions from file"""
        sessions_data = self._load_data(self.sessions_file)
        # Filter out expired sessions
        current_time = datetime.now()
        for token, session_info in sessions_data.items():
            expires_at = datetime.fromisoformat(session_info['expires_at'])
            if expires_at > current_time:
                self.active_sessions[token] = session_info
    
    def _save_sessions(self):
        """Save active sessions to file"""
        self._save_data(self.sessions_file, self.active_sessions)
    
    def create_user(self, username: str, password: str) -> bool:
        """Create a new user"""
        users_data = self._load_data(self.users_file)
        
        if username in users_data:
            return False  # User already exists
        
        user = User(
            username=username,
            password_hash=self._hash_password(password),
            created_at=datetime.now().isoformat()
        )
        
        users_data[username] = asdict(user)
        self._save_data(self.users_file, users_data)
        
        # Create default workspace for new user
        self.create_workspace(username, "Default Workspace", "Your default workspace")
        
        return True
    
    def authenticate_user(self, username: str, password: str) -> Optional[str]:
        """Authenticate user and return session token"""
        users_data = self._load_data(self.users_file)
        
        if username not in users_data:
            return None
        
        user_data = users_data[username]
        if not user_data.get('is_active', True):
            return None
        
        password_hash = self._hash_password(password)
        if user_data['password_hash'] != password_hash:
            return None
        
        # Update last login
        user_data['last_login'] = datetime.now().isoformat()
        users_data[username] = user_data
        self._save_data(self.users_file, users_data)
        
        # Create session
        session_token = self._generate_session_token()
        expires_at = datetime.now() + timedelta(hours=24)  # 24 hour session
        
        self.active_sessions[session_token] = {
            'username': username,
            'created_at': datetime.now().isoformat(),
            'expires_at': expires_at.isoformat(),
            'last_activity': datetime.now().isoformat()
        }
        
        self._save_sessions()
        return session_token
    
    def validate_session(self, session_token: str) -> Optional[str]:
        """Validate session token and return username"""
        if session_token not in self.active_sessions:
            return None
        
        session_info = self.active_sessions[session_token]
        expires_at = datetime.fromisoformat(session_info['expires_at'])
        
        if datetime.now() > expires_at:
            # Session expired
            del self.active_sessions[session_token]
            self._save_sessions()
            return None
        
        # Update last activity
        session_info['last_activity'] = datetime.now().isoformat()
        self._save_sessions()
        
        return session_info['username']
    
    def logout_user(self, session_token: str) -> bool:
        """Logout user by removing session"""
        if session_token in self.active_sessions:
            del self.active_sessions[session_token]
            self._save_sessions()
            return True
        return False
    
    def create_workspace(self, username: str, name: str, description: str = "") -> str:
        """Create a new workspace for user"""
        workspaces_data = self._load_data(self.workspaces_file)
        
        workspace_id = str(uuid.uuid4())
        workspace = Workspace(
            id=workspace_id,
            name=name,
            description=description,
            owner=username,
            created_at=datetime.now().isoformat(),
            updated_at=datetime.now().isoformat()
        )
        
        workspaces_data[workspace_id] = asdict(workspace)
        self._save_data(self.workspaces_file, workspaces_data)
        
        # Create workspace directory
        workspace_dir = os.path.join(self.data_dir, "workspaces", workspace_id)
        os.makedirs(workspace_dir, exist_ok=True)
        
        return workspace_id
    
    def get_user_workspaces(self, username: str) -> List[Dict]:
        """Get all workspaces for a user"""
        workspaces_data = self._load_data(self.workspaces_file)
        user_workspaces = []
        
        for workspace_id, workspace_data in workspaces_data.items():
            if workspace_data['owner'] == username:
                user_workspaces.append(workspace_data)
        
        return sorted(user_workspaces, key=lambda x: x['updated_at'], reverse=True)
    
    def get_workspace(self, workspace_id: str, username: str) -> Optional[Dict]:
        """Get workspace by ID if user owns it"""
        workspaces_data = self._load_data(self.workspaces_file)
        
        if workspace_id not in workspaces_data:
            return None
        
        workspace_data = workspaces_data[workspace_id]
        if workspace_data['owner'] != username:
            return None
        
        return workspace_data
    
    def update_workspace(self, workspace_id: str, username: str, name: str = None, description: str = None) -> bool:
        """Update workspace details"""
        workspaces_data = self._load_data(self.workspaces_file)
        
        if workspace_id not in workspaces_data:
            return False
        
        workspace_data = workspaces_data[workspace_id]
        if workspace_data['owner'] != username:
            return False
        
        if name is not None:
            workspace_data['name'] = name
        if description is not None:
            workspace_data['description'] = description
        
        workspace_data['updated_at'] = datetime.now().isoformat()
        workspaces_data[workspace_id] = workspace_data
        self._save_data(self.workspaces_file, workspaces_data)
        
        return True
    
    def delete_workspace(self, workspace_id: str, username: str) -> bool:
        """Delete workspace and all its notebooks"""
        workspaces_data = self._load_data(self.workspaces_file)
        
        if workspace_id not in workspaces_data:
            return False
        
        workspace_data = workspaces_data[workspace_id]
        if workspace_data['owner'] != username:
            return False
        
        # Delete all notebooks in workspace
        notebooks_data = self._load_data(self.notebooks_file)
        notebooks_to_delete = [nb_id for nb_id, nb_data in notebooks_data.items() 
                              if nb_data['workspace_id'] == workspace_id]
        
        for nb_id in notebooks_to_delete:
            del notebooks_data[nb_id]
        
        self._save_data(self.notebooks_file, notebooks_data)
        
        # Delete workspace
        del workspaces_data[workspace_id]
        self._save_data(self.workspaces_file, workspaces_data)
        
        return True
    
    def create_notebook(self, workspace_id: str, username: str, name: str) -> Optional[str]:
        """Create a new notebook in workspace"""
        # Verify workspace ownership
        workspace = self.get_workspace(workspace_id, username)
        if not workspace:
            return None
        
        notebooks_data = self._load_data(self.notebooks_file)
        
        notebook_id = str(uuid.uuid4())
        file_path = f"workspaces/{workspace_id}/{notebook_id}.ipynb"
        
        notebook = Notebook(
            id=notebook_id,
            name=name,
            workspace_id=workspace_id,
            file_path=file_path,
            created_at=datetime.now().isoformat(),
            updated_at=datetime.now().isoformat()
        )
        
        notebooks_data[notebook_id] = asdict(notebook)
        self._save_data(self.notebooks_file, notebooks_data)
        
        # Update workspace
        workspaces_data = self._load_data(self.workspaces_file)
        workspaces_data[workspace_id]['notebooks'].append(notebook_id)
        workspaces_data[workspace_id]['updated_at'] = datetime.now().isoformat()
        self._save_data(self.workspaces_file, workspaces_data)
        
        return notebook_id
    
    def get_workspace_notebooks(self, workspace_id: str, username: str) -> List[Dict]:
        """Get all notebooks in a workspace"""
        # Verify workspace ownership
        workspace = self.get_workspace(workspace_id, username)
        if not workspace:
            return []
        
        notebooks_data = self._load_data(self.notebooks_file)
        workspace_notebooks = []
        
        for notebook_id in workspace.get('notebooks', []):
            if notebook_id in notebooks_data:
                workspace_notebooks.append(notebooks_data[notebook_id])
        
        return sorted(workspace_notebooks, key=lambda x: x['updated_at'], reverse=True)
    
    def delete_notebook(self, notebook_id: str, workspace_id: str, username: str) -> bool:
        """Delete a notebook from workspace"""
        # Verify workspace ownership
        workspace = self.get_workspace(workspace_id, username)
        if not workspace:
            return False
        
        notebooks_data = self._load_data(self.notebooks_file)
        
        # Check if notebook exists and belongs to the workspace
        if notebook_id not in notebooks_data:
            return False
        
        notebook_data = notebooks_data[notebook_id]
        if notebook_data['workspace_id'] != workspace_id:
            return False
        
        # Remove notebook from notebooks data
        del notebooks_data[notebook_id]
        self._save_data(self.notebooks_file, notebooks_data)
        
        # Remove notebook from workspace
        workspaces_data = self._load_data(self.workspaces_file)
        if workspace_id in workspaces_data:
            workspace_notebooks = workspaces_data[workspace_id].get('notebooks', [])
            if notebook_id in workspace_notebooks:
                workspace_notebooks.remove(notebook_id)
                workspaces_data[workspace_id]['updated_at'] = datetime.now().isoformat()
                self._save_data(self.workspaces_file, workspaces_data)
        
        return True
    
    # Credential Management Methods
    def create_user_credential(self, username: str, name: str, provider: str, api_key: str, base_url: Optional[str] = None, is_default: bool = False) -> Optional[str]:
        """Create a new credential for a user"""
        credentials_data = self._load_data(self.credentials_file)
        
        # Create user credentials section if it doesn't exist
        if username not in credentials_data:
            credentials_data[username] = {}
        
        credential_id = str(uuid.uuid4())
        credential = UserCredential(
            id=credential_id,
            name=name,
            provider=provider,
            api_key=api_key,
            base_url=base_url,
            is_default=is_default
        )
        
        # If this is set as default, unset other defaults for the same provider
        if is_default:
            for cred_id, cred_data in credentials_data[username].items():
                if cred_data['provider'] == provider:
                    cred_data['is_default'] = False
        
        credentials_data[username][credential_id] = asdict(credential)
        self._save_data(self.credentials_file, credentials_data)
        
        return credential_id
    
    def get_user_credentials(self, username: str, provider: Optional[str] = None) -> List[Dict]:
        """Get all credentials for a user, optionally filtered by provider"""
        credentials_data = self._load_data(self.credentials_file)
        
        if username not in credentials_data:
            return []
        
        user_credentials = list(credentials_data[username].values())
        
        if provider:
            user_credentials = [cred for cred in user_credentials if cred['provider'] == provider]
        
        return sorted(user_credentials, key=lambda x: x['created_at'], reverse=True)
    
    def get_default_credential(self, username: str, provider: str) -> Optional[Dict]:
        """Get the default credential for a user and provider"""
        credentials = self.get_user_credentials(username, provider)
        
        for cred in credentials:
            if cred.get('is_default', False):
                return cred
        
        # If no default is set, return the first credential
        return credentials[0] if credentials else None
    
    def update_user_credential(self, username: str, credential_id: str, name: Optional[str] = None, api_key: Optional[str] = None, base_url: Optional[str] = None, is_default: Optional[bool] = None) -> bool:
        """Update a user credential"""
        credentials_data = self._load_data(self.credentials_file)
        
        if username not in credentials_data or credential_id not in credentials_data[username]:
            return False
        
        credential = credentials_data[username][credential_id]
        
        if name is not None:
            credential['name'] = name
        if api_key is not None:
            credential['api_key'] = api_key
        if base_url is not None:
            credential['base_url'] = base_url
        if is_default is not None:
            # If setting as default, unset other defaults for the same provider
            if is_default:
                for cred_id, cred_data in credentials_data[username].items():
                    if cred_data['provider'] == credential['provider'] and cred_id != credential_id:
                        cred_data['is_default'] = False
            credential['is_default'] = is_default
        
        credential['updated_at'] = datetime.now().isoformat()
        self._save_data(self.credentials_file, credentials_data)
        
        return True
    
    def delete_user_credential(self, username: str, credential_id: str) -> bool:
        """Delete a user credential"""
        credentials_data = self._load_data(self.credentials_file)
        
        if username not in credentials_data or credential_id not in credentials_data[username]:
            return False
        
        del credentials_data[username][credential_id]
        self._save_data(self.credentials_file, credentials_data)
        
        return True
    
    def get_user_credential_by_id(self, username: str, credential_id: str) -> Optional[Dict]:
        """Get a specific credential by ID"""
        credentials_data = self._load_data(self.credentials_file)
        
        if username not in credentials_data or credential_id not in credentials_data[username]:
            return None
        
        return credentials_data[username][credential_id]

# Global user manager instance
user_manager = UserManager()