"""
Database Manager for Jupyter Agent 2
Handles database connections, operations, and migrations
"""
import os
import uuid
import hashlib
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Union
from contextlib import contextmanager
from sqlalchemy import create_engine, select, delete, and_, or_, text
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
import logging

# Import models
from app.models_db import Base, User, Session as SessionModel, Workspace, Notebook, UserCredential

logger = logging.getLogger(__name__)


class DatabaseManager:
    """Main database manager for all database operations"""
    
    def __init__(self, database_url: Optional[str] = None):
        """Initialize database manager with connection URL"""
        self.database_url = database_url or os.getenv(
            'DATABASE_URL', 
            'postgresql://jupyter_user:jupyter_password@localhost:5432/jupyter_agent'
        )
        
        # Create engine
        self.engine = create_engine(
            self.database_url,
            echo=os.getenv('DB_DEBUG', 'false').lower() == 'true',
            pool_pre_ping=True,
            pool_recycle=300,
        )
        
        # Create session factory (avoid expiring attributes on commit to prevent detached refresh errors)
        self.SessionLocal = sessionmaker(
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
            bind=self.engine,
        )
        
        # Initialize database
        self._init_database()
    
    def _init_database(self):
        """Initialize database tables"""
        try:
            Base.metadata.create_all(bind=self.engine)
            self._run_post_init_migrations()
            logger.info("Database tables initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize database: {e}")
            raise

    def _run_post_init_migrations(self) -> None:
        """Apply lightweight migrations required when models change."""
        try:
            with self.engine.begin() as connection:
                connection.execute(
                    text(
                        """
                        ALTER TABLE notebooks
                        ADD COLUMN IF NOT EXISTS color VARCHAR(20) DEFAULT 'default'
                        """
                    )
                )
                connection.execute(
                    text(
                        """
                        ALTER TABLE notebooks
                        ADD COLUMN IF NOT EXISTS icon VARCHAR(50) DEFAULT 'file-text'
                        """
                    )
                )
                connection.execute(
                    text(
                        """
                        UPDATE notebooks
                        SET color = 'default'
                        WHERE color IS NULL
                        """
                    )
                )
                connection.execute(
                    text(
                        """
                        UPDATE notebooks
                        SET icon = 'file-text'
                        WHERE icon IS NULL
                        """
                    )
                )
        except Exception as exc:
            logger.error(f"Failed to run post-init migrations: {exc}")
            raise
    
    @contextmanager
    def get_session(self):
        """Get database session with automatic cleanup"""
        session = self.SessionLocal()
        try:
            yield session
            session.commit()
        except Exception as e:
            session.rollback()
            logger.error(f"Database session error: {e}")
            raise
        finally:
            session.close()
    
    # User management methods
    def create_user(self, username: str, password: str) -> User:
        """Create a new user with hashed password"""
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        
        with self.SessionLocal() as session:
            # Check if user already exists
            existing_user = session.execute(
                select(User).where(User.username == username)
            ).scalar_one_or_none()
            
            if existing_user:
                raise ValueError(f"User '{username}' already exists")
            
            user = User(
                username=username,
                password_hash=password_hash,
                is_active=True
            )
            
            session.add(user)
            session.flush()  # Get the ID
            
            # Create default workspace
            default_workspace = Workspace(
                name="Default Workspace",
                description="Your default workspace",
                owner_id=user.id,
                owner_username=user.username
            )
            session.add(default_workspace)
            session.commit()  # Commit user and default workspace
            
            logger.info(f"Created user: {username}")
            return user
    
    def authenticate_user(self, username: str, password: str) -> Optional[User]:
        """Authenticate user with username and password"""
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        
        with self.SessionLocal() as session:
            user = session.execute(
                select(User).where(
                    and_(
                        User.username == username,
                        User.password_hash == password_hash,
                        User.is_active == True
                    )
                )
            ).scalar_one_or_none()
            
            if user:
                # Update last login
                user.last_login = datetime.now()
                logger.info(f"User authenticated: {username}")
            
            return user
    
    def get_user_by_username(self, username: str) -> Optional[User]:
        """Get user by username"""
        with self.SessionLocal() as session:
            return session.execute(
                select(User).where(User.username == username)
            ).scalar_one_or_none()
    
    def get_user_by_id(self, user_id: Union[str, uuid.UUID]) -> Optional[User]:
        """Get user by ID"""
        if isinstance(user_id, str):
            user_id = uuid.UUID(user_id)
            
        with self.SessionLocal() as session:
            return session.execute(
                select(User).where(User.id == user_id)
            ).scalar_one_or_none()
    
    # Session management methods
    def create_session(self, username: str, expires_hours: int = 24) -> str:
        """Create a new session for user"""
        import secrets
        session_token = secrets.token_urlsafe(32)
        expires_at = datetime.now() + timedelta(hours=expires_hours)
        
        session = self.SessionLocal()
        try:
            user = session.execute(
                select(User).where(User.username == username)
            ).scalar_one_or_none()
            
            if not user:
                raise ValueError(f"User '{username}' not found")
            
            session_model = SessionModel(
                session_token=session_token,
                user_id=user.id,
                username=username,
                expires_at=expires_at
            )
            
            session.add(session_model)
            session.commit()  # Explicit commit
            
            logger.info(f"Created session for user: {username}")
            return session_token
        except Exception as e:
            session.rollback()
            logger.error(f"Failed to create session: {e}")
            raise
        finally:
            session.close()
    
    def get_session_by_token(self, session_token: str) -> Optional[SessionModel]:
        """Get session by token"""
        with self.SessionLocal() as session:
            return session.execute(
                select(SessionModel).where(
                    and_(
                        SessionModel.session_token == session_token,
                        SessionModel.expires_at > datetime.now()
                    )
                )
            ).scalar_one_or_none()
    
    def update_session_activity(self, session_token: str) -> bool:
        """Update session last activity"""
        with self.SessionLocal() as session:
            session_model = session.execute(
                select(SessionModel).where(SessionModel.session_token == session_token)
            ).scalar_one_or_none()
            
            if session_model:
                session_model.last_activity = datetime.now()
                session.commit()  # Commit the update
                return True
            return False
    
    def delete_session(self, session_token: str) -> bool:
        """Delete a session"""
        with self.SessionLocal() as session:
            result = session.execute(
                delete(SessionModel).where(SessionModel.session_token == session_token)
            )
            session.commit()  # Commit the deletion
            return result.rowcount > 0
    
    def clean_expired_sessions(self) -> int:
        """Clean up expired sessions"""
        with self.SessionLocal() as session:
            result = session.execute(
                delete(SessionModel).where(SessionModel.expires_at <= datetime.now())
            )
            session.commit()  # Commit the cleanup
            count = result.rowcount
            logger.info(f"Cleaned {count} expired sessions")
            return count
    
    # Workspace management methods
    def create_workspace(self, name: str, description: str, owner_username: str) -> str:
        """Create a new workspace and return the workspace ID"""
        with self.SessionLocal() as session:
            # First, get the user ID
            user = session.execute(
                select(User).where(User.username == owner_username)
            ).scalar_one_or_none()
            
            if not user:
                raise ValueError(f"User '{owner_username}' not found")
            
            # Use raw SQL to avoid ORM session binding issues
            result = session.execute(
                text("""
                    INSERT INTO workspaces (id, name, description, owner_id, owner_username, created_at, updated_at)
                    VALUES (gen_random_uuid(), :name, :description, :owner_id, :owner_username, NOW(), NOW())
                    RETURNING id
                """),
                {
                    'name': name,
                    'description': description,
                    'owner_id': user.id,
                    'owner_username': owner_username
                }
            )
            
            workspace_id = result.scalar()
            session.commit()
            
            logger.info(f"Created workspace: {name} for user: {owner_username}")
            return str(workspace_id)
    
    def get_user_workspaces(self, username: str) -> List[Workspace]:
        """Get all workspaces for a user with eager loading to prevent session binding issues"""
        with self.SessionLocal() as session:
            # Use raw SQL to avoid ORM relationship loading issues
            result = session.execute(
                text("""
                    SELECT id, name, description, color, owner_id, owner_username, created_at, updated_at
                    FROM workspaces 
                    WHERE owner_username = :username
                    ORDER BY updated_at DESC
                """),
                {'username': username}
            )
            
            workspaces = []
            for row in result:
                # Create workspace instance without relationships
                workspace = Workspace(
                    id=row.id,
                    name=row.name,
                    description=row.description,
                    color=row.color,
                    owner_id=row.owner_id,
                    owner_username=row.owner_username,
                    created_at=row.created_at,
                    updated_at=row.updated_at
                )
                workspaces.append(workspace)
            
            return workspaces
    
    def get_workspace_by_id(self, workspace_id: Union[str, uuid.UUID]) -> Optional[Workspace]:
        """Get workspace by ID"""
        if isinstance(workspace_id, str):
            workspace_id = uuid.UUID(workspace_id)
            
        with self.SessionLocal() as session:
            return session.execute(
                select(Workspace).where(Workspace.id == workspace_id)
            ).scalar_one_or_none()
    
    def update_workspace(self, workspace_id: Union[str, uuid.UUID], name: str = None, description: str = None, color: str = None) -> bool:
        """Update workspace details"""
        if isinstance(workspace_id, str):
            workspace_id = uuid.UUID(workspace_id)
            
        with self.SessionLocal() as session:
            workspace = session.execute(
                select(Workspace).where(Workspace.id == workspace_id)
            ).scalar_one_or_none()
            
            if not workspace:
                return False
            
            if name is not None:
                workspace.name = name
            if description is not None:
                workspace.description = description
            if color is not None:
                workspace.color = color
            
            workspace.updated_at = datetime.now()
            session.commit()
            return True
    
    def update_workspace_color(self, workspace_id: Union[str, uuid.UUID], color: str) -> bool:
        """Update workspace color"""
        if isinstance(workspace_id, str):
            workspace_id = uuid.UUID(workspace_id)
            
        with self.SessionLocal() as session:
            workspace = session.execute(
                select(Workspace).where(Workspace.id == workspace_id)
            ).scalar_one_or_none()
            
            if not workspace:
                logger.warning(f"Workspace {workspace_id} not found for color update")
                return False
            
            workspace.color = color
            workspace.updated_at = datetime.now()
            session.commit()
            logger.info(f"Updated workspace {workspace_id} color to {color}")
            return True
    
    def delete_workspace(self, workspace_id: Union[str, uuid.UUID]) -> bool:
        """Delete a workspace and all its notebooks"""
        if isinstance(workspace_id, str):
            workspace_id = uuid.UUID(workspace_id)
            
        with self.SessionLocal() as session:
            result = session.execute(
                delete(Workspace).where(Workspace.id == workspace_id)
            )
            session.commit()
            return result.rowcount > 0
    
    # Notebook management methods
    def create_notebook(self, name: str, workspace_id: Union[str, uuid.UUID], file_path: str) -> Notebook:
        """Create a new notebook"""
        print(f"DEBUG: DatabaseManager.create_notebook called with workspace_id: '{workspace_id}' (type: {type(workspace_id)})")
        
        if isinstance(workspace_id, str):
            try:
                print(f"DEBUG: Converting string workspace_id to UUID: '{workspace_id}'")
                workspace_id = uuid.UUID(workspace_id)
                print(f"DEBUG: Successfully converted to UUID: {workspace_id}")
            except ValueError as e:
                print(f"DEBUG: Failed to convert workspace_id to UUID: {e}")
                raise ValueError(f"Invalid workspace_id format: {workspace_id}. Error: {e}")
            
        with self.SessionLocal() as session:
            # Verify workspace exists
            workspace = session.execute(
                select(Workspace).where(Workspace.id == workspace_id)
            ).scalar_one_or_none()
            
            if not workspace:
                raise ValueError(f"Workspace '{workspace_id}' not found")
            
            notebook = Notebook(
                name=name,
                workspace_id=workspace_id,
                file_path=file_path
            )
            
            session.add(notebook)
            session.flush()
            session.commit()
            logger.info(f"Created notebook: {name} in workspace: {workspace_id}")
            return notebook
    
    def get_workspace_notebooks(self, workspace_id: Union[str, uuid.UUID]) -> List[Notebook]:
        """Get all notebooks in a workspace"""
        if isinstance(workspace_id, str):
            workspace_id = uuid.UUID(workspace_id)
            
        with self.SessionLocal() as session:
            return list(session.execute(
                select(Notebook).where(Notebook.workspace_id == workspace_id)
            ).scalars())
    
    def get_notebook_by_id(self, notebook_id: Union[str, uuid.UUID]) -> Optional[Notebook]:
        """Get notebook by ID"""
        if isinstance(notebook_id, str):
            notebook_id = uuid.UUID(notebook_id)
            
        with self.SessionLocal() as session:
            return session.execute(
                select(Notebook).where(Notebook.id == notebook_id)
            ).scalar_one_or_none()
    
    def update_notebook_access(self, notebook_id: Union[str, uuid.UUID]) -> bool:
        """Update notebook last accessed time"""
        if isinstance(notebook_id, str):
            notebook_id = uuid.UUID(notebook_id)
            
        with self.SessionLocal() as session:
            notebook = session.execute(
                select(Notebook).where(Notebook.id == notebook_id)
            ).scalar_one_or_none()
            
            if notebook:
                notebook.last_accessed = datetime.now()
                session.commit()
                return True
            return False
    
    def delete_notebook(self, notebook_id: Union[str, uuid.UUID]) -> bool:
        """Delete a notebook"""
        if isinstance(notebook_id, str):
            notebook_id = uuid.UUID(notebook_id)
            
        with self.SessionLocal() as session:
            result = session.execute(
                delete(Notebook).where(Notebook.id == notebook_id)
            )
            session.commit()
            return result.rowcount > 0
    
    # User credentials management methods
    def create_user_credential(self, user_id: Union[str, uuid.UUID], name: str, provider: str, 
                              api_key: str, base_url: str = None, is_default: bool = False) -> UserCredential:
        """Create a new user credential"""
        if isinstance(user_id, str):
            user_id = uuid.UUID(user_id)
            
        with self.SessionLocal() as session:
            # If setting as default, unset other defaults for this provider
            if is_default:
                session.execute(
                    select(UserCredential).where(
                        and_(
                            UserCredential.user_id == user_id,
                            UserCredential.provider == provider,
                            UserCredential.is_default == True
                        )
                    )
                ).scalars().all()
                
                for cred in session.execute(
                    select(UserCredential).where(
                        and_(
                            UserCredential.user_id == user_id,
                            UserCredential.provider == provider
                        )
                    )
                ).scalars():
                    cred.is_default = False
            
            credential = UserCredential(
                user_id=user_id,
                name=name,
                provider=provider,
                api_key=api_key,
                base_url=base_url,
                is_default=is_default
            )
            
            session.add(credential)
            session.flush()
            session.commit()
            logger.info(f"Created credential: {name} for provider: {provider}")
            return credential
    
    def get_user_credentials(self, user_id: Union[str, uuid.UUID], provider: str = None) -> List[UserCredential]:
        """Get user credentials, optionally filtered by provider"""
        if isinstance(user_id, str):
            user_id = uuid.UUID(user_id)
            
        with self.SessionLocal() as session:
            query = select(UserCredential).where(UserCredential.user_id == user_id)
            if provider:
                query = query.where(UserCredential.provider == provider)
            
            return list(session.execute(query).scalars())
    
    def get_user_credential_by_id(self, credential_id: Union[str, uuid.UUID]) -> Optional[UserCredential]:
        """Get user credential by ID"""
        if isinstance(credential_id, str):
            credential_id = uuid.UUID(credential_id)
            
        with self.SessionLocal() as session:
            return session.execute(
                select(UserCredential).where(UserCredential.id == credential_id)
            ).scalar_one_or_none()
    
    def get_default_credential(self, user_id: Union[str, uuid.UUID], provider: str) -> Optional[UserCredential]:
        """Get default credential for user and provider"""
        if isinstance(user_id, str):
            user_id = uuid.UUID(user_id)
            
        with self.SessionLocal() as session:
            return session.execute(
                select(UserCredential).where(
                    and_(
                        UserCredential.user_id == user_id,
                        UserCredential.provider == provider,
                        UserCredential.is_default == True
                    )
                )
            ).scalar_one_or_none()
    
    def update_user_credential(self, credential_id: Union[str, uuid.UUID], **kwargs) -> bool:
        """Update user credential"""
        if isinstance(credential_id, str):
            credential_id = uuid.UUID(credential_id)
            
        with self.SessionLocal() as session:
            credential = session.execute(
                select(UserCredential).where(UserCredential.id == credential_id)
            ).scalar_one_or_none()
            
            if not credential:
                return False
            
            # Handle default flag
            if 'is_default' in kwargs and kwargs['is_default']:
                # Unset other defaults for this provider
                for cred in session.execute(
                    select(UserCredential).where(
                        and_(
                            UserCredential.user_id == credential.user_id,
                            UserCredential.provider == credential.provider,
                            UserCredential.id != credential_id
                        )
                    )
                ).scalars():
                    cred.is_default = False
            
            # Update fields
            for key, value in kwargs.items():
                if hasattr(credential, key):
                    setattr(credential, key, value)
            
            credential.updated_at = datetime.now()
            session.commit()
            return True
    
    def delete_user_credential(self, credential_id: Union[str, uuid.UUID]) -> bool:
        """Delete user credential"""
        if isinstance(credential_id, str):
            credential_id = uuid.UUID(credential_id)
            
        with self.SessionLocal() as session:
            result = session.execute(
                delete(UserCredential).where(UserCredential.id == credential_id)
            )
            session.commit()
            return result.rowcount > 0


# Global database manager instance
db_manager = None

def get_db_manager() -> DatabaseManager:
    """Get global database manager instance"""
    global db_manager
    if db_manager is None:
        db_manager = DatabaseManager()
    return db_manager


def init_database_manager(database_url: str = None) -> DatabaseManager:
    """Initialize global database manager with custom URL"""
    global db_manager
    db_manager = DatabaseManager(database_url)
    return db_manager
