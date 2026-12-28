/**
 * Sidebar Help Drawer for the ElementBench app.
 *
 * Features:
 *   - Markdown-rendered content from `/api/core/docs/{id}` (e.g. `libs/loading_and_manifests`)
 */


import { useEffect } from 'react';
import { DocViewer } from './DocViewer';

interface HelpDrawerProps {
  onClose: () => void;
  initialTopic: string;
}

export function HelpDrawer({ onClose, initialTopic }: HelpDrawerProps) {
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [onClose]);

  return (
    <aside className="help-drawer" aria-label="Help">
      <div className="section-header">
        <h2>Help</h2>
        <button type="button" className="btn-secondary" onClick={onClose}>
          Close
        </button>
      </div>
      <DocViewer initialTopic={initialTopic} />
    </aside>
  );
}