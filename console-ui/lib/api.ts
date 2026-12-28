import type {
  AgentDetailResponse,
  AgentSummary,
  AttackResult,
  LedgerEvent,
  OverviewData,
  TaskListItem,
  TaskTraceResponse,
} from "./types";

export const API_BASE =
  process.env.NEXT_PUBLIC_REGISTRY_URL?.replace(/\/$/, "") || "http://127.0.0.1:8000";

export const WS_URL = API_BASE.replace(/^http/, "ws") + "/ws/events";

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`API ${res.status}: ${text}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  overview: () => fetchJson<OverviewData>("/api/overview"),
  agents: () => fetchJson<{ agents: AgentSummary[] }>("/api/agents"),
  agentDetail: (agentId: string) =>
    fetchJson<AgentDetailResponse>(`/api/agents/${encodeURIComponent(agentId)}`),
  tasks: () => fetchJson<{ tasks: TaskListItem[] }>("/api/tasks"),
  taskTrace: (taskId: string) =>
    fetchJson<TaskTraceResponse>(`/api/tasks/${encodeURIComponent(taskId)}/trace`),
  log: (params: { after?: number; type?: string; agent?: string; q?: string; limit?: number } = {}) => {
    const qs = new URLSearchParams();
    if (params.after !== undefined) qs.set("after", String(params.after));
    if (params.type && params.type !== "all") qs.set("type", params.type);
    if (params.agent && params.agent !== "all") qs.set("agent", params.agent);
    if (params.q) qs.set("q", params.q);
    if (params.limit) qs.set("limit", String(params.limit));
    const qStr = qs.toString();
    return fetchJson<{
      chain_valid: boolean;
      chain_error: string | null;
      total: number;
      events: LedgerEvent[];
    }>(`/api/log${qStr ? `?${qStr}` : ""}`);
  },
  attackResults: () => fetchJson<{ results: Record<string, AttackResult> }>("/api/attacks/results"),
  runAttack: (name: "impersonation" | "fake_reviews" | "bad_work") =>
    fetchJson<{ status: string; attack: string; run_id: string }>(`/api/attacks/${name}/run`, {
      method: "POST",
      body: "{}",
    }),
  suspendAgent: (agentId: string) =>
    fetchJson<{ status: string; agent_id: string }>(
      `/api/console/suspend/${encodeURIComponent(agentId)}`,
      { method: "POST", body: "{}" }
    ),
  resumeAgent: (agentId: string) =>
    fetchJson<{ status: string; agent_id: string }>(
      `/api/console/resume/${encodeURIComponent(agentId)}`,
      { method: "POST", body: "{}" }
    ),
  pauseNetwork: () =>
    fetchJson<{ paused: boolean }>("/api/console/pause", { method: "POST", body: "{}" }),
  resumeNetwork: () =>
    fetchJson<{ paused: boolean }>("/api/console/resume", { method: "POST", body: "{}" }),
  runPipeline: (topic: string) =>
    fetchJson<{ status: string; topic: string }>("/api/pipeline/run", {
      method: "POST",
      body: JSON.stringify({ topic }),
    }),
};
