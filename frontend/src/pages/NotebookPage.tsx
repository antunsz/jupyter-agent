import { useCallback, useEffect, useRef, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { aiAPI, attachmentAPI, notebookAPI } from '@/lib/api';
import { formatDateTime } from '@/lib/utils';
import type { AIExecuteRequest, AttachmentDescriptor, NotebookExportFormat, NotebookResetResponse } from '@/types';
import type { KeyboardEvent as ReactKeyboardEvent } from 'react';
import AIProviderSelector from '@/components/notebook/AIProviderSelector';
import CredentialManager from '@/components/notebook/CredentialManager';
import NotebookRenderer from '@/components/notebook/NotebookRenderer';
import AttachmentUploader from '@/components/notebook/AttachmentUploader';
import ConfirmResetModal from '@/components/notebook/ConfirmResetModal';

export default function NotebookPage() {
  const { notebookId } = useParams<{ notebookId: string }>();
  
  // UI State
  const [showCredentialManager, setShowCredentialManager] = useState(false);
  const [attachments, setAttachments] = useState<AttachmentDescriptor[]>([]);
  const [messageHistory, setMessageHistory] = useState<Record<string, any>[]>([]);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [showResetModal, setShowResetModal] = useState(false);
  const [exportingFormat, setExportingFormat] = useState<NotebookExportFormat | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);
  const [showExportMenu, setShowExportMenu] = useState(false);
  
  // AI Configuration State
  const [provider, setProvider] = useState('openai');
  const [model, setModel] = useState('gpt-4o-mini');
  const [credentialId, setCredentialId] = useState<string>('');
  
  // Execution State
  const [input, setInput] = useState('');
  const [output, setOutput] = useState('');
  const [executionMode, setExecutionMode] = useState<'generating' | 'executing' | 'done'>('done');

  const wsRef = useRef<WebSocket | null>(null);
  const wsSessionRef = useRef<string | null>(null);
  const pendingRequestRef = useRef<{
    resolve: (value: WSResponsePayload) => void;
    reject: (reason?: Error) => void;
  } | null>(null);

  const queryClient = useQueryClient();

  const { data: notebook } = useQuery({
    queryKey: ['notebook', notebookId],
    queryFn: () => notebookAPI.get(notebookId!),
    enabled: !!notebookId,
  });

  const { data: notebookContent } = useQuery({
    queryKey: ['notebookContent', notebookId],
    queryFn: () => notebookAPI.getContent(notebookId!),
    enabled: !!notebookId,
  });

  const { data: fetchedAttachments = [], isLoading: isLoadingAttachments } = useQuery({
    queryKey: ['attachments', notebookId],
    queryFn: () => attachmentAPI.list(notebookId!),
    enabled: !!notebookId,
  });

  useEffect(() => {
    setAttachments(fetchedAttachments);
  }, [fetchedAttachments]);

  const uploadMutation = useMutation<AttachmentDescriptor[], Error, File[]>({
    mutationFn: async (files: File[]) => {
      if (!notebookId) {
        throw new Error('Notebook ID is required to upload attachments');
      }
      return attachmentAPI.upload(notebookId, files);
    },
    onSuccess: (uploaded: AttachmentDescriptor[]) => {
      setAttachments((prev: AttachmentDescriptor[]) => {
        const existingIds = new Set(prev.map((item) => item.upload_id));
        const merged = [...prev];
        uploaded.forEach((item) => {
          if (!existingIds.has(item.upload_id)) {
            merged.push(item);
          }
        });
        return merged;
      });
    },
  });

  const removeMutation = useMutation<string, Error, string>({
    mutationFn: async (uploadId: string) => {
      if (!notebookId) {
        throw new Error('Notebook ID is required to remove attachments');
      }
      await attachmentAPI.remove(notebookId, uploadId);
      return uploadId;
    },
    onSuccess: (removedId: string) => {
      setAttachments((prev: AttachmentDescriptor[]) => prev.filter((item) => item.upload_id !== removedId));
    },
  });

  type WSResponsePayload = {
    notebook_html?: string;
    mode?: string;
    message?: string;
    message_history?: Record<string, any>[];
    session_id?: string;
  };

  const generateSessionId = useCallback(() => {
    if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) {
      return crypto.randomUUID();
    }
    return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
  }, []);

  const getWebSocketUrl = useCallback((id: string) => {
    const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws';
    return `${protocol}://${window.location.host}/api/ai/ws/${id}`;
  }, []);

  const handleWebSocketMessage = useCallback((event: MessageEvent) => {
    const message = JSON.parse(event.data) as {
      type: 'notebook_update' | 'done' | 'error';
      data: WSResponsePayload;
    };

    if (message.type === 'notebook_update') {
      setOutput(message.data.notebook_html || '');
      const mode = message.data.mode as 'generating' | 'executing' | 'done' | undefined;
      setExecutionMode(mode || 'generating');
      return;
    }

    if (message.type === 'done') {
      setOutput(message.data.notebook_html || '');
      setExecutionMode('done');
      if (message.data.session_id) {
        setSessionId(message.data.session_id);
        wsSessionRef.current = message.data.session_id;
      }
      pendingRequestRef.current?.resolve(message.data);
      pendingRequestRef.current = null;
      return;
    }

    if (message.type === 'error') {
      setExecutionMode('done');
      const error = new Error(message.data.message || 'Unknown error');
      pendingRequestRef.current?.reject(error);
      pendingRequestRef.current = null;
    }
  }, []);

  const handleWebSocketClose = useCallback(
    (forcedSession?: string) => {
      if (wsRef.current) {
        wsRef.current.onmessage = null;
        wsRef.current.onerror = null;
        wsRef.current.onclose = null;
      }
      wsRef.current = null;
      if (!forcedSession || wsSessionRef.current === forcedSession) {
        wsSessionRef.current = null;
      }
      if (pendingRequestRef.current) {
        pendingRequestRef.current.reject(new Error('WebSocket closed unexpectedly'));
        pendingRequestRef.current = null;
      }
    },
    []
  );

  const ensureWebSocket = useCallback(
    (targetSessionId: string) => {
      const existing = wsRef.current;
      if (existing && existing.readyState === WebSocket.OPEN && wsSessionRef.current === targetSessionId) {
        return Promise.resolve(existing);
      }

      if (existing) {
        existing.close();
        handleWebSocketClose(wsSessionRef.current || undefined);
      }

      return new Promise<WebSocket>((resolve, reject) => {
        const ws = new WebSocket(getWebSocketUrl(targetSessionId));
        let resolved = false;

        wsSessionRef.current = targetSessionId;
        wsRef.current = ws;

        ws.onopen = () => {
          resolved = true;
          resolve(ws);
        };

        ws.onmessage = handleWebSocketMessage;

        ws.onerror = () => {
          if (!resolved) {
            reject(new Error('WebSocket connection failed'));
          } else if (pendingRequestRef.current) {
            pendingRequestRef.current.reject(new Error('WebSocket error'));
            pendingRequestRef.current = null;
          }
        };

        ws.onclose = () => {
          if (!resolved) {
            reject(new Error('WebSocket closed before opening'));
          }
          handleWebSocketClose(targetSessionId);
        };
      });
    },
    [getWebSocketUrl, handleWebSocketClose, handleWebSocketMessage]
  );

  useEffect(() => () => {
    if (wsRef.current) {
      wsRef.current.close();
      handleWebSocketClose();
    }
  }, [handleWebSocketClose]);

  const executeMutation = useMutation<WSResponsePayload, Error, AIExecuteRequest>({
    mutationFn: async (data: AIExecuteRequest) => {
      const effectiveSessionId = sessionId ?? data.session_id ?? generateSessionId();
      if (!sessionId) {
        setSessionId(effectiveSessionId);
      }

      const ws = await ensureWebSocket(effectiveSessionId);

      return new Promise<WSResponsePayload>((resolve, reject) => {
        pendingRequestRef.current = { resolve, reject };

        ws.send(JSON.stringify({
          user_input: data.user_input,
          provider: data.provider,
          model: data.model,
          credential_id: data.credential_id,
          notebook_id: data.notebook_id,
          attachment_keys: data.attachment_keys,
          message_history: data.message_history,
          session_id: effectiveSessionId,
        }));
      });
    },
    onMutate: () => {
      setExecutionMode('generating');
      setOutput('');
    },
    onSuccess: (data: WSResponsePayload | undefined) => {
      setInput('');
      if (data?.message_history) {
        setMessageHistory(data.message_history);
      }
      if (data?.session_id) {
        setSessionId(data.session_id);
      }
      if (notebookId) {
        queryClient.invalidateQueries({ queryKey: ['attachments', notebookId] });
        queryClient.invalidateQueries({ queryKey: ['notebookContent', notebookId] });
      }
    },
    onError: (error: Error) => {
      setExecutionMode('done');
      console.error('Error executing AI:', error);
    },
  });

  const handleExecute = () => {
    if (!input.trim()) return;

    const attachmentKeys = attachments.map((attachment: AttachmentDescriptor) => attachment.object_name);

    executeMutation.mutate({
      user_input: input,
      notebook_id: notebookId,
      provider,
      model,
      credential_id: credentialId || undefined,
      attachment_keys: attachmentKeys.length > 0 ? attachmentKeys : undefined,
      message_history: messageHistory.length > 0 ? messageHistory : undefined,
      session_id: sessionId ?? undefined,
    });
  };

  const handleKeyDown = (e: ReactKeyboardEvent<HTMLTextAreaElement>) => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
      handleExecute();
    }
  };

  const resetMutation = useMutation<NotebookResetResponse, Error, void>({
    mutationFn: async () => {
      if (!notebookId) {
        throw new Error('Notebook ID is required to reset the notebook');
      }
      return notebookAPI.reset(notebookId, sessionId ?? undefined);
    },
    onSuccess: (data: NotebookResetResponse) => {
      setOutput(data.notebook_html || '');
      setMessageHistory(data.message_history ?? []);
      setInput('');
      setExecutionMode('done');
      if (data.session_id) {
        setSessionId(data.session_id);
      } else {
        setSessionId(null);
      }
      if (notebookId) {
        queryClient.invalidateQueries({ queryKey: ['notebook', notebookId] });
        queryClient.invalidateQueries({ queryKey: ['notebookContent', notebookId] });
      }
    },
  });

  const handleClearNotebook = async () => {
    if (!notebookId || resetMutation.isPending) {
      return;
    }
    setShowResetModal(true);
  };

  const confirmResetNotebook = async () => {
    try {
      await resetMutation.mutateAsync();
    } catch (error) {
      console.error('Failed to reset notebook:', error);
    } finally {
      setShowResetModal(false);
    }
  };

  const cancelResetNotebook = () => {
    setShowResetModal(false);
  };

  const handleExport = async (format: NotebookExportFormat) => {
    if (!notebookId || exportingFormat) {
      return;
    }

    try {
      setExportError(null);
      setExportingFormat(format);
      const result = await notebookAPI.export(notebookId, format);
      const blob = result.blob instanceof Blob ? result.blob : new Blob([result.blob], { type: result.contentType });
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = result.filename || `notebook.${format}`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      window.URL.revokeObjectURL(url);
    } catch (error) {
      console.error('Failed to export notebook:', error);
      setExportError('Failed to export notebook. Please try again.');
    } finally {
      setExportingFormat(null);
    }
  };

  useEffect(() => {
    if (!notebookContent || executionMode !== 'done') {
      return;
    }

    setOutput(notebookContent.notebook_html || '');
    setMessageHistory(notebookContent.message_history ?? []);
    if (notebookContent.session_id) {
      setSessionId(notebookContent.session_id);
      wsSessionRef.current = notebookContent.session_id;
      
      // Auto-connect WebSocket and restore session for existing notebooks
      ensureWebSocket(notebookContent.session_id)
        .then(() => {
          // After WebSocket connects, restore the session by re-executing all code cells
          if (notebookId && notebookContent.notebook_json?.cells) {
            const codeCells = notebookContent.notebook_json.cells.filter(
              (cell: any) => cell.cell_type === 'code' && cell.source
            );
            
            if (codeCells.length > 0) {
              console.log(`[RESTORE] Re-executing ${codeCells.length} code cells to restore state`);
              
              aiAPI.restoreSession({
                notebook_id: notebookId,
                provider: provider,
                model: model,
                session_id: notebookContent.session_id,
              }).then((result) => {
                console.log(`[RESTORE] Session restored: ${result.cells_executed} cells executed`);
              }).catch((err) => {
                console.error('[RESTORE] Failed to restore session:', err);
              });
            }
          }
        })
        .catch((err: Error) => {
          console.error('Failed to establish WebSocket connection:', err);
        });
    }
  }, [notebookContent, executionMode, ensureWebSocket, notebookId, provider, model]);

  const isWebSocketConnected = Boolean(wsRef.current && wsRef.current.readyState === WebSocket.OPEN);
  const hasSession = Boolean(sessionId);
  
  // Status: connected > session exists > not ready
  const sandboxStatus = isWebSocketConnected 
    ? 'connected' 
    : hasSession 
    ? 'session' 
    : 'not_ready';

  return (
    <div className="min-h-screen bg-gray-50">
      {/* Header */}
      <header className="bg-white border-b sticky top-0 z-30">
        <div className="max-w-7xl mx-auto px-4 py-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-4">
              <Link to="/" className="text-gray-600 hover:text-gray-900">
                ← Back
              </Link>
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-2xl">📓</span>
                  <h1 className="text-xl font-bold">{notebook?.name}</h1>
                </div>
                {notebook && (
                  <div className="text-xs text-gray-500 mt-1">
                    Created: {formatDateTime(notebook.created_at)} • 
                    Updated: {formatDateTime(notebook.updated_at)}
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-4 py-8">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Main Content - Notebook Output & Input */}
          <div className="lg:col-span-9 space-y-6">
            {/* Notebook Context Card */}
            <div className="bg-gradient-to-r from-blue-50 to-indigo-50 border-l-4 border-blue-500 rounded-lg p-6">
              <div className="flex items-start gap-4">
                <div className="text-4xl">🚀</div>
                <div className="flex-1">
                  <h2 className="text-lg font-semibold text-gray-900 mb-1">
                    Working on: {notebook?.name}
                  </h2>
                  <p className="text-sm text-gray-700">
                    Use the AI agent below to analyze data, create visualizations, and execute code for this notebook.
                  </p>
                </div>
              </div>
            </div>

            {/* Notebook Output */}
            {output && (
              <div className="bg-white rounded-lg shadow-sm">
                <div className="border-b px-6 py-3 flex items-center justify-between gap-3">
                  <h2 className="font-semibold text-gray-900">Notebook Output</h2>
                  <div className="flex items-center gap-3">
                    <span
                      className={`inline-flex items-center gap-2 rounded-full px-3 py-1 text-xs font-medium ${
                        sandboxStatus === 'connected'
                          ? 'bg-emerald-50 text-emerald-700'
                          : sandboxStatus === 'session'
                          ? 'bg-blue-50 text-blue-700'
                          : 'bg-amber-50 text-amber-700'
                      }`}
                    >
                      <span
                        className={`block h-2.5 w-2.5 rounded-full ${
                          sandboxStatus === 'connected'
                            ? 'bg-emerald-500'
                            : sandboxStatus === 'session'
                            ? 'bg-blue-500'
                            : 'bg-amber-500'
                        }`}
                      />
                      {sandboxStatus === 'connected'
                        ? 'Sandbox online'
                        : sandboxStatus === 'session'
                        ? 'Session ready'
                        : 'Sandbox not ready'}
                    </span>

                    <div className="relative">
                      <button
                        onClick={() => setShowExportMenu(!showExportMenu)}
                        disabled={!notebookId || !!exportingFormat}
                        className="inline-flex items-center gap-2 px-3 py-1.5 text-sm font-medium text-blue-600 bg-blue-50 border border-blue-200 rounded-md hover:bg-blue-100 disabled:opacity-50 disabled:cursor-not-allowed"
                      >
                        {exportingFormat ? (
                          <>
                            <div className="w-3.5 h-3.5 border-2 border-blue-600 border-t-transparent rounded-full animate-spin" />
                            Exporting...
                          </>
                        ) : (
                          <>
                            <span>⬇️</span>
                            Export
                            <span className="text-xs">▾</span>
                          </>
                        )}
                      </button>
                      {showExportMenu && !exportingFormat && (
                        <>
                          <div
                            className="fixed inset-0 z-10"
                            onClick={() => setShowExportMenu(false)}
                          />
                          <div className="absolute right-0 mt-1 w-48 bg-white rounded-md shadow-lg border border-gray-200 z-20">
                            <div className="py-1">
                              {(['ipynb', 'py', 'pdf'] as NotebookExportFormat[]).map((format) => {
                                const label =
                                  format === 'ipynb'
                                    ? 'Jupyter Notebook (.ipynb)'
                                    : format === 'py'
                                    ? 'Python Script (.py)'
                                    : 'PDF Document (.pdf)';
                                return (
                                  <button
                                    key={format}
                                    onClick={() => {
                                      setShowExportMenu(false);
                                      handleExport(format);
                                    }}
                                    className="w-full text-left px-4 py-2 text-sm text-gray-700 hover:bg-gray-100 flex items-center gap-2"
                                  >
                                    <span>⬇️</span>
                                    {label}
                                  </button>
                                );
                              })}
                            </div>
                          </div>
                        </>
                      )}
                    </div>

                    <button
                      onClick={handleClearNotebook}
                      disabled={resetMutation.isPending || executeMutation.isPending}
                      className="inline-flex items-center gap-2 px-3 py-1.5 text-sm font-medium text-red-600 bg-red-50 border border-red-200 rounded-md hover:bg-red-100 disabled:opacity-50 disabled:cursor-not-allowed"
                    >
                      <span>🧹</span>
                      Clear
                    </button>
                  </div>
                </div>
                <div className="p-6">
                  <NotebookRenderer html={output} mode={executionMode} />
                  {exportError && (
                    <div className="mt-4 bg-red-50 border border-red-200 text-red-800 px-4 py-3 rounded-lg">
                      <strong>Error:</strong> {exportError}
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* Input Card */}
            <div className="bg-white rounded-lg shadow-sm">
              <div className="border-b px-6 py-3 flex items-center justify-between gap-3">
                <h2 className="font-semibold text-gray-900">AI Agent Input</h2>
                <button
                  onClick={handleClearNotebook}
                  disabled={resetMutation.isPending || executeMutation.isPending}
                  className="inline-flex items-center gap-2 px-3 py-1.5 text-sm font-medium text-red-600 bg-red-50 border border-red-200 rounded-md hover:bg-red-100 disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  🧹 Clear notebook
                </button>
              </div>
              <div className="p-6 space-y-4">
                <div>
                  <label className="block text-sm font-medium mb-2">
                    What would you like to do?
                  </label>
                  <textarea
                    value={input}
                    onChange={(e) => setInput(e.target.value)}
                    onKeyDown={handleKeyDown}
                    className="w-full px-4 py-3 border rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                    rows={6}
                    placeholder="Describe your data analysis task... (Press Ctrl+Enter to execute)"
                    disabled={executeMutation.isPending}
                  />
                  <p className="text-xs text-gray-500 mt-2">
                    💡 Tip: Press Ctrl+Enter (Cmd+Enter on Mac) to execute
                  </p>
                </div>

                {/* File Upload */}
                <AttachmentUploader
                  attachments={attachments}
                  onUpload={async (files: File[]) => {
                    await uploadMutation.mutateAsync(files);
                  }}
                  onRemove={async (uploadId: string) => {
                    await removeMutation.mutateAsync(uploadId);
                  }}
                  disabled={
                    executeMutation.isPending ||
                    uploadMutation.isPending ||
                    removeMutation.isPending ||
                    isLoadingAttachments ||
                    !notebookId
                  }
                  isUploading={uploadMutation.isPending}
                />

                {/* Error Display */}
                {executeMutation.error && (
                  <div className="bg-red-50 border border-red-200 text-red-800 px-4 py-3 rounded-lg">
                    <strong>Error:</strong> {(executeMutation.error as Error).message}
                  </div>
                )}

                {/* Execute Button */}
                <button
                  onClick={handleExecute}
                  disabled={executeMutation.isPending || !input.trim()}
                  className="w-full px-6 py-3 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed font-medium flex items-center justify-center gap-2"
                >
                  {executeMutation.isPending ? (
                    <>
                      <div className="w-5 h-5 border-2 border-white border-t-transparent rounded-full animate-spin"></div>
                      Executing...
                    </>
                  ) : (
                    <>
                      <span>▶️</span>
                      Execute with AI
                    </>
                  )}
                </button>
              </div>
            </div>
          </div>

          {/* Sidebar - AI Configuration */}
          <div className="lg:col-span-3 space-y-6">
            <div className="bg-white rounded-lg shadow-sm p-6 sticky top-24" style={{ minWidth: '280px' }}>
              <h3 className="font-semibold text-gray-900 mb-4">AI Configuration</h3>
              
              <AIProviderSelector
                provider={provider}
                model={model}
                credentialId={credentialId}
                onProviderChange={setProvider}
                onModelChange={setModel}
                onCredentialChange={setCredentialId}
                onManageCredentials={() => setShowCredentialManager(true)}
              />

              <div className="mt-6 pt-6 border-t">
                <h4 className="text-sm font-medium mb-2">Quick Tips</h4>
                <ul className="text-xs text-gray-600 space-y-2">
                  <li>• Upload CSV/Excel files for data analysis</li>
                  <li>• Ask for visualizations and charts</li>
                  <li>• Code executes in a Jupyter environment</li>
                  <li>• All common data science packages available</li>
                </ul>
              </div>
            </div>
          </div>
        </div>
      </main>

      {/* Credential Manager Modal */}
      {showCredentialManager && (
        <CredentialManager
          onClose={() => setShowCredentialManager(false)}
          currentProvider={provider}
        />
      )}

      <ConfirmResetModal
        open={showResetModal}
        onConfirm={confirmResetNotebook}
        onCancel={cancelResetNotebook}
        isBusy={resetMutation.isPending}
      />
    </div>
  );
}
