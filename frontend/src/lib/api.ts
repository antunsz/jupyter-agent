import axios, { AxiosHeaders, type InternalAxiosRequestConfig } from 'axios';
import type {
  User,
  AuthResponse,
  Workspace,
  WorkspaceCreate,
  WorkspaceUpdate,
  Notebook,
  NotebookCreate,
  NotebookUpdate,
  NotebookContent,
  NotebookExportFormat,
  Credential,
  CredentialCreate,
  AIProvider,
  AIExecuteRequest,
  AIExecuteResponse,
  RestoreSessionRequest,
  AttachmentUploadResponse,
} from '@/types';

const API_BASE_URL = (import.meta as any).env?.VITE_API_URL || 'http://localhost:8000';

// Create axios instance
const api = axios.create({
  baseURL: API_BASE_URL,
});

// Add auth token to requests
api.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = localStorage.getItem('token');
  if (token) {
    if (!config.headers) {
      config.headers = new AxiosHeaders();
    }
    if (typeof (config.headers as AxiosHeaders).set === 'function') {
      (config.headers as AxiosHeaders).set('Authorization', `Bearer ${token}`);
    } else {
      (config.headers as Record<string, string>).Authorization = `Bearer ${token}`;
    }
  }
  return config;
});

// Auth API
export const authAPI = {
  login: async (username: string, password: string): Promise<AuthResponse> => {
    const formData = new FormData();
    formData.append('username', username);
    formData.append('password', password);
    
    const response = await api.post('/api/auth/login', formData);
    return response.data;
  },
  
  register: async (username: string, password: string): Promise<User> => {
    const response = await api.post('/api/auth/register', {
      username,
      password,
    });
    return response.data;
  },
  
  getCurrentUser: async (): Promise<User> => {
    const response = await api.get('/api/auth/me');
    return response.data;
  },
  
  logout: async (): Promise<void> => {
    await api.post('/api/auth/logout');
  },
};

export const attachmentAPI = {
  async list(notebookId: string) {
    const response = await api.get<AttachmentUploadResponse>(`/api/attachments/notebooks/${notebookId}`);
    return response.data.attachments;
  },
  async upload(notebookId: string, files: File[]) {
    const formData = new FormData();
    files.forEach((file) => formData.append('files', file));

    const response = await api.post<AttachmentUploadResponse>(
      `/api/attachments/notebooks/${notebookId}`,
      formData,
      {
        headers: {
          'Content-Type': 'multipart/form-data',
        },
      }
    );

    return response.data.attachments;
  },
  async remove(notebookId: string, uploadId: string) {
    await api.delete(`/api/attachments/notebooks/${notebookId}/${uploadId}`);
  },
};

// Workspace API
export const workspaceAPI = {
  list: async (): Promise<Workspace[]> => {
    const response = await api.get('/api/workspaces');
    return response.data;
  },
  
  create: async (data: WorkspaceCreate): Promise<Workspace> => {
    const response = await api.post('/api/workspaces', data);
    return response.data;
  },
  
  get: async (id: string): Promise<Workspace> => {
    const response = await api.get(`/api/workspaces/${id}`);
    return response.data;
  },
  
  update: async (id: string, data: WorkspaceUpdate): Promise<Workspace> => {
    const response = await api.patch(`/api/workspaces/${id}`, data);
    return response.data;
  },
  
  delete: async (id: string): Promise<void> => {
    await api.delete(`/api/workspaces/${id}`);
  },
};

// Notebook API
export const notebookAPI = {
  list: async (workspaceId: string): Promise<Notebook[]> => {
    const response = await api.get(`/api/notebooks/workspace/${workspaceId}`);
    return response.data;
  },
  
  create: async (workspaceId: string, data: NotebookCreate): Promise<Notebook> => {
    const response = await api.post(`/api/notebooks/workspace/${workspaceId}`, data);
    return response.data;
  },
  
  get: async (id: string): Promise<Notebook> => {
    const response = await api.get(`/api/notebooks/${id}`);
    return response.data;
  },
  getContent: async (id: string): Promise<NotebookContent> => {
    const response = await api.get(`/api/notebooks/${id}/content`);
    return response.data;
  },
  reset: async (id: string, sessionId?: string): Promise<NotebookContent> => {
    const response = await api.post(`/api/notebooks/${id}/reset`, undefined, {
      params: sessionId ? { session_id: sessionId } : undefined,
    });
    return response.data;
  },
  
  update: async (id: string, data: NotebookUpdate): Promise<Notebook> => {
    const response = await api.patch(`/api/notebooks/${id}`, data);
    return response.data;
  },
  
  delete: async (id: string): Promise<void> => {
    await api.delete(`/api/notebooks/${id}`);
  },

  export: async (id: string, format: NotebookExportFormat): Promise<{ blob: Blob; filename: string; contentType?: string }> => {
    const response = await api.get<Blob>(`/api/notebooks/${id}/export`, {
      params: { format },
      responseType: 'blob',
    });

    const disposition = response.headers['content-disposition'];
    let filename = `notebook.${format}`;
    if (typeof disposition === 'string') {
      const match = disposition.match(/filename[^;=\n]*=((['"]).*?\2|[^;\n]*)/i);
      if (match?.[1]) {
        filename = match[1].replace(/['"]/g, '');
      }
    }

    const contentType = response.headers['content-type'] as string | undefined;
    return { blob: response.data, filename, contentType };
  },
};

// Credential API
export const credentialAPI = {
  list: async (provider?: string): Promise<Credential[]> => {
    const params = provider ? { provider } : {};
    const response = await api.get('/api/credentials', { params });
    return response.data;
  },
  
  create: async (data: CredentialCreate): Promise<Credential> => {
    const response = await api.post('/api/credentials', data);
    return response.data;
  },
  
  get: async (id: string): Promise<Credential> => {
    const response = await api.get(`/api/credentials/${id}`);
    return response.data;
  },
  
  delete: async (id: string): Promise<void> => {
    await api.delete(`/api/credentials/${id}`);
  },
};

// AI Agent API
export const aiAPI = {
  listProviders: async (): Promise<AIProvider[]> => {
    const response = await api.get('/api/ai/providers');
    return response.data;
  },
  
  listModels: async (provider: string): Promise<{ provider: string; models: string[] }> => {
    const response = await api.get(`/api/ai/providers/${provider}/models`);
    return response.data;
  },
  
  execute: async (data: AIExecuteRequest): Promise<AIExecuteResponse> => {
    const response = await api.post('/api/ai/execute', data);
    return response.data;
  },
  
  restoreSession: async (data: RestoreSessionRequest): Promise<{ status: string; session_id: string; cells_executed: number }> => {
    const response = await api.post('/api/ai/restore-session', data);
    return response.data;
  },
};
