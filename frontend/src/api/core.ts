/**
 * Instrument-agnostic `/api/core/...` endpoints (status & background jobs).
 */

import { apiFetch, type JobStatusResponse, encodeFileKey } from './http';
import type { components } from './schema';

export type CoreStatusResponse = components['schemas']['CoreStatusResponse'];
export type JobListResponse = components['schemas']['JobListResponse'];
export type DocListResponse = components['schemas']['DocListResponse'];
export type DocResponse = components['schemas']['DocResponse'];
export type UpdateCheckResponse = components['schemas']['UpdateCheckResponse'];
export type MCPInfoResponse = components['schemas']['MCPInfoResponse'];
export type MCPTestRequest = components['schemas']['MCPTestRequest'];
export type MCPTestResponse = components['schemas']['MCPTestResponse'];

/** Check app version, data paths, and SessionStore memory stats. */
export function getCoreStatus(): Promise<CoreStatusResponse> {
  return apiFetch<CoreStatusResponse>('/api/core/status');
}

/** List recent and active background jobs (`GET /api/core/jobs`). */
export function listJobs(): Promise<JobListResponse> {
  return apiFetch<JobListResponse>('/api/core/jobs');
}

/** Request cooperative cancellation of a queued or running job (`DELETE /api/core/jobs/{id}`). */
export async function cancelJob(jobId: string): Promise<JobStatusResponse> {
  return apiFetch<JobStatusResponse>(`/api/core/jobs/${encodeURIComponent(jobId)}`, {
    method: 'DELETE',
  });
}

/** List all documents (`GET /api/core/docs`). */
export function listDocs(): Promise<DocListResponse> {
  return apiFetch<DocListResponse>('/api/core/docs');
}

/** Get a specific document by ID (`GET /api/core/docs/{id}`). */
export function getDoc(docId: string): Promise<DocResponse> {
  return apiFetch<DocResponse>(`/api/core/docs/${encodeFileKey(docId)}`);
}

/** Check GitHub Releases for a newer version (`GET /api/core/update-check`). */
export function checkForUpdate(): Promise<UpdateCheckResponse> {
  return apiFetch<UpdateCheckResponse>('/api/core/update-check');
}

/** Detect the local MCP command, base arguments, and default folders (`GET /api/core/mcp-info`). */
export function getMcpInfo(): Promise<MCPInfoResponse> {
  return apiFetch<MCPInfoResponse>('/api/core/mcp-info');
}

/** Run a live handshake/smoke check against the local MCP server (`POST /api/core/mcp-test`). */
export function testMcpServer(body: MCPTestRequest = {}): Promise<MCPTestResponse> {
  return apiFetch<MCPTestResponse>('/api/core/mcp-test', {
    method: 'POST',
    body: JSON.stringify(body),
  });
}