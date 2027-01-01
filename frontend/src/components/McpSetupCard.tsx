/**
 * "Connect an AI Assistant (MCP)" card for the Settings page.
 *
 * Lets the user pick an AI client (Claude, OpenAI, Gemini, Other Models), configure the
 * sandboxed `--data-dir` and `--output-dir` folders, copy ready-to-paste MCP 2.0 config,
 * and run a live handshake test against the local ElementBench MCP server.
 */

import { useEffect, useMemo, useState } from 'react';
import {
  getMcpInfo,
  testMcpServer,
  type MCPInfoResponse,
  type MCPTestResponse,
} from '../api/core';
import { isDesktopApp, pickFolder } from '../api/desktop';
import { ApiError } from '../api/http';
import { formatMcpPreset, type MCPClientKind } from '../api/mcpConfig';

const CLIENT_TABS: { id: MCPClientKind; label: string }[] = [
  { id: 'claude', label: 'Claude' },
  { id: 'openai', label: 'OpenAI' },
  { id: 'gemini', label: 'Gemini' },
  { id: 'other', label: 'Other Models' },
];

export function McpSetupCard() {
  const [info, setInfo] = useState<MCPInfoResponse | null>(null);
  const [selectedClient, setSelectedClient] = useState<MCPClientKind>('claude');
  const [dataDir, setDataDir] = useState('');
  const [outputDir, setOutputDir] = useState('');
  const [copiedTarget, setCopiedTarget] = useState<'config' | 'cli' | null>(null);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<MCPTestResponse | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const desktop = isDesktopApp();

  useEffect(() => {
    let active = true;
    void getMcpInfo()
      .then((res) => {
        if (!active) return;
        setInfo(res);
        setDataDir((prev) => prev || res.default_data_dir);
        setOutputDir((prev) => prev || res.default_output_dir);
        setLoadError(null);
      })
      .catch((err) => {
        if (!active) return;
        setLoadError(err instanceof ApiError || err instanceof Error ? err.message : String(err));
      });
    return () => {
      active = false;
    };
  }, []);

  const preset = useMemo(
    () => (info ? formatMcpPreset(selectedClient, info, dataDir, outputDir) : null),
    [info, selectedClient, dataDir, outputDir],
  );

  async function handleCopy(text: string, target: 'config' | 'cli') {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedTarget(target);
      window.setTimeout(() => {
        setCopiedTarget((curr) => (curr === target ? null : curr));
      }, 2000);
    } catch {
      // Fallback: leave text selectable in the <pre> block
    }
  }

  async function handleBrowse(setter: (val: string) => void) {
    const picked = await pickFolder();
    if (picked) {
      setter(picked);
      setTestResult(null);
    }
  }

  async function handleTest() {
    setTesting(true);
    setTestResult(null);
    try {
      const res = await testMcpServer({
        data_dir: dataDir.trim() || null,
        output_dir: outputDir.trim() || null,
      });
      setTestResult(res);
    } catch (err) {
      setTestResult({
        ok: false,
        tool_count: 0,
        resource_count: 0,
        prompt_count: 0,
        sample_tools: [],
        nist_ready: false,
        error: err instanceof ApiError || err instanceof Error ? err.message : String(err),
      });
    } finally {
      setTesting(false);
    }
  }

  return (
    <section className="card">
      <div className="section-header">
        <div>
          <h2>Connect an AI Assistant (MCP 2.0)</h2>
          <p className="muted">
            Expose read-only LIBS inspection, NIST lookup, and study tools (Tiers 0–2 + bundled
            skills) to an AI assistant. Raw <code>.tdms</code> files are never modified and Tier 3
            NIST builds stay user-only.
          </p>
        </div>
        <button
          type="button"
          className="btn-secondary"
          disabled={testing || !info?.available}
          onClick={() => void handleTest()}
        >
          {testing ? 'Testing...' : 'Test MCP server'}
        </button>
      </div>

      {loadError && (
        <div className="alert alert-error" role="alert">
          {loadError}
        </div>
      )}

      {info && !info.available && (
        <div className="alert alert-warn">
          <strong>MCP server not available:</strong> {info.install_hint ?? 'Install elementbench[mcp].'}
        </div>
      )}

      {info && (
        <>
          <div className="field-row">
            <div className="field">
              <label htmlFor="mcp-data-dir">Allowed data folder (--data-dir)</label>
              <div className="input-with-actions">
                <input
                  id="mcp-data-dir"
                  type="text"
                  value={dataDir}
                  onChange={(e) => {
                    setDataDir(e.target.value);
                    setTestResult(null);
                  }}
                  placeholder="Folder containing your .tdms files"
                />
                {desktop && (
                  <button
                    type="button"
                    className="btn-secondary btn-sm"
                    onClick={() => void handleBrowse(setDataDir)}
                  >
                    Browse…
                  </button>
                )}
              </div>
            </div>

            <div className="field">
              <label htmlFor="mcp-output-dir">Allowed output folder (--output-dir)</label>
              <div className="input-with-actions">
                <input
                  id="mcp-output-dir"
                  type="text"
                  value={outputDir}
                  onChange={(e) => {
                    setOutputDir(e.target.value);
                    setTestResult(null);
                  }}
                  placeholder="Folder where the AI may save study tables"
                />
                {desktop && (
                  <button
                    type="button"
                    className="btn-secondary btn-sm"
                    onClick={() => void handleBrowse(setOutputDir)}
                  >
                    Browse…
                  </button>
                )}
              </div>
            </div>
          </div>

          <div className="mcp-client-picker" role="tablist" aria-label="AI Assistant Client">
            {CLIENT_TABS.map((tab) => (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={selectedClient === tab.id}
                className={selectedClient === tab.id ? 'btn-primary btn-sm' : 'btn-secondary btn-sm'}
                onClick={() => {
                  setSelectedClient(tab.id);
                  setCopiedTarget(null);
                }}
              >
                {tab.label}
              </button>
            ))}
          </div>

          {preset && (
            <div className="mcp-snippet-box">
              <div className="section-header">
                <div>
                  <strong>{preset.subtitle}</strong>
                  <p className="muted">
                    Config file: <code>{preset.configPath}</code>
                  </p>
                </div>
                <button
                  type="button"
                  className="btn-primary btn-sm"
                  onClick={() => void handleCopy(preset.configText, 'config')}
                >
                  {copiedTarget === 'config' ? 'Copied!' : `Copy ${preset.format.toUpperCase()}`}
                </button>
              </div>

              <pre className="mcp-code">
                <code>{preset.configText}</code>
              </pre>

              {preset.cliCommand && (
                <div className="mcp-cli-row">
                  <div className="section-header">
                    <span className="muted">
                      {selectedClient === 'other' ? 'Command line:' : 'Or add via CLI:'}
                    </span>
                    <button
                      type="button"
                      className="btn-secondary btn-xs"
                      onClick={() => void handleCopy(preset.cliCommand!, 'cli')}
                    >
                      {copiedTarget === 'cli' ? 'Copied!' : 'Copy command'}
                    </button>
                  </div>
                  <pre className="mcp-code">
                    <code>{preset.cliCommand}</code>
                  </pre>
                </div>
              )}

              <p className="muted">{preset.notes}</p>
            </div>
          )}
        </>
      )}

      {testResult &&
        (testResult.ok ? (
          <div className="alert alert-ok">
            <strong>MCP server ready</strong> (v{testResult.server_version ?? '?'}) —{' '}
            {testResult.tool_count} tools · {testResult.resource_count} resources ·{' '}
            {testResult.prompt_count} skills/prompts ·{' '}
            {testResult.nist_ready ? 'NIST DB ready' : 'NIST DB not built yet'}.
          </div>
        ) : (
          <div className="alert alert-error" role="alert">
            <strong>MCP test failed:</strong> {testResult.error ?? 'Unknown error'}
          </div>
        ))}
    </section>
  );
}
