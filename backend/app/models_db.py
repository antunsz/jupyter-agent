"""
SQLAlchemy Models for Jupyter Agent 2
Database models representing the application entities
"""
import uuid
from datetime import datetime
from typing import Optional, List
from sqlalchemy import Boolean, String, Text, DateTime, ForeignKey, UUID, Index
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.sql import func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID


class Base(DeclarativeBase):
    """Base class for all database models"""
    pass


class User(Base):
    """User model for authentication and ownership"""
    __tablename__ = "users"
    
    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_login: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationships
    sessions: Mapped[List["Session"]] = relationship("Session", back_populates="user", cascade="all, delete-orphan")
    workspaces: Mapped[List["Workspace"]] = relationship("Workspace", back_populates="owner", cascade="all, delete-orphan")
    credentials: Mapped[List["UserCredential"]] = relationship("UserCredential", back_populates="user", cascade="all, delete-orphan")
    
    def __repr__(self) -> str:
        try:
            return f"<User(id={self.id}, username='{self.username}')>"
        except Exception:
            return f"<User at {hex(id(self))}>"


class Session(Base):
    """Session model for user authentication tracking"""
    __tablename__ = "sessions"
    
    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_token: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    username: Mapped[str] = mapped_column(String(50), nullable=False)  # Denormalized for performance
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_activity: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="sessions")
    
    # Indexes
    __table_args__ = (
        Index('idx_sessions_token', 'session_token'),
        Index('idx_sessions_user_id', 'user_id'),
        Index('idx_sessions_expires_at', 'expires_at'),
    )
    
    def __repr__(self) -> str:
        try:
            return f"<Session(id={self.id}, username='{self.username}', expires_at={self.expires_at})>"
        except Exception:
            return f"<Session at {hex(id(self))}>"


class Workspace(Base):
    """Workspace model for organizing notebooks"""
    __tablename__ = "workspaces"
    
    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    color: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, default='default')  # Workspace color theme
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    owner_username: Mapped[str] = mapped_column(String(50), nullable=False)  # Denormalized for performance
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationships
    owner: Mapped["User"] = relationship("User", back_populates="workspaces")
    notebooks: Mapped[List["Notebook"]] = relationship("Notebook", back_populates="workspace", cascade="all, delete-orphan")
    
    # Indexes
    __table_args__ = (
        Index('idx_workspaces_owner_id', 'owner_id'),
    )

    def __repr__(self) -> str:
        try:
            return f"<Workspace(id={self.id}, name='{self.name}', owner='{self.owner_username}')>"
        except Exception:
            # Fallback when session is closed or attributes are not loaded
            return f"<Workspace at {hex(id(self))}>"

class Notebook(Base):
    """Notebook model for individual Jupyter notebooks"""
    __tablename__ = "notebooks"

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    color: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, default="default")
    icon: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, default="file-text")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    last_accessed: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    workspace: Mapped["Workspace"] = relationship("Workspace", back_populates="notebooks")
    
    # Indexes
    __table_args__ = (
        Index('idx_notebooks_workspace_id', 'workspace_id'),
    )
    
    def __repr__(self) -> str:
        try:
            return f"<Notebook(id={self.id}, name='{self.name}', workspace_id={self.workspace_id})>"
        except Exception:
            return f"<Notebook at {hex(id(self))}>"


class UserCredential(Base):
    """User credential model for storing AI provider API keys"""
    __tablename__ = "user_credentials"
    
    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    api_key: Mapped[str] = mapped_column(Text, nullable=False)
    base_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="credentials")
    
    # Indexes
    __table_args__ = (
        Index('idx_user_credentials_user_id', 'user_id'),
        Index('idx_user_credentials_provider', 'user_id', 'provider'),
    )
    
    def __repr__(self) -> str:
        try:
            return f"<UserCredential(id={self.id}, name='{self.name}', provider='{self.provider}', user_id={self.user_id})>"
        except Exception:
            return f"<UserCredential at {hex(id(self))}>"


# Utility functions for model operations
def get_user_by_username(session, username: str) -> Optional[User]:
    """Get user by username"""
    return session.query(User).filter(User.username == username).first()


def get_session_by_token(session, token: str) -> Optional[Session]:
    """Get session by token"""
    return session.query(Session).filter(Session.session_token == token).first()


def get_user_workspaces(session, user_id: uuid.UUID) -> List[Workspace]:
    """Get all workspaces for a user"""
    return session.query(Workspace).filter(Workspace.owner_id == user_id).all()


def get_workspace_notebooks(session, workspace_id: uuid.UUID) -> List[Notebook]:
    """Get all notebooks in a workspace"""
    return session.query(Notebook).filter(Notebook.workspace_id == workspace_id).all()


def get_user_credentials(session, user_id: uuid.UUID, provider: Optional[str] = None) -> List[UserCredential]:
    """Get user credentials, optionally filtered by provider"""
    query = session.query(UserCredential).filter(UserCredential.user_id == user_id)
    if provider:
        query = query.filter(UserCredential.provider == provider)
    return query.all()


def clean_expired_sessions(session) -> int:
    """Clean up expired sessions and return count of deleted sessions"""
    deleted_count = session.query(Session).filter(Session.expires_at < datetime.now()).delete()
    session.commit()
    return deleted_count
