/**
 * A component for viewing documentation in a sidebar.
 */


import { useEffect, useRef, useState } from 'react';
import { getDoc, listDocs, type DocListResponse } from '../api/client';
import Markdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

interface DocViewerProps {
  initialTopic: string;
}

export function DocViewer({ initialTopic }: DocViewerProps) {
  const [docs, setDocs] = useState<DocListResponse['docs']>([]);
  const [selectedId, setSelectedId] = useState<string | null>(initialTopic);
  const [markdown, setMarkdown] = useState<string>('');
  const [error, setError] = useState<string | null>(null);
  const contentRef = useRef<HTMLDivElement>(null);

  // Sync when the parent changes the contextual topic (e.g. switching tabs with Help open).
  useEffect(() => {
    setSelectedId(initialTopic);
  }, [initialTopic]);

  // Load the list once, then select the first guide if none was given.
  useEffect(() => {
    let cancelled = false;
    void listDocs()
      .then((r) => {
        if (cancelled) return;
        setDocs(r.docs);
        if (!selectedId && r.docs.length > 0) {
          setSelectedId(r.docs[0]?.id ?? null);
        }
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
    let cancelled = false;
    void getDoc(selectedId)
      .then((r) => {
        if (cancelled) return;
        setMarkdown(r.markdown);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err));
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  // Go back to the top whenever a new guide is shown.
  useEffect(() => {
    contentRef.current?.scrollTo({ top: 0 });
  }, [markdown]);

  return (
    <div className="doc-viewer">
      {error && <div className="alert alert-error">{error}</div>}

      {/* 1. The guide buttons */}
      <div className="chip-row">
        {docs.map((doc) => (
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

      {/* 2. The guide text */}
      <div className="doc-content" ref={contentRef}>
        <Markdown
          remarkPlugins={[remarkGfm]}
          components={{
            a: ({ href, children }) => {
              // In-page anchor link: let normal scrolling handle it.
              if (href && href.startsWith('#')) {
                return <a href={href}>{children}</a>;
              }

              // Website link: open it outside the app.
              if (!href || /^https?:\/\//.test(href)) {
                return (
                  <a href={href} target="_blank" rel="noreferrer">
                    {children}
                  </a>
                );
              }

              // Resolve relative guide links (same section or `../other_section/guide.md`).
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
      </div>
    </div>
  );
}