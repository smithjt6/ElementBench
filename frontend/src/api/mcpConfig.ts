/**
 * Pure formatters for generating copy-pasteable MCP 2.0 client configs
 * (Claude, OpenAI / Codex, Gemini / Antigravity, and Other MCP clients).
 */

import type { MCPInfoResponse } from './core';

export type MCPClientKind = 'claude' | 'openai' | 'gemini' | 'other';

export interface MCPClientPreset {
  id: MCPClientKind;
  label: string;
  subtitle: string;
  configPath: string;
  format: 'json' | 'toml';
  configText: string;
  cliCommand?: string;
  notes: string;
}

/** Build the full CLI argument list passed to the MCP server executable. */
export function buildMcpArgs(
  baseArgs: readonly string[],
  dataDir: string,
  outputDir: string,
): string[] {
  const args = [...baseArgs];
  const trimmedData = dataDir.trim();
  const trimmedOut = outputDir.trim();
  if (trimmedData) {
    args.push('--data-dir', trimmedData);
  }
  if (trimmedOut) {
    args.push('--output-dir', trimmedOut);
  }
  return args;
}

function quoteShellArg(arg: string): string {
  if (!/[\s"'\\]/.test(arg)) return arg;
  return `"${arg.replace(/"/g, '\\"')}"`;
}

function tomlString(value: string): string {
  // TOML basic string with escaped backslashes and quotes so Windows paths stay valid.
  return `"${value.replace(/\\/g, '\\\\').replace(/"/g, '\\"')}"`;
}

function formatStandardJson(command: string, args: string[]): string {
  return JSON.stringify(
    {
      mcpServers: {
        elementbench: {
          command,
          args,
        },
      },
    },
    null,
    2,
  );
}

/** Format client-specific MCP configuration text and optional CLI command. */
export function formatMcpPreset(
  kind: MCPClientKind,
  info: MCPInfoResponse,
  dataDir: string,
  outputDir: string,
): MCPClientPreset {
  const args = buildMcpArgs(info.base_args, dataDir, outputDir);
  const fullCmdArgs = [info.command, ...args].map(quoteShellArg).join(' ');

  if (kind === 'claude') {
    return {
      id: 'claude',
      label: 'Claude',
      subtitle: 'Claude Desktop & Claude Code',
      configPath: '%APPDATA%\\Claude\\claude_desktop_config.json  (or ~/.claude.json)',
      format: 'json',
      configText: formatStandardJson(info.command, args),
      cliCommand: `claude mcp add --transport stdio elementbench -- ${fullCmdArgs}`,
      notes:
        'Paste inside your Claude Desktop config (merging into existing mcpServers) and restart Claude, or run the Claude Code command below.',
    };
  }

  if (kind === 'openai') {
    const tomlArgs = args.map(tomlString).join(', ');
    const toml = [
      '[mcp_servers.elementbench]',
      `command = ${tomlString(info.command)}`,
      `args = [${tomlArgs}]`,
    ].join('\n');
    return {
      id: 'openai',
      label: 'OpenAI',
      subtitle: 'Codex CLI & OpenAI MCP clients',
      configPath: '~/.codex/config.toml',
      format: 'toml',
      configText: toml,
      cliCommand: `codex mcp add elementbench -- ${fullCmdArgs}`,
      notes:
        'Append this block to ~/.codex/config.toml (or run the codex CLI command below). For ChatGPT / OpenAI Agents SDK stdio clients, pass the same command and args.',
    };
  }

  if (kind === 'gemini') {
    return {
      id: 'gemini',
      label: 'Gemini',
      subtitle: 'Antigravity & Gemini CLI',
      configPath: '~/.gemini/config/mcp_config.json  (or ~/.gemini/settings.json for Gemini CLI)',
      format: 'json',
      configText: formatStandardJson(info.command, args),
      notes:
        'Paste into Antigravity’s mcp_config.json (Plugins → Installed → MCP Servers → Copy Config File Path) or Gemini CLI’s settings.json, then refresh MCP servers.',
    };
  }

  return {
    id: 'other',
    label: 'Other Models',
    subtitle: 'Cursor, Windsurf, VS Code Copilot, generic MCP 2.0',
    configPath: '.cursor/mcp.json  or  .vscode/mcp.json',
    format: 'json',
    configText: formatStandardJson(info.command, args),
    cliCommand: fullCmdArgs,
    notes:
      'Standard stdio MCP 2.0 configuration supported by Cursor, Windsurf, VS Code, Zed, Continue, and local LLM hosts. Raw data files stay read-only; Tier 3 NIST builds are never exposed.',
  };
}
