import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { credentialAPI } from '@/lib/api';
import type { CredentialCreate } from '@/types';

const AI_PROVIDERS = [
  { value: 'openai', label: 'OpenAI' },
  { value: 'anthropic', label: 'Anthropic (Claude)' },
  { value: 'google', label: 'Google (Gemini)' },
  { value: 'cohere', label: 'Cohere' },
  { value: 'huggingface', label: 'Hugging Face' },
  { value: 'ollama', label: 'Ollama (Local)' },
  { value: 'azure', label: 'Azure OpenAI' },
];

interface CredentialManagerProps {
  onClose: () => void;
  currentProvider?: string;
}

export default function CredentialManager({ onClose, currentProvider }: CredentialManagerProps) {
  const [activeTab, setActiveTab] = useState<'list' | 'add'>('list');
  const [formData, setFormData] = useState<CredentialCreate>({
    name: '',
    provider: currentProvider || 'openai',
    api_key: '',
    base_url: '',
    is_default: false,
  });

  const queryClient = useQueryClient();

  // Fetch credentials
  const { data: credentials, isLoading } = useQuery({
    queryKey: ['credentials'],
    queryFn: () => credentialAPI.list(),
  });

  // Create credential mutation
  const createMutation = useMutation({
    mutationFn: credentialAPI.create,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['credentials'] });
      setFormData({
        name: '',
        provider: currentProvider || 'openai',
        api_key: '',
        base_url: '',
        is_default: false,
      });
      setActiveTab('list');
    },
  });

  // Delete credential mutation
  const deleteMutation = useMutation({
    mutationFn: credentialAPI.delete,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['credentials'] });
    },
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    createMutation.mutate(formData);
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50">
      <div className="bg-white rounded-xl max-w-2xl w-full max-h-[90vh] overflow-hidden flex flex-col">
        {/* Header */}
        <div className="p-6 border-b flex justify-between items-center">
          <h2 className="text-2xl font-bold">⚙️ Manage API Credentials</h2>
          <button
            onClick={onClose}
            className="text-gray-500 hover:text-gray-700 text-2xl"
          >
            ✖️
          </button>
        </div>

        {/* Tabs */}
        <div className="flex border-b">
          <button
            onClick={() => setActiveTab('list')}
            className={`px-6 py-3 font-medium ${
              activeTab === 'list'
                ? 'border-b-2 border-blue-600 text-blue-600'
                : 'text-gray-600 hover:text-gray-900'
            }`}
          >
            My Credentials ({credentials?.length || 0})
          </button>
          <button
            onClick={() => setActiveTab('add')}
            className={`px-6 py-3 font-medium ${
              activeTab === 'add'
                ? 'border-b-2 border-blue-600 text-blue-600'
                : 'text-gray-600 hover:text-gray-900'
            }`}
          >
            Add New
          </button>
        </div>

        {/* Content */}
        <div className="flex-1 overflow-y-auto p-6">
          {activeTab === 'list' && (
            <div className="space-y-4">
              {isLoading && <div className="text-center py-8">Loading credentials...</div>}
              
              {credentials && credentials.length === 0 && (
                <div className="text-center py-12 text-gray-500">
                  <div className="text-6xl mb-4">🔑</div>
                  <p className="text-lg">No credentials saved yet</p>
                  <p className="text-sm">Add your first API credential to get started</p>
                </div>
              )}

              {credentials?.map((cred) => (
                <div
                  key={cred.id}
                  className="border rounded-lg p-4 hover:shadow-md transition-shadow"
                >
                  <div className="flex justify-between items-start">
                    <div className="flex-1">
                      <div className="flex items-center gap-2 mb-2">
                        <h3 className="font-semibold text-lg">{cred.name}</h3>
                        {cred.is_default && (
                          <span className="bg-blue-100 text-blue-800 text-xs px-2 py-1 rounded">
                            Default
                          </span>
                        )}
                      </div>
                      <div className="text-sm text-gray-600 space-y-1">
                        <div>
                          <span className="font-medium">Provider:</span>{' '}
                          {AI_PROVIDERS.find((p) => p.value === cred.provider)?.label || cred.provider}
                        </div>
                        {cred.base_url && (
                          <div>
                            <span className="font-medium">Base URL:</span> {cred.base_url}
                          </div>
                        )}
                        <div className="text-xs text-gray-500">
                          Added: {new Date(cred.created_at).toLocaleDateString()}
                        </div>
                      </div>
                    </div>
                    <button
                      onClick={() => {
                        if (confirm(`Delete credential "${cred.name}"?`)) {
                          deleteMutation.mutate(cred.id);
                        }
                      }}
                      className="text-red-600 hover:text-red-800 px-3 py-1 rounded hover:bg-red-50"
                    >
                      Delete
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}

          {activeTab === 'add' && (
            <form onSubmit={handleSubmit} className="space-y-6">
              <div>
                <label className="block text-sm font-medium mb-2">
                  Credential Name *
                </label>
                <input
                  type="text"
                  value={formData.name}
                  onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                  className="w-full px-3 py-2 border rounded-lg"
                  placeholder="My OpenAI Key"
                  required
                />
                <p className="text-xs text-gray-500 mt-1">
                  Give this credential a name for easy identification
                </p>
              </div>

              <div>
                <label className="block text-sm font-medium mb-2">Provider *</label>
                <select
                  value={formData.provider}
                  onChange={(e) => setFormData({ ...formData, provider: e.target.value })}
                  className="w-full px-3 py-2 border rounded-lg"
                  required
                >
                  {AI_PROVIDERS.map((provider) => (
                    <option key={provider.value} value={provider.value}>
                      {provider.label}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-sm font-medium mb-2">API Key *</label>
                <input
                  type="password"
                  value={formData.api_key}
                  onChange={(e) => setFormData({ ...formData, api_key: e.target.value })}
                  className="w-full px-3 py-2 border rounded-lg font-mono"
                  placeholder="sk-..."
                  required
                />
              </div>

              <div>
                <label className="block text-sm font-medium mb-2">
                  Base URL (Optional)
                </label>
                <input
                  type="text"
                  value={formData.base_url || ''}
                  onChange={(e) => setFormData({ ...formData, base_url: e.target.value })}
                  className="w-full px-3 py-2 border rounded-lg"
                  placeholder="https://api.openai.com/v1"
                />
                <p className="text-xs text-gray-500 mt-1">
                  For custom endpoints (Azure, Ollama, etc.)
                </p>
              </div>

              <div className="flex items-center gap-2">
                <input
                  type="checkbox"
                  id="is_default"
                  checked={formData.is_default}
                  onChange={(e) => setFormData({ ...formData, is_default: e.target.checked })}
                  className="w-4 h-4"
                />
                <label htmlFor="is_default" className="text-sm">
                  Set as default for this provider
                </label>
              </div>

              {createMutation.error && (
                <div className="bg-red-50 border border-red-200 text-red-800 px-4 py-3 rounded">
                  {(createMutation.error as Error).message}
                </div>
              )}

              <div className="flex gap-3 justify-end pt-4 border-t">
                <button
                  type="button"
                  onClick={() => setActiveTab('list')}
                  className="px-4 py-2 text-gray-700 hover:bg-gray-100 rounded-lg"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={createMutation.isPending}
                  className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50"
                >
                  {createMutation.isPending ? 'Saving...' : 'Save Credential'}
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
