import { useEffect } from 'react';
import { useQuery } from '@tanstack/react-query';
import { aiAPI, credentialAPI } from '@/lib/api';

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

  const { data: modelResponse } = useQuery({
    queryKey: ['aiModels', provider],
    queryFn: () => aiAPI.listModels(provider),
    enabled: Boolean(provider),
  });

  const availableModels = modelResponse?.models ?? [];

  // Auto-select default credential when provider changes
  useEffect(() => {
    if (!credentials || credentials.length === 0) {
      return;
    }
    const defaultCred = credentials.find((c) => c.is_default) ?? credentials[0];
    if (defaultCred.id !== credentialId) {
      onCredentialChange(defaultCred.id);
    }
  }, [provider, credentials, credentialId, onCredentialChange]);

  // Auto-select first model when provider changes
  useEffect(() => {
    if (availableModels.length === 0) {
      return;
    }
    if (!availableModels.includes(model)) {
      onModelChange(availableModels[0]);
    }
  }, [provider, availableModels, model, onModelChange]);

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
