import { useEffect, useRef } from 'react';

interface NotebookRendererProps {
  html: string;
  mode?: 'generating' | 'executing' | 'done';
}

export default function NotebookRenderer({ html, mode = 'done' }: NotebookRendererProps) {
  const hostRef = useRef<HTMLDivElement>(null);
  const shadowRootRef = useRef<ShadowRoot | null>(null);

  useEffect(() => {
    if (!hostRef.current || shadowRootRef.current) {
      return;
    }

    shadowRootRef.current = hostRef.current.attachShadow({ mode: 'open' });
  }, []);

  // Update Shadow DOM content whenever HTML changes
  useEffect(() => {
    const shadowRoot = shadowRootRef.current;
    const host = hostRef.current;

    if (!shadowRoot || !host) {
      return;
    }

    const baseStyles = `
      :host {
        color: inherit;
        font: inherit;
      }

      body {
        margin: 0;
        color: #1f2933;
        font-family: 'Inter', system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
        font-size: 16px;
        line-height: 1.5;
      }

      a { color: #2563eb; }

      img, canvas, svg {
        max-width: 100%;
      }

      /* Hide cells marked as empty by the detection logic */
      div.cell[data-empty-cell="true"] {
        display: none !important;
        margin: 0 !important;
        padding: 0 !important;
        height: 0 !important;
        overflow: hidden !important;
      }
    `;

    const markEmptyCells = (root: ShadowRoot) => {
      const meaningfulSelectors = [
        'img',
        'svg',
        'canvas',
        'video',
        'audio',
        'iframe',
        'pre',
        'code',
        'table',
        'math',
        'blockquote',
      ].join(',');

      root.querySelectorAll<HTMLDivElement>('div.cell').forEach((cell) => {
        cell.removeAttribute('data-empty-cell');

        const textRender = cell.querySelector<HTMLElement>(
          '.text_cell_render, .rendered_html, .rendered_text',
        );

        if (!textRender) {
          return;
        }

        const clone = textRender.cloneNode(true) as HTMLElement;

        clone.querySelectorAll<HTMLElement>('div[style*="display: flex"]').forEach((el) => {
          el.remove();
        });

        if (clone.querySelector(meaningfulSelectors)) {
          return;
        }

        const trimmedText = clone.textContent?.replace(/\u00A0/g, ' ').trim() ?? '';

        if (trimmedText.length === 0) {
          cell.setAttribute('data-empty-cell', 'true');
        }
      });
    };

    // Clear existing content
    while (shadowRoot.firstChild) {
      shadowRoot.removeChild(shadowRoot.firstChild);
    }

    // Inject style tag that scopes notebook CSS to the shadow root
    const styleEl = document.createElement('style');
    styleEl.textContent = baseStyles;
    shadowRoot.appendChild(styleEl);

    // Parse incoming HTML to ensure script tags execute
    const template = document.createElement('template');
    template.innerHTML = html || '';

    shadowRoot.appendChild(template.content.cloneNode(true));
    markEmptyCells(shadowRoot);

    if (mode !== 'done') {
      host.scrollTop = host.scrollHeight;
    }
  }, [html, mode]);

  return (
    <div className="relative">
      {/* Status indicator */}
      {mode !== 'done' && (
        <div className="sticky top-0 z-10 bg-blue-50 border-l-4 border-blue-500 p-3 mb-4">
          <div className="flex items-center gap-3">
            <div className="flex gap-1">
              <div className="w-2 h-2 bg-blue-500 rounded-full animate-pulse"></div>
              <div className="w-2 h-2 bg-blue-500 rounded-full animate-pulse" style={{ animationDelay: '0.1s' }}></div>
              <div className="w-2 h-2 bg-blue-500 rounded-full animate-pulse" style={{ animationDelay: '0.2s' }}></div>
            </div>
            <span className="text-blue-700 font-medium">
              {mode === 'generating' ? 'AI is thinking...' : 'Executing code...'}
            </span>
          </div>
        </div>
      )}

      {/* Notebook content rendered inside Shadow DOM to prevent CSS bleed */}
      <div
        ref={hostRef}
        className="bg-white rounded-lg"
        style={{
          maxHeight: '80vh',
          overflow: 'auto',
          boxShadow: 'inset 0 0 0 1px rgba(148, 163, 184, 0.1)',
        }}
      />

      {/* Loading overlay for empty state */}
      {!html && mode !== 'done' && (
        <div className="absolute inset-0 flex items-center justify-center bg-gray-50 rounded-lg">
          <div className="text-center">
            <div className="text-6xl mb-4">🤖</div>
            <p className="text-gray-600">Preparing notebook...</p>
          </div>
        </div>
      )}
    </div>
  );
}
