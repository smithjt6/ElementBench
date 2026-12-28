/**
 * Dedicated full-width Documentation & Math Compendium tab (Chunks 4.1b & 4.2):
 *   - Groups bundled Markdown guides cleanly into LIBS and ICP-MS (Planned)
 *   - Reuses `DocViewer` in `layout="page"` with offline KaTeX math rendering
 */

import { DocViewer } from '../components/DocViewer';

interface DocsPageProps {
  initialTopic?: string;
}

export function DocsPage({ initialTopic }: DocsPageProps) {
  return <DocViewer initialTopic={initialTopic} layout="page" />;
}
