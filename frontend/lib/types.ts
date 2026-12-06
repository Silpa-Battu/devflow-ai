// Shapes of the data returned by the DevFlow AI backend (see backend/app/schemas).

export type Severity = "critical" | "high" | "medium" | "low" | "info";
export type ReleaseStatus = "ready" | "ready_with_warnings" | "blocked" | "insufficient_evidence";

export interface Health {
  status: string;
  ollama: "reachable" | "unreachable";
  model: string;
  model_installed: boolean;
  ai_enabled?: boolean;
  decisions_locked?: boolean;
}

export interface Finding {
  id: string;
  category: string;
  severity: Severity;
  title: string;
  description: string;
  file_path: string;
  line_start: number;
  line_end: number;
  evidence: string;
  recommendation: string;
  confidence: string;
  limitations: string;
  source: "rule" | "llm";
  rule_id?: string | null;
}

export interface Check {
  check: string;
  result: "pass" | "fail" | "warning" | "missing";
  detail: string;
}

export interface RiskFactor {
  factor: string;
  points: number;
  detail: string;
  evidence: string[];
}

export interface ImpactArea {
  area: string;
  users_affected: string;
  why: string;
  advice: string;
  files: string[];
}

export interface Risk {
  level: "low" | "medium" | "high" | "critical";
  score: number;
  factors: RiskFactor[];
  impact: { summary: string; areas: ImpactArea[] };
  rollout: string[];
  confidence: string;
  missing_information: string[];
  method: string;
}

export interface LogError {
  category: string;
  title: string;
  line_number: number;
  line: string;
}

export interface Hypothesis {
  category: string;
  title: string;
  likely_cause: string;
  based_on: string;
  next_steps: string[];
}

export interface FailedJob {
  name: string;
  conclusion: string | null;
  failed_step: string | null;
  url: string;
  analysis: {
    summary: string;
    failed_tasks: string[];
    failed_tests: string[];
    errors: LogError[];
    hypotheses: Hypothesis[];
  } | null;
  log_error: string | null;
}

export interface WorkflowRun {
  name: string;
  status: string;
  conclusion: string | null;
  url: string;
  duration_seconds: number | null;
  failed_jobs: FailedJob[];
}

export interface Suggestion {
  kind: string;
  title: string;
  detail: string;
  evidence: string;
  impact: string;
}

export interface CIReport {
  status: string;
  runs: WorkflowRun[];
  optimizations: Suggestion[];
  missing_information: string[];
}

export interface Decision {
  decision: "approve" | "reject" | null;
  reviewer: string | null;
  note: string | null;
  decided_at: string | null;
  overrode_recommendation: boolean;
}

export interface Assessment {
  id: string;
  created_at: string;
  repo_id: string;
  pr_number: number | null;
  base_commit: string;
  head_commit: string;
  review_id: string | null;
  status: ReleaseStatus;
  recommendation: string;
  blockers: string[];
  missing_evidence: string[];
  warnings: string[];
  checks: Check[];
  findings: Finding[];
  risk: Risk;
  ci_status: string;
  ci: CIReport | null;
  decision: Decision;
}

export interface PullInfo {
  repo_id: string;
  number: number;
  title: string;
  author: string;
  state: string;
  url: string;
  base_ref: string;
  head_ref: string;
  additions: number;
  deletions: number;
  github_changed_files: number;
}

export interface ChangeSet {
  files_changed: number;
  lines_added: number;
  lines_deleted: number;
}

export interface PullImport {
  pull: PullInfo;
  changes: ChangeSet;
}

export interface RepoInfo {
  id: string;
  owner: string;
  name: string;
  url: string;
  detection: { platforms: string[]; languages: Record<string, number> };
}

export interface ReviewJob {
  id: string;
  status: "queued" | "running" | "completed" | "failed" | "interrupted";
  progress: { done: number; total: number; current_file: string | null };
  error: string | null;
}

export interface Summary {
  repositories: number;
  assessments: number;
  decisions: number;
  by_status: Record<ReleaseStatus, number>;
  by_risk: Record<"low" | "medium" | "high" | "critical", number>;
  findings_by_severity: Record<Severity, number>;
  ci_results: { passed: number; failed: number; other: number };
  average_analysis_seconds: number | null;
  recent: {
    id: string;
    repo_id: string;
    pr_number: number | null;
    status: ReleaseStatus;
    risk: string;
    ci_status: string;
    decision: "approve" | "reject" | null;
    reviewer: string | null;
    created_at: string;
  }[];
}

export interface CodeContext {
  path: string;
  line: number;
  start: number;
  end: number;
  code: string;
}

export interface Explanation {
  summary: string;
  what_happened: string;
  root_causes: { cause: string; based_on: string; confidence: string; grounded: boolean }[];
  fix_steps: { step: string; detail: string; code?: string }[];
  verify: string;
  prevent: string;
  missing_information: string;
  source: "ai" | "devflow-rules";
  model?: string;
  ai_error?: string;
}

export interface ExplainStart {
  facts: {
    question: string;
    log: { summary: string; errors: LogError[]; failed_tasks: string[]; failed_tests: string[] } | null;
    code: CodeContext[];
    finding: Finding | null;
    has_facts: boolean;
  };
  quick: Explanation;
  job_id: string | null;
}

export interface ExplainJob {
  id: string;
  status: "queued" | "running" | "completed" | "failed" | "interrupted";
  error: string | null;
  result: Explanation | null;
}

export interface AssistantSeed {
  key: number;
  error_text?: string;
  question?: string;
  finding?: Finding;
}
