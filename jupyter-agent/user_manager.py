"""
User Management System for Jupyter Agent 2 - PostgreSQL Version
Handles user authentication, workspace management, and session handling using PostgreSQL
"""
import os
import uuid
import hashlib
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Union
from dataclasses import dataclass
import secrets

# Import database components
from database import get_db_manager, DatabaseManager
from models import User as UserModel, Workspace as WorkspaceModel, Notebook as NotebookModel, UserCredential as UserCredentialModel
from sqlalchemy import text

logger = logging.getLogger(__name__)


@dataclass
class User:
    """User data model for compatibility with existing code"""
    username: str
    password_hash: str
    created_at: str
    last_login: Optional[str] = None
    is_active: bool = True


@dataclass
class Workspace:
    """Workspace data model for compatibility with existing code"""
    id: str
    name: str
    description: str
    owner: str
    created_at: str
    updated_at: str
    color: Optional[str] = 'default'
    notebooks: List[str] = None
    
    def __post_init__(self):
        if self.notebooks is None:
            self.notebooks = []
        if self.color is None:
            self.color = 'default'


@dataclass
class Notebook:
    """Notebook data model for compatibility with existing code"""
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
    name: str
    provider: str
    api_key: str
    base_url: Optional[str] = None
    created_at: str = None
    updated_at: str = None
    is_default: bool = False
    
    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.now().isoformat()
        if self.updated_at is None:
            self.updated_at = datetime.now().isoformat()


class UserManager:
    """
    User manager that uses PostgreSQL database instead of JSON files
    Maintains compatibility with existing code while using database backend
    """
    
    def __init__(self, data_dir: str = "./user_data", database_url: str = None):
        """Initialize user manager with database backend"""
        self.data_dir = data_dir  # Kept for compatibility, but not used
        
        # Initialize database manager
        if database_url:
            self.db_manager = DatabaseManager(database_url)
        else:
            self.db_manager = get_db_manager()
        
        # In-memory session storage for faster access (optional optimization)
        self.active_sessions: Dict[str, Dict] = {}
        
        # Create data directory for file storage compatibility
        os.makedirs(data_dir, exist_ok=True)
        
        logger.info("UserManager initialized with PostgreSQL backend")
    
    def _model_to_dataclass(self, model_instance, target_class, session=None):
        """Convert SQLAlchemy model to dataclass for compatibility"""
        if model_instance is None:
            return None
        
        # Extract data from model - use getattr with default to handle detached instances
        data = {}
        for field in target_class.__dataclass_fields__:
            if hasattr(model_instance, field):
                try:
                    value = getattr(model_instance, field)
                    # Convert datetime objects to ISO strings
                    if isinstance(value, datetime):
                        value = value.isoformat()
                    # Convert UUID to string
                    elif isinstance(value, uuid.UUID):
                        value = str(value)
                    data[field] = value
                except Exception as e:
                    # Handle detached instance attributes
                    logger.warning(f"Could not access attribute {field} on detached instance: {e}")
                    # Use fallback values for common fields
                    if field == 'notebooks':
                        data[field] = []
                    elif field in ['created_at', 'updated_at']:
                        data[field] = datetime.now().isoformat()
                    else:
                        data[field] = None
        
        # Handle special cases for Workspace
        if target_class == Workspace:
            # Convert owner_id to owner (username) - handle safely with multiple fallbacks
            owner_username = None
            try:
                # First try owner_username attribute
                owner_username = getattr(model_instance, 'owner_username', None)
            except Exception:
                pass
            
            if not owner_username:
                try:
                    # Try owner relationship if available
                    owner = getattr(model_instance, 'owner', None)
                    if owner:
                        owner_username = getattr(owner, 'username', None)
                except Exception:
                    pass
            
            # Set owner with fallback
            data['owner'] = owner_username or 'unknown'
            
            # Get notebook IDs for this workspace using a fresh query to avoid session binding issues
            try:
                model_id = getattr(model_instance, 'id', None)
                if model_id:
                    notebook_models = self.db_manager.get_workspace_notebooks(str(model_id))
                    data['notebooks'] = [str(nb.id) for nb in notebook_models]
                else:
                    data['notebooks'] = []
            except Exception as e:
                logger.warning(f"Could not load notebooks for workspace: {e}")
                data['notebooks'] = []
        
        return target_class(**data)
    
    # User management methods
    def create_user(self, username: str, password: str) -> bool:
        """Create a new user"""
        try:
            self.db_manager.create_user(username, password)
            logger.info(f"Created user: {username}")
            return True
        except Exception as e:
            logger.error(f"Failed to create user {username}: {e}")
            return False
    
    def authenticate_user(self, username: str, password: str) -> Optional[str]:
        """Authenticate user with username and password and return session token"""
        try:
            user = self.db_manager.authenticate_user(username, password)
            if user is not None:
                # Create a new session for the authenticated user
                session_token = self.db_manager.create_session(username)
                
                # Store session in cache for quick access
                self.active_sessions[session_token] = {
                    'username': username,
                    'user_id': str(user.id),
                    'login_time': datetime.now().isoformat(),
                    'expires_at': (datetime.now() + timedelta(hours=24)).isoformat()
                }
                
                logger.info(f"User {username} authenticated successfully with session {session_token[:16]}...")
                return session_token
            else:
                return None
        except Exception as e:
            logger.error(f"Authentication error for {username}: {e}")
            return None
    
    def get_user(self, username: str) -> Optional[User]:
        """Get user by username"""
        try:
            user_model = self.db_manager.get_user_by_username(username)
            return self._model_to_dataclass(user_model, User)
        except Exception as e:
            logger.error(f"Error getting user {username}: {e}")
            return None
    
    def user_exists(self, username: str) -> bool:
        """Check if user exists"""
        return self.get_user(username) is not None
    
    # Session management methods
    def create_session(self, username: str, expires_hours: int = 24) -> Optional[str]:
        """Create a new session for user"""
        try:
            session_token = self.db_manager.create_session(username, expires_hours)
            
            # Cache in memory for faster access
            self.active_sessions[session_token] = {
                'username': username,
                'created_at': datetime.now().isoformat(),
                'expires_at': (datetime.now() + timedelta(hours=expires_hours)).isoformat()
            }
            
            return session_token
        except Exception as e:
            logger.error(f"Failed to create session for {username}: {e}")
            return None
    
    def validate_session(self, session_token: str) -> Optional[str]:
        """Validate session token and return username"""
        try:
            # First check memory cache
            if session_token in self.active_sessions:
                expires_at = datetime.fromisoformat(self.active_sessions[session_token]['expires_at'])
                if expires_at > datetime.now():
                    # Update activity
                    self.db_manager.update_session_activity(session_token)
                    return self.active_sessions[session_token]['username']
                else:
                    # Remove expired session from cache
                    del self.active_sessions[session_token]
            
            # Check database
            session_model = self.db_manager.get_session(session_token)
            if session_model:
                # Update cache
                self.active_sessions[session_token] = {
                    'username': session_model.username,
                    'created_at': session_model.created_at.isoformat(),
                    'expires_at': session_model.expires_at.isoformat()
                }
                return session_model.username
            
            return None
        except Exception as e:
            logger.error(f"Session validation error: {e}")
            return None
    
    def delete_session(self, session_token: str) -> bool:
        """Delete a session"""
        try:
            # Remove from cache
            if session_token in self.active_sessions:
                del self.active_sessions[session_token]
            
            # Remove from database
            return self.db_manager.delete_session(session_token)
        except Exception as e:
            logger.error(f"Failed to delete session: {e}")
            return False
    
    def clean_expired_sessions(self) -> int:
        """Clean up expired sessions"""
        try:
            # Clean database
            count = self.db_manager.clean_expired_sessions()
            
            # Clean memory cache
            expired_tokens = []
            for token, session_info in self.active_sessions.items():
                expires_at = datetime.fromisoformat(session_info['expires_at'])
                if expires_at <= datetime.now():
                    expired_tokens.append(token)
            
            for token in expired_tokens:
                del self.active_sessions[token]
            
            return count
        except Exception as e:
            logger.error(f"Failed to clean expired sessions: {e}")
            return 0
    
    # Workspace management methods
    def create_workspace(self, name: str, description: str, owner: str) -> Optional[str]:
        """Create a new workspace"""
        try:
            workspace_id = self.db_manager.create_workspace(name, description, owner)
            return workspace_id
        except Exception as e:
            logger.error(f"Failed to create workspace: {e}")
            return None
    
    def get_user_workspaces(self, username: str) -> List[Workspace]:
        """Get all workspaces for a user"""
        try:
            workspace_models = self.db_manager.get_user_workspaces(username)
            # Convert each SQLAlchemy model to dataclass
            workspaces = []
            for model in workspace_models:
                workspace_dc = self._model_to_dataclass(model, Workspace)
                workspaces.append(workspace_dc)
            return workspaces
        except Exception as e:
            logger.error(f"Failed to get workspaces for {username}: {e}")
            return []
    
    def get_workspace(self, workspace_id: str, username: str = None) -> Optional[Workspace]:
        """Get workspace by ID with optional access control"""
        try:
            print(f"DEBUG: get_workspace called with workspace_id: '{workspace_id}', username: '{username}'")
            
            # Use raw SQL to avoid session binding issues (following memory guidance)
            with self.db_manager.SessionLocal() as session:
                if username:
                    # Query with access control
                    result = session.execute(
                        text("""
                            SELECT id, name, description, color, owner_id, owner_username, created_at, updated_at
                            FROM workspaces 
                            WHERE id = :workspace_id AND owner_username = :username
                        """),
                        {'workspace_id': workspace_id, 'username': username}
                    ).fetchone()
                else:
                    # Query without access control
                    result = session.execute(
                        text("""
                            SELECT id, name, description, color, owner_id, owner_username, created_at, updated_at
                            FROM workspaces 
                            WHERE id = :workspace_id
                        """),
                        {'workspace_id': workspace_id}
                    ).fetchone()
                
                if not result:
                    print(f"DEBUG: No workspace found for id: {workspace_id}")
                    return None
                
                print(f"DEBUG: Found workspace: {result.name}")
                
                # Get notebook IDs for this workspace using a separate query
                notebook_results = session.execute(
                    text("SELECT id FROM notebooks WHERE workspace_id = :workspace_id"),
                    {'workspace_id': workspace_id}
                ).fetchall()
                
                notebook_ids = [str(nb.id) for nb in notebook_results]
                
                # Create workspace dataclass directly with correct field mapping
                workspace = Workspace(
                    id=str(result.id),
                    name=result.name,
                    description=result.description or '',
                    owner=result.owner_username,  # Map owner_username to owner field
                    color=result.color or 'default',  # Include color field
                    created_at=result.created_at.isoformat() if result.created_at else datetime.now().isoformat(),
                    updated_at=result.updated_at.isoformat() if result.updated_at else datetime.now().isoformat(),
                    notebooks=notebook_ids
                )
                
                print(f"DEBUG: Created workspace dataclass: {workspace.name} with {len(workspace.notebooks)} notebooks")
                return workspace
                
        except Exception as e:
            logger.error(f"Failed to get workspace {workspace_id}: {e}")
            print(f"DEBUG: Exception in get_workspace: {e}")
            return None
    
    def update_workspace(self, workspace_id: str, name: str = None, description: str = None, color: str = None) -> bool:
        """Update workspace details"""
        try:
            return self.db_manager.update_workspace(workspace_id, name, description, color)
        except Exception as e:
            logger.error(f"Failed to update workspace {workspace_id}: {e}")
            return False
    
    def update_workspace_color(self, workspace_id: str, color: str) -> bool:
        """Update workspace color"""
        try:
            return self.db_manager.update_workspace_color(workspace_id, color)
        except Exception as e:
            logger.error(f"Failed to update workspace color {workspace_id}: {e}")
            return False
    
    def delete_workspace(self, workspace_id: str) -> bool:
        """Delete a workspace"""
        try:
            return self.db_manager.delete_workspace(workspace_id)
        except Exception as e:
            logger.error(f"Failed to delete workspace {workspace_id}: {e}")
            return False
    
    # Notebook management methods
    def create_notebook(self, name: str, workspace_id: str, file_path: str) -> Optional[str]:
        """Create a new notebook"""
        try:
            print(f"DEBUG: UserManager.create_notebook called with workspace_id: '{workspace_id}' (type: {type(workspace_id)})")
            notebook = self.db_manager.create_notebook(name, workspace_id, file_path)
            return str(notebook.id)
        except Exception as e:
            logger.error(f"Failed to create notebook: {e}")
            print(f"DEBUG: Exception in create_notebook: {e}")
            return None
    
    def get_workspace_notebooks(self, workspace_id: str) -> List[Notebook]:
        """Get all notebooks in a workspace"""
        try:
            notebook_models = self.db_manager.get_workspace_notebooks(workspace_id)
            return [self._model_to_dataclass(nb, Notebook) for nb in notebook_models]
        except Exception as e:
            logger.error(f"Failed to get notebooks for workspace {workspace_id}: {e}")
            return []
    
    def get_notebook(self, notebook_id: str) -> Optional[Notebook]:
        """Get notebook by ID"""
        try:
            notebook_model = self.db_manager.get_notebook_by_id(notebook_id)
            return self._model_to_dataclass(notebook_model, Notebook)
        except Exception as e:
            logger.error(f"Failed to get notebook {notebook_id}: {e}")
            return None
    
    def update_notebook_access(self, notebook_id: str) -> bool:
        """Update notebook last accessed time"""
        try:
            return self.db_manager.update_notebook_access(notebook_id)
        except Exception as e:
            logger.error(f"Failed to update notebook access {notebook_id}: {e}")
            return False
    
    def delete_notebook(self, notebook_id: str) -> bool:
        """Delete a notebook"""
        try:
            return self.db_manager.delete_notebook(notebook_id)
        except Exception as e:
            logger.error(f"Failed to delete notebook {notebook_id}: {e}")
            return False
    
    # User credentials management methods
    def create_user_credential(self, username: str, name: str, provider: str, 
                              api_key: str, base_url: str = None, is_default: bool = False) -> Optional[str]:
        """Create a new user credential"""
        try:
            user = self.db_manager.get_user_by_username(username)
            if not user:
                logger.error(f"User {username} not found")
                return None
            
            credential = self.db_manager.create_user_credential(
                user.id, name, provider, api_key, base_url, is_default
            )
            return str(credential.id)
        except Exception as e:
            logger.error(f"Failed to create credential: {e}")
            return None
    
    def get_user_credentials(self, username: str, provider: str = None) -> List[UserCredential]:
        """Get user credentials, optionally filtered by provider"""
        try:
            user = self.db_manager.get_user_by_username(username)
            if not user:
                return []
            
            credential_models = self.db_manager.get_user_credentials(user.id, provider)
            return [self._model_to_dataclass(cred, UserCredential) for cred in credential_models]
        except Exception as e:
            logger.error(f"Failed to get credentials for {username}: {e}")
            return []
    
    def get_user_credential_by_id(self, credential_id: str) -> Optional[UserCredential]:
        """Get user credential by ID"""
        try:
            credential_model = self.db_manager.get_user_credential_by_id(credential_id)
            return self._model_to_dataclass(credential_model, UserCredential)
        except Exception as e:
            logger.error(f"Failed to get credential {credential_id}: {e}")
            return None
    
    def get_default_credential(self, username: str, provider: str) -> Optional[UserCredential]:
        """Get default credential for user and provider"""
        try:
            user = self.db_manager.get_user_by_username(username)
            if not user:
                return None
            
            credential_model = self.db_manager.get_default_credential(user.id, provider)
            return self._model_to_dataclass(credential_model, UserCredential)
        except Exception as e:
            logger.error(f"Failed to get default credential for {username}/{provider}: {e}")
            return None
    
    def update_user_credential(self, credential_id: str, **kwargs) -> bool:
        """Update user credential"""
        try:
            return self.db_manager.update_user_credential(credential_id, **kwargs)
        except Exception as e:
            logger.error(f"Failed to update credential {credential_id}: {e}")
            return False
    
    def delete_user_credential(self, credential_id: str) -> bool:
        """Delete user credential"""
        try:
            return self.db_manager.delete_user_credential(credential_id)
        except Exception as e:
            logger.error(f"Failed to delete credential {credential_id}: {e}")
            return False


# Global user manager instance for compatibility
user_manager = None

def get_user_manager() -> UserManager:
    """Get global user manager instance"""
    global user_manager
    if user_manager is None:
        user_manager = UserManager()
    return user_manager


def init_user_manager(data_dir: str = "./user_data", database_url: str = None) -> UserManager:
    """Initialize global user manager with custom settings"""
    global user_manager
    user_manager = UserManager(data_dir, database_url)
    return user_manager


# Alias for compatibility with existing code
UserManager = UserManager
