import { describe, expect, it } from 'vitest';
import type { MCPInfoResponse } from './core';
import { buildMcpArgs, formatMcpPreset } from './mcpConfig';

const MOCK_INFO: MCPInfoResponse = {
  available: true,
  command: 'C:\\Program Files\\ElementBench\\elementbench-mcp.exe',
  base_args: [],
  default_data_dir: 'C:\\Users\\Lab\\AppData\\Local\\elementbench',
  default_output_dir: 'C:\\Users\\Lab\\AppData\\Local\\elementbench',
  install_hint: null,
};

describe('mcpConfig formatters', () => {
  it('builds --data-dir and --output-dir arguments cleanly', () => {
    expect(buildMcpArgs(['mcp'], 'C:\\data\\libs', 'C:\\out\\studies')).toEqual([
      'mcp',
      '--data-dir',
      'C:\\data\\libs',
      '--output-dir',
      'C:\\out\\studies',
    ]);
    expect(buildMcpArgs([], '', '  ')).toEqual([]);
  });

  it('produces valid JSON for Claude, Gemini, and Other clients', () => {
    for (const kind of ['claude', 'gemini', 'other'] as const) {
      const preset = formatMcpPreset(kind, MOCK_INFO, 'C:\\Lab Data\\LIBS', 'C:\\Lab Out');
      expect(preset.format).toBe('json');
      const parsed = JSON.parse(preset.configText);
      expect(parsed.mcpServers.elementbench.command).toBe(MOCK_INFO.command);
      expect(parsed.mcpServers.elementbench.args).toEqual([
        '--data-dir',
        'C:\\Lab Data\\LIBS',
        '--output-dir',
        'C:\\Lab Out',
      ]);
    }
  });

  it('produces valid escaped TOML and CLI command for OpenAI / Codex', () => {
    const preset = formatMcpPreset('openai', MOCK_INFO, 'C:\\Lab Data', 'C:\\Lab Out');
    expect(preset.format).toBe('toml');
    expect(preset.configText).toContain('[mcp_servers.elementbench]');
    expect(preset.configText).toContain('C:\\\\Program Files\\\\ElementBench\\\\elementbench-mcp.exe');
    expect(preset.cliCommand).toContain('codex mcp add elementbench --');
  });
});
