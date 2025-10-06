import { useRef, useState, type ChangeEvent, type FormEvent, type MouseEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { workspaceAPI } from '@/lib/api';
import { useAuth } from '@/hooks/useAuth';
import { formatDate } from '@/lib/utils';
import type { Workspace, WorkspaceCreate, WorkspaceUpdate } from '@/types';
import { DEFAULT_ACCENT, getReadableTextColor, resolveAccentColor, toRgba } from '@/lib/colors';
import { Folder } from 'lucide-react';

const ACTION_BUTTON_CLASSES =
  'inline-flex h-9 w-9 items-center justify-center rounded-full bg-white/90 shadow hover:bg-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-500';

export default function DashboardPage() {
  const { user, logout } = useAuth();
  const queryClient = useQueryClient();

  const [showCreateModal, setShowCreateModal] = useState(false);
  const [newWorkspace, setNewWorkspace] = useState<WorkspaceCreate>({
    name: '',
    description: '',
    color: 'default',
  });

  const [editingWorkspace, setEditingWorkspace] = useState<Workspace | null>(null);
  const [editWorkspaceForm, setEditWorkspaceForm] = useState<{ name: string; description: string; color: string }>(
    {
      name: '',
      description: '',
      color: 'default',
    },
  );

  const colorInputsRef = useRef<Record<string, HTMLInputElement | null>>({});

  const { data: workspaces, isLoading } = useQuery({
    queryKey: ['workspaces'],
    queryFn: workspaceAPI.list,
  });

  const createMutation = useMutation({
    mutationFn: workspaceAPI.create,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['workspaces'] });
      setShowCreateModal(false);
      setNewWorkspace({ name: '', description: '', color: 'default' });
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, data }: { id: string; data: WorkspaceUpdate }) => workspaceAPI.update(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['workspaces'] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: workspaceAPI.delete,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['workspaces'] });
    },
  });

  const openEditModal = (workspace: Workspace) => {
    setEditingWorkspace(workspace);
    setEditWorkspaceForm({
      name: workspace.name,
      description: workspace.description ?? '',
      color: workspace.color ?? 'default',
    });
  };

  const closeEditModal = () => {
    setEditingWorkspace(null);
    setEditWorkspaceForm({ name: '', description: '', color: 'default' });
  };

  const handleWorkspaceColorChange = (workspaceId: string, color: string) => {
    if (!color) {
      return;
    }

    updateMutation.mutate({ id: workspaceId, data: { color } });
  };

  const confirmDeleteWorkspace = (workspace: Workspace) => {
    if (window.confirm(`Delete workspace "${workspace.name}"? This will remove all notebooks inside.`)) {
      deleteMutation.mutate(workspace.id);
    }
  };

  return (
    <div className="min-h-screen bg-gray-50">
      <header className="bg-white border-b border-gray-200">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
          <div className="flex items-center">
            <span className="mr-2 text-2xl">📓</span>
            <h1 className="text-xl font-bold text-gray-900">Jupyter Agent</h1>
          </div>
          <div className="flex items-center gap-4">
            <span className="text-sm text-gray-600">Welcome, {user?.username}</span>
            <button
              onClick={() => logout()}
              className="rounded-md px-4 py-2 text-sm text-gray-700 hover:text-gray-900 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-500"
            >
              Logout
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
        <div className="mb-8 flex items-center justify-between">
          <h2 className="text-3xl font-bold text-gray-900">Your Workspaces</h2>
          <button
            onClick={() => setShowCreateModal(true)}
            className="flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-white shadow-sm transition hover:bg-blue-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-500"
          >
            <span>+</span>
            New Workspace
          </button>
        </div>

        {isLoading ? (
          <div className="py-12 text-center text-gray-500">Loading...</div>
        ) : workspaces && workspaces.length > 0 ? (
          <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3">
            {workspaces.map((workspace) => {
              const accent = resolveAccentColor(workspace.color);
              const badgeBackground = toRgba(accent, 0.18);
              const badgeShadow = toRgba(accent, 0.25);

              return (
                <div
                  key={workspace.id}
                  className="group relative rounded-xl border-2 border-gray-200 bg-white transition-all hover:shadow-lg"
                  style={{ borderColor: toRgba(accent, 0.35) }}
                >
                  <Link to={`/workspace/${workspace.id}`} className="block p-6">
                    <div className="flex items-start gap-4">
                      <div
                        className="flex h-12 w-12 items-center justify-center rounded-lg"
                        style={{
                          backgroundColor: badgeBackground,
                          color: getReadableTextColor(accent),
                          boxShadow: `0 4px 12px ${badgeShadow}`,
                        }}
                      >
                        <Folder className="h-6 w-6" aria-hidden="true" />
                      </div>
                      <div>
                        <h3 className="text-lg font-semibold text-gray-900">{workspace.name}</h3>
                        <p className="text-sm text-gray-600">
                          {workspace.description?.trim() ? workspace.description : 'No description'}
                        </p>
                      </div>
                    </div>
                    <div className="mt-6 flex items-center justify-between text-xs text-gray-500">
                      <span>{workspace.notebook_count} notebooks</span>
                      <span>{formatDate(workspace.updated_at)}</span>
                    </div>
                  </Link>

                  <div className="absolute top-4 right-4 flex gap-2 text-base opacity-100 transition-opacity md:opacity-0 md:group-hover:opacity-100">
                    <input
                      type="color"
                      aria-label={`Select color for ${workspace.name}`}
                      ref={(node) => {
                        if (node) {
                          colorInputsRef.current[workspace.id] = node;
                        } else {
                          delete colorInputsRef.current[workspace.id];
                        }
                      }}
                      value={accent}
                      onChange={(event: ChangeEvent<HTMLInputElement>) => {
                        event.stopPropagation();
                        handleWorkspaceColorChange(workspace.id, event.target.value);
                      }}
                      className="sr-only"
                    />
                    <button
                      type="button"
                      onClick={(event: MouseEvent<HTMLButtonElement>) => {
                        event.preventDefault();
                        event.stopPropagation();
                        colorInputsRef.current[workspace.id]?.click();
                      }}
                      className={ACTION_BUTTON_CLASSES}
                      title="Change color"
                    >
                      🎨
                    </button>
                    <button
                      type="button"
                      onClick={(event: MouseEvent<HTMLButtonElement>) => {
                        event.preventDefault();
                        event.stopPropagation();
                        openEditModal(workspace);
                      }}
                      className={ACTION_BUTTON_CLASSES}
                      title="Edit workspace"
                    >
                      ✏️
                    </button>
                    <button
                      type="button"
                      onClick={(event: MouseEvent<HTMLButtonElement>) => {
                        event.preventDefault();
                        event.stopPropagation();
                        confirmDeleteWorkspace(workspace);
                      }}
                      className={ACTION_BUTTON_CLASSES}
                      title="Delete workspace"
                    >
                      🗑️
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        ) : (
          <div className="rounded-xl border-2 border-dashed border-gray-300 bg-white py-20 text-center">
            <span className="mb-4 block text-6xl">📓</span>
            <h3 className="mb-2 text-xl font-semibold text-gray-900">Create Your First Workspace</h3>
            <p className="mb-6 text-gray-600">Get started by creating a workspace for your projects</p>
            <button
              onClick={() => setShowCreateModal(true)}
              className="rounded-lg bg-blue-600 px-6 py-3 text-white shadow-sm transition hover:bg-blue-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-500"
            >
              Create Workspace
            </button>
          </div>
        )}

        {showCreateModal && (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
            <div className="w-full max-w-md rounded-xl bg-white p-6">
              <h3 className="mb-4 text-xl font-bold">Create New Workspace</h3>
              <form
                onSubmit={(event: FormEvent<HTMLFormElement>) => {
                  event.preventDefault();
                  createMutation.mutate({
                    ...newWorkspace,
                    name: newWorkspace.name.trim(),
                    description: newWorkspace.description?.trim() || undefined,
                  });
                }}
              >
                <div className="space-y-4">
                  <div>
                    <label className="mb-2 block text-sm font-medium">Name</label>
                    <input
                      type="text"
                      value={newWorkspace.name}
                      onChange={(event: ChangeEvent<HTMLInputElement>) =>
                        setNewWorkspace((prev) => ({ ...prev, name: event.target.value }))
                      }
                      className="w-full rounded-lg border px-3 py-2"
                      required
                    />
                  </div>
                  <div>
                    <label className="mb-2 block text-sm font-medium">Description</label>
                    <textarea
                      value={newWorkspace.description}
                      onChange={(event: ChangeEvent<HTMLTextAreaElement>) =>
                        setNewWorkspace((prev) => ({ ...prev, description: event.target.value }))
                      }
                      className="w-full rounded-lg border px-3 py-2"
                      rows={3}
                    />
                  </div>
                  <div>
                    <label className="mb-2 block text-sm font-medium">Color</label>
                    <div className="flex items-center gap-3">
                      <input
                        type="color"
                        value={resolveAccentColor(newWorkspace.color)}
                        onChange={(event: ChangeEvent<HTMLInputElement>) =>
                          setNewWorkspace((prev) => ({ ...prev, color: event.target.value }))
                        }
                        className="h-10 w-16 cursor-pointer rounded border"
                        aria-label="Workspace color"
                      />
                      <span className="text-xs text-gray-500">Pick an accent color</span>
                    </div>
                  </div>
                  <div className="flex justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => setShowCreateModal(false)}
                      className="rounded-lg px-4 py-2 text-gray-700 hover:bg-gray-100"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      className="rounded-lg bg-blue-600 px-4 py-2 text-white hover:bg-blue-700 disabled:opacity-50"
                      disabled={createMutation.isPending}
                    >
                      Create
                    </button>
                  </div>
                </div>
              </form>
            </div>
          </div>
        )}
      </main>

      {editingWorkspace && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-6">
            <h3 className="mb-4 text-xl font-bold">Edit Workspace</h3>
            <form
              onSubmit={(event: FormEvent<HTMLFormElement>) => {
                event.preventDefault();
                if (!editingWorkspace) {
                  return;
                }

                updateMutation.mutate(
                  {
                    id: editingWorkspace.id,
                    data: {
                      name: editWorkspaceForm.name.trim(),
                      description: editWorkspaceForm.description.trim() || undefined,
                      color: editWorkspaceForm.color ?? undefined,
                    },
                  },
                  {
                    onSuccess: () => {
                      closeEditModal();
                    },
                  },
                );
              }}
            >
              <div className="space-y-4">
                <div>
                  <label className="mb-2 block text-sm font-medium">Name</label>
                  <input
                    type="text"
                    value={editWorkspaceForm.name}
                    onChange={(event: ChangeEvent<HTMLInputElement>) =>
                      setEditWorkspaceForm((prev) => ({ ...prev, name: event.target.value }))
                    }
                    className="w-full rounded-lg border px-3 py-2"
                    required
                  />
                </div>
                <div>
                  <label className="mb-2 block text-sm font-medium">Description</label>
                  <textarea
                    value={editWorkspaceForm.description}
                    onChange={(event: ChangeEvent<HTMLTextAreaElement>) =>
                      setEditWorkspaceForm((prev) => ({ ...prev, description: event.target.value }))
                    }
                    className="w-full rounded-lg border px-3 py-2"
                    rows={3}
                  />
                </div>
                <div>
                  <label className="mb-2 block text-sm font-medium">Color</label>
                  <div className="flex items-center gap-3">
                    <input
                      type="color"
                      value={resolveAccentColor(editWorkspaceForm.color ?? DEFAULT_ACCENT)}
                      onChange={(event: ChangeEvent<HTMLInputElement>) =>
                        setEditWorkspaceForm((prev) => ({ ...prev, color: event.target.value }))
                      }
                      className="h-10 w-16 cursor-pointer rounded border"
                      aria-label="Workspace accent color"
                    />
                    <span className="text-xs text-gray-500">Adjust the workspace accent</span>
                  </div>
                </div>
              </div>
              <div className="mt-6 flex justify-end gap-2">
                <button type="button" onClick={closeEditModal} className="rounded-lg px-4 py-2 text-gray-700 hover:bg-gray-100">
                  Cancel
                </button>
                <button
                  type="submit"
                  className="rounded-lg bg-blue-600 px-4 py-2 text-white hover:bg-blue-700 disabled:opacity-50"
                  disabled={updateMutation.isPending}
                >
                  Save changes
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
