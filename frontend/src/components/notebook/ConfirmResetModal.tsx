type ConfirmResetModalProps = {
  open: boolean;
  onConfirm: () => void | Promise<void>;
  onCancel: () => void;
  isBusy?: boolean;
};

export default function ConfirmResetModal({ open, onConfirm, onCancel, isBusy }: ConfirmResetModalProps) {
  if (!open) {
    return null;
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center">
      <div className="absolute inset-0 bg-black/30 backdrop-blur-sm" onClick={isBusy ? undefined : onCancel} />
      <div
        role="dialog"
        aria-modal="true"
        className="relative z-10 w-full max-w-md transform overflow-hidden rounded-2xl bg-white p-6 text-left shadow-xl transition-all"
      >
        <div className="flex items-start gap-4">
          <div className="flex-shrink-0 text-3xl">🧹</div>
          <div className="space-y-2">
            <h3 className="text-lg font-semibold text-gray-900">Clear notebook?</h3>
            <p className="text-sm text-gray-600">
              This removes all generated notebook content and clears the conversation history. This action cannot be undone.
            </p>
          </div>
        </div>

        <div className="mt-6 flex justify-end gap-3">
          <button
            type="button"
            className="inline-flex items-center justify-center rounded-lg border border-gray-200 px-4 py-2 text-sm font-medium text-gray-600 hover:bg-gray-50 disabled:opacity-60"
            onClick={onCancel}
            disabled={isBusy}
          >
            Cancel
          </button>
          <button
            type="button"
            className="inline-flex items-center justify-center rounded-lg bg-red-500 px-4 py-2 text-sm font-semibold text-white shadow hover:bg-red-600 disabled:opacity-60"
            onClick={onConfirm}
            disabled={isBusy}
          >
            {isBusy ? 'Clearing…' : 'Clear notebook'}
          </button>
        </div>
      </div>
    </div>
  );
}
