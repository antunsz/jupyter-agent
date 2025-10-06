"""
Pydantic schemas for request/response validation
"""
from pydantic import BaseModel, Field, validator
from typing import Optional, List, Dict, Any
from datetime import datetime
import uuid


# ============================================================================
# User Schemas
# ============================================================================

class UserBase(BaseModel):
    """Base user schema"""
    username: str = Field(..., min_length=3, max_length=50)


class UserCreate(UserBase):
    """Schema for user registration"""
    password: str = Field(..., min_length=6)


class UserResponse(UserBase):
    """Schema for user response"""
    id: uuid.UUID
    created_at: datetime
    last_login: Optional[datetime] = None
    is_active: bool
    
    class Config:
        from_attributes = True


# ============================================================================
# Authentication Schemas
# ============================================================================

class Token(BaseModel):
    """JWT token response"""
    access_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    """Token payload data"""
    username: Optional[str] = None


class LoginRequest(BaseModel):
    """Login request schema"""
    username: str
    password: str


# ============================================================================
# Workspace Schemas
# ============================================================================

class WorkspaceBase(BaseModel):
    """Base workspace schema"""
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    color: Optional[str] = "default"


class WorkspaceCreate(WorkspaceBase):
    """Schema for workspace creation"""
    pass


class WorkspaceUpdate(BaseModel):
    """Schema for workspace update"""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    color: Optional[str] = None


class WorkspaceResponse(WorkspaceBase):
    """Schema for workspace response"""
    id: uuid.UUID
    owner_username: str
    created_at: datetime
    updated_at: datetime
    notebook_count: int = 0
    
    class Config:
        from_attributes = True


# ============================================================================
# Notebook Schemas
# ============================================================================

class NotebookBase(BaseModel):
    """Base notebook schema"""
    name: str = Field(..., min_length=1, max_length=255)
    color: Optional[str] = "default"
    icon: Optional[str] = "file-text"


class NotebookCreate(NotebookBase):
    """Schema for notebook creation"""
    pass


class NotebookUpdate(BaseModel):
    """Schema for notebook update"""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    color: Optional[str] = None
    icon: Optional[str] = None


class NotebookResponse(NotebookBase):
    """Schema for notebook response"""
    id: uuid.UUID
    workspace_id: uuid.UUID
    file_path: str
    created_at: datetime
    updated_at: datetime
    last_accessed: Optional[datetime] = None
    
    class Config:
        from_attributes = True


class NotebookContentResponse(BaseModel):
    """Full notebook payload with persisted artifacts"""
    notebook_json: Dict[str, Any]
    notebook_html: str = ""
    message_history: List[Dict[str, Any]] = Field(default_factory=list)
    session_id: Optional[str] = None


# ============================================================================
# Credential Schemas
# ============================================================================

class CredentialBase(BaseModel):
    """Base credential schema"""
    name: str = Field(..., min_length=1, max_length=255)
    provider: str = Field(..., min_length=1, max_length=50)
    api_key: str = Field(..., min_length=1)
    base_url: Optional[str] = None


class CredentialCreate(CredentialBase):
    """Schema for credential creation"""
    is_default: bool = False


class CredentialUpdate(BaseModel):
    """Schema for credential update"""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    api_key: Optional[str] = Field(None, min_length=1)
    base_url: Optional[str] = None
    is_default: Optional[bool] = None


class CredentialResponse(BaseModel):
    """Schema for credential response (API key hidden)"""
    id: uuid.UUID
    name: str
    provider: str
    base_url: Optional[str] = None
    is_default: bool
    created_at: datetime
    updated_at: datetime
    
    # Don't expose api_key in response
    class Config:
        from_attributes = True


# ============================================================================
# AI Agent Schemas
# ============================================================================

class AIProvider(BaseModel):
    """AI provider information"""
    name: str
    display_name: str
    models: List[str]
    requires_api_key: bool
    is_configured: bool = False


class AIExecuteRequest(BaseModel):
    """Request schema for AI execution"""
    user_input: str = Field(..., min_length=1)
    notebook_id: Optional[uuid.UUID] = None
    provider: str = Field(..., min_length=1)
    model: str = Field(..., min_length=1)
    credential_id: Optional[uuid.UUID] = None
    files: Optional[List[str]] = None  # Deprecated: use attachment_keys
    attachment_keys: Optional[List[str]] = None
    message_history: Optional[List[Dict[str, Any]]] = None
    session_id: Optional[str] = None


class RestoreSessionRequest(BaseModel):
    """Request schema for session restoration (re-executing notebook cells)"""
    notebook_id: uuid.UUID
    provider: str = Field(..., min_length=1)
    model: str = Field(..., min_length=1)
    credential_id: Optional[uuid.UUID] = None
    session_id: Optional[str] = None
    attachment_keys: Optional[List[str]] = None


class AIExecuteResponse(BaseModel):
    """Response schema for AI execution"""
    notebook_html: str
    message_history: List[dict]
    notebook_path: str
    session_id: Optional[str] = None


class CodeExecutionResult(BaseModel):
    """Code execution result"""
    output: str
    error: Optional[str] = None
    execution_time: float


# ============================================================================
# WebSocket Message Schemas
# ============================================================================

class WSMessage(BaseModel):
    """WebSocket message schema"""
    type: str  # 'notebook_update', 'code_execution', 'error', 'done'
    data: dict


class WSNotebookUpdate(BaseModel):
    """WebSocket notebook update"""
    notebook_html: str
    mode: str  # 'generating', 'executing', 'done'


# ============================================================================
# Attachment Schemas
# ============================================================================


class AttachmentDescriptor(BaseModel):
    """Stored attachment metadata"""

    upload_id: uuid.UUID
    object_name: str
    original_name: str
    stored_name: str
    content_type: Optional[str] = None
    size: int


class AttachmentUploadResponse(BaseModel):
    """Response for attachment upload operations"""

    attachments: List[AttachmentDescriptor]


# ============================================================================
# Error Schemas
# ============================================================================

class ErrorResponse(BaseModel):
    """Standard error response"""
    detail: str
    error_code: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)


# ============================================================================
# Health & Info Schemas
# ============================================================================

class HealthResponse(BaseModel):
    """Health check response"""
    status: str
    version: str
    app: str


class InfoResponse(BaseModel):
    """API info response"""
    message: str
    version: str
    docs: str
    health: str
