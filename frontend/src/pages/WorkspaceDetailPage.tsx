import { useRef, useState, type ChangeEvent, type FormEvent, type MouseEvent } from 'react';
import { useParams, Link } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { workspaceAPI, notebookAPI } from '@/lib/api';
import { formatDate } from '@/lib/utils';
import { DEFAULT_ACCENT, getReadableTextColor, resolveAccentColor, toRgba } from '@/lib/colors';
import type { Notebook, NotebookCreate, NotebookUpdate } from '@/types';
import { getNotebookIcon, NOTEBOOK_ICON_OPTIONS, DEFAULT_NOTEBOOK_ICON } from '@/lib/notebookIcons';

const ACTION_BUTTON_CLASSES =
  'inline-flex h-9 w-9 items-center justify-center rounded-full bg-white/90 shadow hover:bg-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-500';

export default function WorkspaceDetailPage() {
  const { workspaceId } = useParams<{ workspaceId: string }>();
  const queryClient = useQueryClient();

  const [showCreateModal, setShowCreateModal] = useState(false);
  const [newNotebook, setNewNotebook] = useState<NotebookCreate>({
    name: '',
    color: 'default',
    icon: DEFAULT_NOTEBOOK_ICON,
  });
  const [editingNotebook, setEditingNotebook] = useState<Notebook | null>(null);
  const [editNotebookForm, setEditNotebookForm] = useState<{ name: string; color: string; icon: string }>(
    {
      name: '',
      color: 'default',
      icon: DEFAULT_NOTEBOOK_ICON,
    },
  );
  const notebookColorInputsRef = useRef<Record<string, HTMLInputElement | null>>({});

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
      setNewNotebook({ name: '', color: 'default', icon: DEFAULT_NOTEBOOK_ICON });
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, data }: { id: string; data: NotebookUpdate }) => notebookAPI.update(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['notebooks', workspaceId] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: notebookAPI.delete,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['notebooks', workspaceId] });
    },
  });

  const openEditModal = (notebook: Notebook) => {
    setEditingNotebook(notebook);
    setEditNotebookForm({
      name: notebook.name,
      color: notebook.color ?? 'default',
      icon: notebook.icon ?? DEFAULT_NOTEBOOK_ICON,
    });
  };

  const closeEditModal = () => {
    setEditingNotebook(null);
    setEditNotebookForm({ name: '', color: 'default', icon: DEFAULT_NOTEBOOK_ICON });
  };

  const handleNotebookColorChange = (notebookId: string, color: string) => {
    if (!color) {
      return;
    }
    updateMutation.mutate({ id: notebookId, data: { color } });
  };

  const confirmDeleteNotebook = (notebook: Notebook) => {
    if (window.confirm(`Delete notebook "${notebook.name}"? This cannot be undone.`)) {
      deleteMutation.mutate(notebook.id);
    }
  };

  return (
    <div className="min-h-screen bg-gray-50">
      <header className="bg-white border-b">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-4">
          <div className="flex items-center gap-4">
            <Link to="/" className="text-gray-600 hover:text-gray-900">
              ← Back
            </Link>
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

        <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3">
          {notebooks?.map((notebook) => {
            const accent = resolveAccentColor(notebook.color);
            const NotebookIcon = getNotebookIcon(notebook.icon);
            const badgeBackground = toRgba(accent, 0.18);
            const badgeShadow = toRgba(accent, 0.25);

            return (
              <div
                key={notebook.id}
                className="group relative rounded-xl border-2 border-gray-200 bg-white transition-all hover:shadow-lg"
                style={{ borderColor: toRgba(accent, 0.35) }}
              >
                <Link to={`/notebook/${notebook.id}`} className="block p-6">
                  <div className="flex items-start gap-4">
                    <div
                      className="flex h-12 w-12 items-center justify-center rounded-lg"
                      style={{
                        backgroundColor: badgeBackground,
                        color: getReadableTextColor(accent),
                        boxShadow: `0 4px 12px ${badgeShadow}`,
                      }}
                    >
                      <NotebookIcon className="h-6 w-6" aria-hidden="true" />
                    </div>
                    <div>
                      <h3 className="text-lg font-semibold text-gray-900">{notebook.name}</h3>
                      <div className="mt-2 text-xs text-gray-500 space-y-1">
                        <div>Created: {formatDate(notebook.created_at)}</div>
                        <div>Updated: {formatDate(notebook.updated_at)}</div>
                      </div>
                    </div>
                  </div>
                </Link>

                <div className="absolute top-4 right-4 flex gap-2 text-base opacity-100 transition-opacity md:opacity-0 md:group-hover:opacity-100">
                  <input
                    type="color"
                    aria-label={`Select color for ${notebook.name}`}
                    ref={(node) => {
                      if (node) {
                        notebookColorInputsRef.current[notebook.id] = node;
                      } else {
                        delete notebookColorInputsRef.current[notebook.id];
                      }
                    }}
                    value={resolveAccentColor(notebook.color)}
                    onChange={(event: ChangeEvent<HTMLInputElement>) => {
                      event.stopPropagation();
                      handleNotebookColorChange(notebook.id, event.target.value);
                    }}
                    className="sr-only"
                  />
                  <button
                    type="button"
                    onClick={(event: MouseEvent<HTMLButtonElement>) => {
                      event.preventDefault();
                      event.stopPropagation();
                      notebookColorInputsRef.current[notebook.id]?.click();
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
                      openEditModal(notebook);
                    }}
                    className={ACTION_BUTTON_CLASSES}
                    title="Edit notebook"
                  >
                    ✏️
                  </button>
                  <button
                    type="button"
                    onClick={(event: MouseEvent<HTMLButtonElement>) => {
                      event.preventDefault();
                      event.stopPropagation();
                      confirmDeleteNotebook(notebook);
                    }}
                    className={ACTION_BUTTON_CLASSES}
                    title="Delete notebook"
                  >
                    🗑️
                  </button>
                </div>
              </div>
            );
          })}
        </div>

        {showCreateModal && (
          <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4">
            <div className="bg-white rounded-xl max-w-md w-full p-6">
              <h3 className="text-xl font-bold mb-4">Create New Notebook</h3>
              <form
                onSubmit={(event: FormEvent<HTMLFormElement>) => {
                  event.preventDefault();
                  createMutation.mutate({
                    name: newNotebook.name.trim(),
                    color: newNotebook.color ?? undefined,
                    icon: newNotebook.icon ?? undefined,
                  });
                }}
              >
                <div className="space-y-4">
                  <div>
                    <label className="block text-sm font-medium mb-2">Name</label>
                    <input
                      type="text"
                      value={newNotebook.name}
                      onChange={(event: ChangeEvent<HTMLInputElement>) =>
                        setNewNotebook((prev) => ({ ...prev, name: event.target.value }))
                      }
                      className="w-full px-3 py-2 border rounded-lg"
                      placeholder="Notebook name"
                      required
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium mb-2">Color</label>
                    <div className="flex items-center gap-3">
                      <input
                        type="color"
                        value={resolveAccentColor(newNotebook.color)}
                        onChange={(event: ChangeEvent<HTMLInputElement>) =>
                          setNewNotebook((prev) => ({ ...prev, color: event.target.value }))
                        }
                        className="h-10 w-16 cursor-pointer rounded border"
                        aria-label="Notebook color"
                      />
                      <span className="text-xs text-gray-500">Select a notebook accent color</span>
                    </div>
                  </div>
                  <div>
                    <label className="block text-sm font-medium mb-2">Icon</label>
                    <div className="flex flex-wrap gap-2">
                      {NOTEBOOK_ICON_OPTIONS.map(({ value, Icon, label }) => {
                        const isSelected = newNotebook.icon === value;
                        return (
                          <button
                            key={value}
                            type="button"
                            onClick={() =>
                              setNewNotebook((prev) => ({
                                ...prev,
                                icon: value,
                              }))
                            }
                            className={`flex h-9 w-9 items-center justify-center rounded-full border transition ${
                              isSelected
                                ? 'border-blue-500 bg-blue-50 text-blue-600'
                                : 'border-gray-200 bg-white text-gray-600 hover:border-blue-300'
                            }`}
                            aria-label={`Select ${label} icon`}
                          >
                            <Icon className="h-4 w-4" aria-hidden="true" />
                          </button>
                        );
                      })}
                    </div>
                  </div>
                </div>
                <div className="flex gap-2 justify-end mt-6">
                  <button
                    type="button"
                    onClick={() => setShowCreateModal(false)}
                    className="px-4 py-2 text-gray-700"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50"
                    disabled={createMutation.isPending}
                  >
                    Create
                  </button>
                </div>
              </form>
            </div>
          </div>
        )}

        {editingNotebook && (
          <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4">
            <div className="bg-white rounded-xl max-w-md w-full p-6">
              <h3 className="text-xl font-bold mb-4">Edit Notebook</h3>
              <form
                onSubmit={(event: FormEvent<HTMLFormElement>) => {
                  event.preventDefault();
                  if (!editingNotebook) {
                    return;
                  }

                  updateMutation.mutate(
                    {
                      id: editingNotebook.id,
                      data: {
                        name: editNotebookForm.name.trim(),
                        color: editNotebookForm.color ?? undefined,
                        icon: editNotebookForm.icon ?? undefined,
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
                    <label className="block text-sm font-medium mb-2">Name</label>
                    <input
                      type="text"
                      value={editNotebookForm.name}
                      onChange={(event: ChangeEvent<HTMLInputElement>) =>
                        setEditNotebookForm((prev) => ({ ...prev, name: event.target.value }))
                      }
                      className="w-full px-3 py-2 border rounded-lg"
                      required
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium mb-2">Color</label>
                    <div className="flex items-center gap-3">
                      <input
                        type="color"
                        value={resolveAccentColor(editNotebookForm.color ?? DEFAULT_ACCENT)}
                        onChange={(event: ChangeEvent<HTMLInputElement>) =>
                          setEditNotebookForm((prev) => ({ ...prev, color: event.target.value }))
                        }
                        className="h-10 w-16 cursor-pointer rounded border"
                        aria-label="Notebook accent color"
                      />
                      <span className="text-xs text-gray-500">Adjust the notebook accent</span>
                    </div>
                  </div>
                  <div>
                    <label className="block text-sm font-medium mb-2">Icon</label>
                    <div className="flex flex-wrap gap-2">
                      {NOTEBOOK_ICON_OPTIONS.map(({ value, Icon, label }) => {
                        const isSelected = editNotebookForm.icon === value;
                        return (
                          <button
                            key={value}
                            type="button"
                            onClick={() =>
                              setEditNotebookForm((prev) => ({
                                ...prev,
                                icon: value,
                              }))
                            }
                            className={`flex h-9 w-9 items-center justify-center rounded-full border transition ${
                              isSelected
                                ? 'border-blue-500 bg-blue-50 text-blue-600'
                                : 'border-gray-200 bg-white text-gray-600 hover:border-blue-300'
                            }`}
                            aria-label={`Select ${label} icon`}
                          >
                            <Icon className="h-4 w-4" aria-hidden="true" />
                          </button>
                        );
                      })}
                    </div>
                  </div>
                </div>
                <div className="mt-6 flex gap-2 justify-end">
                  <button
                    type="button"
                    onClick={closeEditModal}
                    className="px-4 py-2 text-gray-700 hover:bg-gray-100 rounded-lg"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50"
                    disabled={updateMutation.isPending}
                  >
                    Save changes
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
