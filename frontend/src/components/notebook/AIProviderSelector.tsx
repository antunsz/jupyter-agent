import { useEffect } from 'react';
import { useQuery } from '@tanstack/react-query';
import { aiAPI, credentialAPI } from '@/lib/api';

const PROVIDER_MODELS: Record<string, string[]> = {
  openai: ['gpt-4o', 'gpt-4o-mini', 'gpt-4-turbo', 'gpt-3.5-turbo'],
  anthropic: ['claude-3-5-sonnet-20241022', 'claude-3-5-haiku-20241022', 'claude-3-opus-20240229'],
  google: ['gemini-2.0-flash-exp', 'gemini-1.5-pro', 'gemini-1.5-flash'],
  cohere: ['command-r-plus', 'command-r', 'command'],
  huggingface: ['Qwen/Qwen2.5-Coder-32B-Instruct', 'meta-llama/Llama-3.3-70B-Instruct'],
  ollama: ['llama3.2', 'qwen2.5-coder', 'deepseek-r1'],
  azure: ['gpt-4o', 'gpt-4-turbo'],
};

interface AIProviderSelectorProps {
  provider: string;
  model: string;
  credentialId?: string;
  onProviderChange: (provider: string) => void;
  onModelChange: (model: string) => void;
  onCredentialChange: (credentialId: string) => void;
  onManageCredentials: () => void;
}

export default function AIProviderSelector({
  provider,
  model,
  credentialId,
  onProviderChange,
  onModelChange,
  onCredentialChange,
  onManageCredentials,
}: AIProviderSelectorProps) {
  const { data: providers } = useQuery({
    queryKey: ['aiProviders'],
    queryFn: aiAPI.listProviders,
  });

  const { data: credentials } = useQuery({
    queryKey: ['credentials', provider],
    queryFn: () => credentialAPI.list(provider),
  });

  const availableModels = PROVIDER_MODELS[provider] || [];

  // Auto-select default credential when provider changes
  useEffect(() => {
    if (credentials && credentials.length > 0) {
      const defaultCred = credentials.find((c) => c.is_default);
      if (defaultCred) {
        onCredentialChange(defaultCred.id);
      } else {
        onCredentialChange(credentials[0].id);
      }
    }
  }, [provider, credentials]);

  // Auto-select first model when provider changes
  useEffect(() => {
    if (availableModels.length > 0 && !availableModels.includes(model)) {
      onModelChange(availableModels[0]);
    }
  }, [provider]);

  return (
    <div className="space-y-4">
      <div>
        <label className="block text-sm font-medium mb-2">AI Provider</label>
        <select
          value={provider}
          onChange={(e) => onProviderChange(e.target.value)}
          className="w-full px-3 py-2 border rounded-lg"
        >
          {providers?.map((p) => (
            <option key={p.name} value={p.name}>
              {p.display_name}
            </option>
          ))}
        </select>
      </div>

      <div>
        <label className="block text-sm font-medium mb-2">Model</label>
        <select
          value={model}
          onChange={(e) => onModelChange(e.target.value)}
          className="w-full px-3 py-2 border rounded-lg"
        >
          {availableModels.map((m) => (
            <option key={m} value={m}>
              {m}
            </option>
          ))}
        </select>
      </div>

      <div>
        <div className="flex justify-between items-center mb-2">
          <label className="block text-sm font-medium">Credential</label>
          <button
            onClick={onManageCredentials}
            className="text-xs text-blue-600 hover:text-blue-800"
          >
            ⚙️ Manage
          </button>
        </div>
        
        {credentials && credentials.length > 0 ? (
          <select
            value={credentialId || ''}
            onChange={(e) => onCredentialChange(e.target.value)}
            className="w-full px-3 py-2 border rounded-lg"
          >
            {credentials.map((cred) => (
              <option key={cred.id} value={cred.id}>
                {cred.name} {cred.is_default ? '(default)' : ''}
              </option>
            ))}
          </select>
        ) : (
          <div className="text-sm text-gray-500 p-3 bg-yellow-50 border border-yellow-200 rounded-lg">
            No credentials for {provider}.{' '}
            <button
              onClick={onManageCredentials}
              className="text-blue-600 hover:underline font-medium"
            >
              Add one now
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
