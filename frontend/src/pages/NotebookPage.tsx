import { useEffect, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { attachmentAPI, notebookAPI } from '@/lib/api';
import { formatDateTime } from '@/lib/utils';
import type { AIExecuteRequest, AttachmentDescriptor } from '@/types';
import type { KeyboardEvent as ReactKeyboardEvent } from 'react';
import AIProviderSelector from '@/components/notebook/AIProviderSelector';
import CredentialManager from '@/components/notebook/CredentialManager';
import NotebookRenderer from '@/components/notebook/NotebookRenderer';
import AttachmentUploader from '@/components/notebook/AttachmentUploader';

export default function NotebookPage() {
  const { notebookId } = useParams<{ notebookId: string }>();
  
  // UI State
  const [showCredentialManager, setShowCredentialManager] = useState(false);
  const [attachments, setAttachments] = useState<AttachmentDescriptor[]>([]);
  
  // AI Configuration State
  const [provider, setProvider] = useState('openai');
  const [model, setModel] = useState('gpt-4o-mini');
  const [credentialId, setCredentialId] = useState<string>('');
  
  // Execution State
  const [input, setInput] = useState('');
  const [output, setOutput] = useState('');
  const [executionMode, setExecutionMode] = useState<'generating' | 'executing' | 'done'>('done');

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

  const executeMutation = useMutation<unknown, Error, AIExecuteRequest>({
    mutationFn: async (data: AIExecuteRequest) => {
      return new Promise((resolve, reject) => {
        const ws = new WebSocket(`ws://localhost:8000/api/ai/ws/${Date.now()}`);
        
        ws.onopen = () => {
          console.log('WebSocket connected');
          ws.send(JSON.stringify({
            user_input: data.user_input,
            provider: data.provider,
            model: data.model,
            credential_id: data.credential_id,
            notebook_id: data.notebook_id,
            attachment_keys: data.attachment_keys,
          }));
        };
        
        ws.onmessage = (event: MessageEvent) => {
          const message = JSON.parse(event.data) as {
            type: 'notebook_update' | 'done' | 'error';
            data: { notebook_html?: string; mode?: string; message?: string };
          };
          console.log('WebSocket message:', message.type);
          
          if (message.type === 'notebook_update') {
            // Live update - show notebook as it's being created
            setOutput(message.data.notebook_html || '');
            const mode = message.data.mode as 'generating' | 'executing' | 'done' | undefined;
            setExecutionMode(mode || 'generating');
          } else if (message.type === 'done') {
            // Final result
            setOutput(message.data.notebook_html || '');
            setExecutionMode('done');
            ws.close();
            resolve(message.data);
          } else if (message.type === 'error') {
            setExecutionMode('done');
            ws.close();
            reject(new Error(message.data.message || 'Unknown error'));
          }
        };
        
        ws.onerror = (error: Event) => {
          console.error('WebSocket error:', error);
          setExecutionMode('done');
          reject(new Error('WebSocket connection failed'));
        };
        
        ws.onclose = () => {
          console.log('WebSocket closed');
        };
      });
    },
    onMutate: () => {
      setExecutionMode('generating');
      setOutput('');
    },
    onSuccess: () => {
      setInput('');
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
    });
  };

  const handleKeyDown = (e: ReactKeyboardEvent<HTMLTextAreaElement>) => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
      handleExecute();
    }
  };

  useEffect(() => {
    if (executionMode !== 'done') {
      return;
    }
    if (notebookContent?.notebook_html) {
      setOutput(notebookContent.notebook_html);
    } else if (!notebookContent?.notebook_html) {
      setOutput('');
    }
  }, [notebookContent, executionMode]);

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
                <div className="border-b px-6 py-3">
                  <h2 className="font-semibold text-gray-900">Notebook Output</h2>
                </div>
                <div className="p-6">
                  <NotebookRenderer html={output} mode={executionMode} />
                </div>
              </div>
            )}

            {/* Input Card */}
            <div className="bg-white rounded-lg shadow-sm">
              <div className="border-b px-6 py-3">
                <h2 className="font-semibold text-gray-900">AI Agent Input</h2>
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
                  onUpload={async (files) => {
                    await uploadMutation.mutateAsync(files);
                  }}
                  onRemove={async (uploadId) => {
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
    </div>
  );
}
