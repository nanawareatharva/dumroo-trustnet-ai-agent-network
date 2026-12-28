export type AgentSkill = {
  id: string;
  name?: string;
  description: string;
  version?: string;
};

export type AgentCard = {
  agent_id: string;
  name: string;
  public_key: string;
  owner: string;
  skills: AgentSkill[];
  permissions: string[];
  endpoint: string;
  issued_at: string;
  signature: string;
};

export type AgentStatus = "active" | "probation" | "quarantined" | "suspended";

export type TrustState = {
  agent_id: string;
  score: number;
  status: AgentStatus;
  alpha: number;
  beta: number;
  suspect_ring?: boolean;
  tasks_completed?: number;
};

export type AgentSummary = {
  agent_id: string;
  name: string;
  public_key: string;
  owner: string;
  skills: AgentSkill[];
  permissions: string[];
  endpoint: string;
  status: AgentStatus;
  suspect_ring: boolean;
  registered_at: string;
  tasks_completed: number;
  trust_score: number;
  score: number;
  alpha: number;
  beta: number;
};

export type TrustHistoryPoint = {
  timestamp: string;
  score: number;
  delta: number;
  task_id: string | null;
  outcome: string;
  rater_id: string;
  rater_trust: number;
};

export type Envelope = {
  msg_id: string;
  from: string;
  to: string;
  type: "task_request" | "task_result" | "rating";
  task_id: string;
  payload: Record<string, unknown>;
  timestamp: string;
  nonce: string;
  signature: string;
  verified: boolean;
};

export type LedgerEvent = {
  seq: number;
  timestamp: string;
  event_type: string;
  prev_hash: string;
  hash: string;
  payload: Record<string, unknown> & {
    envelope?: Envelope;
    task_id?: string;
    from?: string;
    to?: string;
    claimed_from?: string;
    verified?: boolean;
    attack?: string;
  };
};

export type AttackChange = {
  agent_id: string;
  name: string;
  before: number;
  after: number;
  status: AgentStatus;
  suspect_ring: boolean;
  is_new: boolean;
};

export type AttackResult = {
  attack: "impersonation" | "fake_reviews" | "bad_work";
  run_id: string;
  state: "running" | "completed" | "failed";
  exit_code?: number;
  started_at: string;
  finished_at?: string;
  stdout: string;
  stderr: string;
  changes: AttackChange[];
};

export type OverviewData = {
  paused: boolean;
  chain_valid: boolean;
  chain_error: string | null;
  event_count: number;
  active_agents: number;
  total_agents: number;
  tasks_completed: number;
  attacks_survived: number;
  survived_list: string[];
  network_trust_avg: number;
  attack_results: Record<string, AttackResult>;
};

export type TaskListItem = {
  task_id: string;
  requester_id: string;
  requester_name: string;
  worker_id: string;
  worker_name: string;
  skill_id: string;
  status: string;
  created_at: string;
  updated_at: string;
  rating_outcome: string | null;
  certificate_summary: string | null;
};

export type TaskTraceStep = {
  seq: number;
  timestamp: string;
  event_type: string;
  verified: boolean;
  prev_hash: string;
  hash: string;
  payload: Record<string, unknown>;
  envelope: Envelope | null;
};

export type TaskTraceResponse = {
  task_id: string;
  task: Record<string, unknown> | null;
  agents_map: Record<string, string>;
  certificate: {
    task_id: string;
    summary: string;
    issued_at: string;
    signature: string;
  } | null;
  registry_public_key: string;
  steps: TaskTraceStep[];
};

export type AgentDetailResponse = {
  card: AgentCard;
  trust: TrustState;
  trust_history: TrustHistoryPoint[];
  tasks: {
    task_id: string;
    requester_id: string;
    worker_id: string;
    skill_id: string;
    status: string;
    created_at: string;
    updated_at: string;
  }[];
};
