import { useCallback, useRef, useState } from 'react';

import type { AttachmentDescriptor } from '@/types';

type AttachmentUploaderProps = {
  attachments: AttachmentDescriptor[];
  onUpload: (files: File[]) => Promise<void>;
  onRemove: (uploadId: string) => Promise<void>;
  disabled?: boolean;
  isUploading?: boolean;
};

function formatBytes(bytes: number) {
  if (!bytes) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.min(Math.floor(Math.log(bytes) / Math.log(k)), sizes.length - 1);
  return `${(bytes / Math.pow(k, i)).toFixed(2)} ${sizes[i]}`;
}

export default function AttachmentUploader({
  attachments,
  onUpload,
  onRemove,
  disabled = false,
  isUploading = false,
}: AttachmentUploaderProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [removeBusy, setRemoveBusy] = useState<string | null>(null);

  const handleFiles = useCallback(
    async (incoming: FileList | null) => {
      if (!incoming || incoming.length === 0) return;
      const picked = Array.from(incoming).filter((file) => file.size > 0);
      if (picked.length === 0) return;
      await onUpload(picked);
    },
    [onUpload]
  );

  const onBrowseClick = useCallback(() => {
    if (disabled || isUploading) return;
    inputRef.current?.click();
  }, [disabled, isUploading]);

  const handleRemove = useCallback(
    async (uploadId: string) => {
      try {
        setRemoveBusy(uploadId);
        await onRemove(uploadId);
      } finally {
        setRemoveBusy(null);
      }
    },
    [onRemove]
  );

  const isInactive = disabled || isUploading;

  return (
    <div>
      <label className="block text-sm font-medium mb-2 text-gray-700">
        Upload Files (Optional)
      </label>

      <div
        className={`relative flex flex-col items-center justify-center gap-3 border-2 border-dashed rounded-xl px-6 py-8 text-center transition ${
          isInactive
            ? 'opacity-60 cursor-not-allowed bg-gray-50 border-gray-200'
            : isDragging
            ? 'border-blue-500 bg-blue-50'
            : 'border-gray-300 bg-white hover:border-blue-400 hover:bg-blue-50 cursor-pointer'
        }`}
        onClick={onBrowseClick}
        onDragOver={(event) => {
          event.preventDefault();
          if (isInactive) return;
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={(event) => {
          event.preventDefault();
          setIsDragging(false);
          if (isInactive) return;
          void handleFiles(event.dataTransfer?.files ?? null);
        }}
      >
        <div className="w-12 h-12 bg-blue-100 text-blue-600 rounded-full flex items-center justify-center text-xl">
          📁
        </div>
        <div className="space-y-1">
          <p className="text-sm font-medium text-gray-900">
            Drag & drop files, or click to browse
          </p>
          <p className="text-xs text-gray-500">
            Supports PDF, text, spreadsheets, markdown, and images. Up to 50MB each.
          </p>
        </div>
        {isUploading && (
          <div className="absolute bottom-3 right-3 text-xs text-blue-600 flex items-center gap-2">
            <span className="w-3 h-3 border-2 border-blue-600 border-t-transparent rounded-full animate-spin" />
            Uploading...
          </div>
        )}
        <input
          ref={inputRef}
          type="file"
          multiple
          className="hidden"
          disabled={isInactive}
          onChange={(event) => {
            void handleFiles(event.target.files);
            event.target.value = '';
          }}
        />
      </div>

      <div className="mt-4">
        {attachments.length === 0 ? (
          <p className="text-sm text-gray-500">No files uploaded yet.</p>
        ) : (
          <ul className="space-y-2">
            {attachments.map((attachment) => (
              <li
                key={attachment.upload_id}
                className="flex items-center justify-between bg-gray-50 border border-gray-200 rounded-lg px-4 py-2"
              >
                <div className="flex items-center gap-3">
                  <div className="w-8 h-8 bg-blue-100 text-blue-600 rounded-full flex items-center justify-center text-sm font-semibold">
                    {attachment.original_name.slice(0, 1).toUpperCase()}
                  </div>
                  <div>
                    <p className="text-sm font-medium text-gray-900 break-all">
                      {attachment.original_name}
                    </p>
                    <p className="text-xs text-gray-500">{formatBytes(attachment.size)}</p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={(event) => {
                    event.stopPropagation();
                    void handleRemove(attachment.upload_id);
                  }}
                  className="text-sm text-gray-500 hover:text-red-600"
                  disabled={isInactive || removeBusy === attachment.upload_id}
                >
                  {removeBusy === attachment.upload_id ? 'Removing...' : 'Remove'}
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
