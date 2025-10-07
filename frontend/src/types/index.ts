// TypeScript type definitions

export interface User {
  id: string;
  username: string;
  created_at: string;
  last_login?: string;
  is_active: boolean;
}

export interface LoginRequest {
  username: string;
  password: string;
}

export interface RegisterRequest {
  username: string;
  password: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
}

export interface Workspace {
  id: string;
  name: string;
  description?: string;
  color?: string;
  owner_username: string;
  created_at: string;
  updated_at: string;
  notebook_count: number;
}

export interface WorkspaceCreate {
  name: string;
  description?: string;
  color?: string;
}

export interface WorkspaceUpdate {
  name?: string;
  description?: string;
  color?: string;
}

export interface Notebook {
  id: string;
  name: string;
  workspace_id: string;
  color?: string;
  icon?: string;
  created_at: string;
  updated_at: string;
  last_accessed?: string;
}

export interface NotebookCreate {
  name: string;
  color?: string;
  icon?: string;
}

export interface NotebookUpdate {
  name?: string;
  color?: string;
  icon?: string;
}

export interface Credential {
  id: string;
  name: string;
  provider: string;
  base_url?: string;
  is_default: boolean;
  created_at: string;
  updated_at: string;
}

export interface CredentialCreate {
  name: string;
  provider: string;
  api_key: string;
  base_url?: string;
  is_default?: boolean;
}

export interface AIProvider {
  name: string;
  display_name: string;
  models: string[];
  requires_api_key: boolean;
  is_configured: boolean;
}

export interface AIExecuteRequest {
  user_input: string;
  notebook_id?: string;
  provider: string;
  model: string;
  credential_id?: string;
  attachment_keys?: string[];
  message_history?: Record<string, any>[];
  session_id?: string;
}

export interface RestoreSessionRequest {
  notebook_id: string;
  provider: string;
  model: string;
  credential_id?: string;
  session_id?: string;
}

export interface AIExecuteResponse {
  notebook_html: string;
  message_history: any[];
}

export interface NotebookContent {
  notebook_json: Record<string, any>;
  notebook_html: string;
  message_history: Record<string, any>[];
  session_id?: string;
}

export interface NotebookResetResponse {
  notebook_json: Record<string, any>;
  notebook_html: string;
  message_history: Record<string, any>[];
  session_id?: string;
}

export type NotebookExportFormat = 'ipynb' | 'py' | 'pdf';

export interface AttachmentDescriptor {
  upload_id: string;
  object_name: string;
  original_name: string;
  stored_name: string;
  content_type?: string;
  size: number;
}

export interface AttachmentUploadResponse {
  attachments: AttachmentDescriptor[];
}

export const WORKSPACE_COLORS = [
  'blue', 'green', 'purple', 'orange', 'teal', 'pink', 'indigo', 'red', 'yellow', 'default'
] as const;

export type WorkspaceColor = typeof WORKSPACE_COLORS[number];
