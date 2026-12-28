/**
 * Markdown documentation viewer shared by both the slide-over `HelpDrawer`
 * (`layout="drawer"`) and the dedicated full-width `DocsPage` (`layout="page"`).
 *
 * Renders GitHub Flavored Markdown (tables, task lists) and offline KaTeX math
 * (`remark-math` + `rehype-katex`), and intercepts relative `.md` links so users can
 * navigate seamlessly between LIBS and ICP-MS guides without leaving the app.
 */

import { useEffect, useMemo, useRef, useState } from 'react';
import Markdown from 'react-markdown';
import rehypeKatex from 'rehype-katex';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import 'katex/dist/katex.min.css';
import { getDoc, listDocs, type DocListResponse } from '../api/client';

const SECTION_LABELS: Record<string, string> = {
  libs: 'LIBS',
  icpms: 'ICP-MS (Planned)',
};

interface DocViewerProps {
  initialTopic?: string;
  layout?: 'drawer' | 'page';
}

export function DocViewer({ initialTopic, layout = 'drawer' }: DocViewerProps) {
  const [docs, setDocs] = useState<DocListResponse['docs']>([]);
  const [selectedId, setSelectedId] = useState<string | null>(initialTopic ?? null);
  const [markdown, setMarkdown] = useState<string>('');
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const contentRef = useRef<HTMLDivElement>(null);

  // Sync when the parent changes the contextual topic (e.g. switching tabs with Help open).
  useEffect(() => {
    if (initialTopic) setSelectedId(initialTopic);
  }, [initialTopic]);

  // Load the index once, then select the first guide if none was given.
  useEffect(() => {
    let cancelled = false;
    void listDocs()
      .then((r) => {
        if (cancelled) return;
        setDocs(r.docs);
        setSelectedId((prev) => prev ?? r.docs[0]?.id ?? null);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err));
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // Load the selected guide whenever selectedId changes.
  useEffect(() => {
    if (!selectedId) return;
    setError(null);
    setLoading(true);
    let cancelled = false;
    void getDoc(selectedId)
      .then((r) => {
        if (cancelled) return;
        setMarkdown(r.markdown);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  // Go back to the top whenever a new guide is shown.
  useEffect(() => {
    contentRef.current?.scrollTo({ top: 0 });
  }, [markdown]);

  // Group topics by section while preserving backend reading order.
  const grouped = useMemo(() => {
    const order: string[] = [];
    const map: Record<string, DocListResponse['docs']> = {};
    for (const d of docs) {
      if (!map[d.section]) {
        order.push(d.section);
        map[d.section] = [];
      }
      map[d.section].push(d);
    }
    return order.map((section) => ({
      section,
      label: SECTION_LABELS[section] ?? section.toUpperCase(),
      items: map[section],
    }));
  }, [docs]);

  const markdownBody = (
    <div className="doc-content" ref={contentRef}>
      {error && <div className="alert alert-error">{error}</div>}
      {loading && !markdown ? (
        <p className="muted">Loading guide...</p>
      ) : (
        <Markdown
          remarkPlugins={[remarkGfm, remarkMath]}
          rehypePlugins={[rehypeKatex]}
          components={{
            a: ({ href, children }) => {
              if (href && href.startsWith('#')) {
                return <a href={href}>{children}</a>;
              }
              if (!href || /^https?:\/\//.test(href)) {
                return (
                  <a href={href} target="_blank" rel="noreferrer">
                    {children}
                  </a>
                );
              }
              const base = selectedId ? `https://docs.local/${selectedId}.md` : 'https://docs.local/';
              const resolved = new URL(href, base);
              const targetId = resolved.pathname.replace(/^\/+/, '').replace(/\.md$/, '');
              return (
                <a
                  href={href}
                  onClick={(e) => {
                    e.preventDefault();
                    setSelectedId(targetId);
                  }}
                >
                  {children}
                </a>
              );
            },
          }}
        >
          {markdown}
        </Markdown>
      )}
    </div>
  );

  if (layout === 'page') {
    return (
      <div className="workspace-grid">
        <aside className="workspace-sidebar card" aria-label="Documentation topics">
          {grouped.map((group) => (
            <div key={group.section} className="sidebar-section">
              <h3 className="sidebar-title">{group.label}</h3>
              <div className="doc-nav-list">
                {group.items.map((doc) => (
                  <button
                    key={doc.id}
                    type="button"
                    className={`doc-nav-item ${doc.id === selectedId ? 'doc-nav-item-active' : ''}`}
                    onClick={() => setSelectedId(doc.id)}
                  >
                    <span className="doc-nav-title">{doc.title}</span>
                    <span className="doc-nav-summary">{doc.summary}</span>
                  </button>
                ))}
              </div>
            </div>
          ))}
        </aside>

        <article className="workspace-main card doc-article-card">{markdownBody}</article>
      </div>
    );
  }

  return (
    <div className="doc-viewer">
      <div className="doc-drawer-nav">
        {grouped.map((group) => (
          <div key={group.section} className="doc-drawer-group">
            {grouped.length > 1 && <span className="sidebar-title">{group.label}</span>}
            <div className="chip-row">
              {group.items.map((doc) => (
                <button
                  key={doc.id}
                  type="button"
                  className={`pill ${doc.id === selectedId ? 'pill-active' : ''}`}
                  onClick={() => setSelectedId(doc.id)}
                >
                  {doc.title}
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>
      {markdownBody}
    </div>
  );
}
