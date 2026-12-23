// Typed client for the SYNTRA backend. No secrets live in the browser.
export type Workspace = { id: string; name: string; organisation: string; event_type: string;
  description: string; start_date: string; end_date: string };
export type Health = { llm_configured: boolean; model: string; setup_message: string | null };
export type Agent = { key: string; name: string; responsibilities: string;
  tools: { name: string; requires_approval: boolean }[] };
export type Plan = { objective: string; reasoning_summary: string;
  selected_agents: { agent: string; reason: string }[];
  tasks: { key: string; agent: string; instruction: string; depends_on: string[] }[] };
export type Result = { summary: string; highlights: string[]; conflicts: string[]; unresolved: string[] };
export type Run = { id: string; command: string; status: string; plan: Plan | null; result: Result | null;
  error: string | null; created_at: string; input_tokens: number; output_tokens: number };
export type Task = { id: string; task_key: string; agent: string; instruction: string; depends_on: string[];
  input_context: unknown; output: unknown; status: string; error: string | null;
  started_at: string | null; finished_at: string | null };
export type ToolCall = { id: string; task_id: string; agent: string; tool: string; arguments: unknown;
  result: unknown; status: string; created_at: string };
export type Approval = { id: string; run_id: string; task_id: string; agent: string; tool: string;
  arguments: Record<string, unknown>; original_arguments: unknown; summary: string; reason: string;
  status: string; decided_by: string | null; decided_at: string | null; outcome: unknown; created_at: string };
export type RunDetail = { run: Run; tasks: Task[]; tool_calls: ToolCall[]; approvals: Approval[] };
export type RunEvent = { seq: number; type: string; created_at: string; data: Record<string, any> };
export type Dashboard = { participants: number; teams: number; pending_registrations: number; events: number;
  scheduled: number; with_venue: number; hard_conflicts: string[]; pending_approvals: number;
  venue_utilisation: { venue: string; percent: number }[];
  readiness: { score: number; areas: { area: string; done: number; total: number; percent: number }[] };
  agent_activity: { agent: string; tasks: number; failed: number }[];
  recent_runs: { id: string; command: string; status: string; created_at: string }[] };

async function request<T>(url: string, body?: unknown): Promise<T> {
  const response = await fetch(url, body === undefined ? undefined : {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.error ?? `Request failed (${response.status})`);
  return payload as T;
}

export const api = {
  health: () => request<Health>("/api/health"),
  agents: () => request<Agent[]>("/api/agents"),
  workspaces: () => request<Workspace[]>("/api/workspaces"),
  dashboard: (ws: string) => request<Dashboard>(`/api/workspaces/${ws}/dashboard`),
  section: (ws: string, name: string) => request<Record<string, unknown>[]>(`/api/workspaces/${ws}/data/${name}`),
  runs: (ws: string) => request<Run[]>(`/api/runs?workspace_id=${ws}`),
  run: (id: string) => request<RunDetail>(`/api/runs/${id}`),
  start: (workspace_id: string, command: string) =>
    request<{ run_id: string }>("/api/runs", { workspace_id, command }),
  approvals: (ws: string) => request<Approval[]>(`/api/approvals?workspace_id=${ws}`),
  decide: (id: string, decision: string, args?: unknown) =>
    request<Approval>(`/api/approvals/${id}/decision`, { decision, arguments: args ?? null }),
  activity: (ws: string) => request<{ tool_calls: ToolCall[]; tasks: any[]; audit: any[] }>(
    `/api/activity?workspace_id=${ws}`),
  reset: () => request("/api/admin/reset", {}),
};
