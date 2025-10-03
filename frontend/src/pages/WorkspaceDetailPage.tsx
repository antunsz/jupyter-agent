import { useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { workspaceAPI, notebookAPI } from '@/lib/api';
import { formatDate } from '@/lib/utils';
import type { NotebookCreate } from '@/types';

export default function WorkspaceDetailPage() {
  const { workspaceId } = useParams<{ workspaceId: string }>();
  const queryClient = useQueryClient();
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [newNotebook, setNewNotebook] = useState<NotebookCreate>({ name: '' });

  const { data: workspace } = useQuery({
    queryKey: ['workspace', workspaceId],
    queryFn: () => workspaceAPI.get(workspaceId!),
    enabled: !!workspaceId,
  });

  const { data: notebooks } = useQuery({
    queryKey: ['notebooks', workspaceId],
    queryFn: () => notebookAPI.list(workspaceId!),
    enabled: !!workspaceId,
  });

  const createMutation = useMutation({
    mutationFn: (data: NotebookCreate) => notebookAPI.create(workspaceId!, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['notebooks', workspaceId] });
      setShowCreateModal(false);
      setNewNotebook({ name: '' });
    },
  });

  return (
    <div className="min-h-screen bg-gray-50">
      <header className="bg-white border-b">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-4">
          <div className="flex items-center gap-4">
            <Link to="/" className="text-gray-600 hover:text-gray-900">← Back</Link>
            <div>
              <h1 className="text-2xl font-bold">{workspace?.name}</h1>
              <p className="text-sm text-gray-600">{workspace?.description}</p>
            </div>
          </div>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <div className="flex justify-between items-center mb-6">
          <h2 className="text-xl font-semibold">Notebooks</h2>
          <button
            onClick={() => setShowCreateModal(true)}
            className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700"
          >
            + New Notebook
          </button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {notebooks?.map((notebook) => (
            <Link
              key={notebook.id}
              to={`/notebook/${notebook.id}`}
              className="bg-white rounded-lg p-6 border hover:border-blue-400 hover:shadow-lg transition-all"
            >
              <div className="flex items-start justify-between mb-4">
                <span className="text-3xl">📓</span>
              </div>
              <h3 className="font-semibold text-lg mb-2">{notebook.name}</h3>
              <div className="text-xs text-gray-500">
                <div>Created: {formatDate(notebook.created_at)}</div>
                <div>Updated: {formatDate(notebook.updated_at)}</div>
              </div>
            </Link>
          ))}
        </div>

        {showCreateModal && (
          <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4">
            <div className="bg-white rounded-xl max-w-md w-full p-6">
              <h3 className="text-xl font-bold mb-4">Create New Notebook</h3>
              <form onSubmit={(e) => { e.preventDefault(); createMutation.mutate(newNotebook); }}>
                <input
                  type="text"
                  value={newNotebook.name}
                  onChange={(e) => setNewNotebook({ name: e.target.value })}
                  className="w-full px-3 py-2 border rounded-lg mb-4"
                  placeholder="Notebook name"
                  required
                />
                <div className="flex gap-2 justify-end">
                  <button
                    type="button"
                    onClick={() => setShowCreateModal(false)}
                    className="px-4 py-2 text-gray-700"
                  >
                    Cancel
                  </button>
                  <button type="submit" className="px-4 py-2 bg-blue-600 text-white rounded-lg">
                    Create
                  </button>
                </div>
              </form>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
