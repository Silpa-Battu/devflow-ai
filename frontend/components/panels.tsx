"use client";

import { useState } from "react";
import type { Assessment, CIReport, Check, Finding, Risk } from "@/lib/types";
import { Card, Pill } from "./ui";

const STATUS = {
  blocked: { icon: "⛔", label: "Blocked", style: "border-red-500/50 bg-red-500/10 text-red-200" },
  insufficient_evidence: { icon: "❔", label: "Insufficient evidence", style: "border-slate-500/50 bg-slate-500/10 text-slate-200" },
  ready_with_warnings: { icon: "⚠️", label: "Ready with warnings", style: "border-amber-500/50 bg-amber-500/10 text-amber-200" },
  ready: { icon: "✅", label: "Ready", style: "border-emerald-500/50 bg-emerald-500/10 text-emerald-200" },
} as const;

export function StatusBanner({ a }: { a: Assessment }) {
  const s = STATUS[a.status];
  return (
    <div id="release" className={`scroll-mt-6 rounded-2xl border p-6 ${s.style}`}>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="text-xs uppercase tracking-widest opacity-70">Release recommendation</p>
          <p className="mt-1 text-3xl font-bold">{s.icon} {s.label}</p>
          <p className="mt-2 max-w-2xl text-sm opacity-90">{a.recommendation}</p>
        </div>
        <div className="text-right text-xs opacity-70">
          <p>Commits <code>{a.base_commit.slice(0, 7)}..{a.head_commit.slice(0, 7)}</code></p>
          <p>Assessment <code>{a.id}</code></p>
          <p>{new Date(a.created_at).toLocaleString()}</p>
        </div>
      </div>
      {[...a.blockers.map((t) => ["Blocker", t]), ...a.missing_evidence.map((t) => ["Missing", t])].map(([k, t]) => (
        <p key={t} className="mt-3 rounded-md bg-black/20 px-3 py-2 text-sm"><b>{k}:</b> {t}</p>
      ))}
    </div>
  );
}

const CHECK_ICON: Record<Check["result"], string> = { pass: "✅", fail: "❌", warning: "⚠️", missing: "❔" };

export function ChecksPanel({ checks }: { checks: Check[] }) {
  return (
    <Card title="Checks" subtitle="What DevFlow verified before recommending">
      <ul className="space-y-2">
        {checks.map((c) => (
          <li key={c.check} className="flex items-start gap-3 text-sm">
            <span>{CHECK_ICON[c.result]}</span>
            <span className="w-44 shrink-0 font-medium text-slate-200">{c.check}</span>
            <span className="text-slate-400">{c.detail}</span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

export function RiskPanel({ risk }: { risk: Risk }) {
  return (
    <Card title="Risk & user impact" subtitle={risk.method}
      right={<Pill tone={risk.level}>{risk.level.toUpperCase()} · score {risk.score}</Pill>}>
      <p className="mb-4 text-sm text-slate-300">{risk.impact.summary}</p>
      <div className="grid gap-5 lg:grid-cols-2">
        <div>
          <h3 className="mb-2 text-xs font-semibold uppercase text-slate-400">Why this score</h3>
          <ul className="space-y-1.5 text-sm">
            {risk.factors.map((f) => (
              <li key={f.factor} className="flex gap-2">
                <span className={`w-8 shrink-0 text-right font-mono ${f.points > 0 ? "text-orange-300" : f.points < 0 ? "text-emerald-300" : "text-slate-500"}`}>
                  {f.points > 0 ? `+${f.points}` : f.points}
                </span>
                <span><b className="text-slate-200">{f.factor}.</b> <span className="text-slate-400">{f.detail}</span></span>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h3 className="mb-2 text-xs font-semibold uppercase text-slate-400">Rollout plan</h3>
          <ul className="list-disc space-y-1.5 pl-5 text-sm text-slate-300">
            {risk.rollout.map((r) => <li key={r}>{r}</li>)}
          </ul>
        </div>
      </div>
      {risk.missing_information.length > 0 && (
        <p className="mt-4 text-xs text-slate-500">Not considered: {risk.missing_information.join(" ")}</p>
      )}
    </Card>
  );
}

function minutes(s: number | null) {
  return s == null ? "" : `${Math.round(s / 60)} min`;
}

export function CiPanel({ ci, status, onExplain }: {
  ci: CIReport | null; status: string; onExplain?: (errorText: string, question: string) => void;
}) {
  if (!ci) return <Card title="CI/CD pipeline"><p className="text-sm text-slate-400">Not requested.</p></Card>;
  return (
    <Card title="CI/CD pipeline" subtitle="GitHub Actions runs for the head commit"
      right={<Pill tone={status === "passed" ? "none" : status === "failed" ? "critical" : "info"}>{status}</Pill>}>
      <ul className="space-y-3">
        {ci.runs.map((run) => (
          <li key={run.url} className="rounded-lg border border-slate-800 p-3">
            <div className="flex items-center justify-between text-sm">
              <a href={run.url} target="_blank" rel="noreferrer" className="font-medium text-slate-200 hover:text-violet-300">
                {run.conclusion === "success" ? "✅" : run.conclusion ? "❌" : "⏳"} {run.name}
              </a>
              <span className="text-xs text-slate-500">{minutes(run.duration_seconds)}</span>
            </div>
            {run.failed_jobs.map((job) => (
              <div key={job.url} className="mt-3 rounded-md bg-black/30 p-3 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-slate-200">
                    Job <b>{job.name}</b> failed at step <b>{job.failed_step ?? "unknown"}</b>
                  </p>
                  {onExplain && job.analysis && (
                    <button onClick={() => onExplain(
                      [...(job.analysis?.failed_tasks ?? []).map((t) => `> Task ${t} FAILED`),
                       ...(job.analysis?.failed_tests ?? []).map((t) => `${t} FAILED`),
                       ...(job.analysis?.errors ?? []).map((e) => e.line)].join("\n"),
                      `Why did the CI job "${job.name}" fail at step "${job.failed_step ?? ""}" and how do I fix it?`)}
                      className="rounded-md border border-violet-500/60 px-2.5 py-1 text-xs text-violet-200 hover:bg-violet-500/10">
                      Explain this failure
                    </button>
                  )}
                </div>
                {job.analysis ? (
                  <>
                    {job.analysis.errors.slice(0, 2).map((e) => (
                      <pre key={e.line_number} className="mt-2 overflow-x-auto whitespace-pre-wrap rounded bg-slate-950 p-2 font-mono text-xs text-red-300">
                        <span className="text-slate-500">log line {e.line_number} · confirmed</span>{"\n"}{e.line}
                      </pre>
                    ))}
                    {job.analysis.failed_tests.length > 0 && (
                      <p className="mt-2 text-xs text-slate-400">Failing tests: {job.analysis.failed_tests.slice(0, 3).join(", ")}</p>
                    )}
                    {job.analysis.hypotheses.slice(0, 1).map((h) => (
                      <div key={h.title} className="mt-2 rounded border border-violet-500/30 bg-violet-500/5 p-2">
                        <p className="text-xs uppercase tracking-wide text-violet-300">Hypothesis · {h.title}</p>
                        <p className="mt-1 text-slate-300">{h.likely_cause}</p>
                        <ul className="mt-1 list-disc pl-5 text-xs text-slate-400">
                          {h.next_steps.map((s) => <li key={s}>{s}</li>)}
                        </ul>
                      </div>
                    ))}
                  </>
                ) : (
                  <p className="mt-1 text-xs text-slate-500">{job.log_error}</p>
                )}
              </div>
            ))}
          </li>
        ))}
        {ci.runs.length === 0 && <p className="text-sm text-slate-400">No workflow runs for this commit.</p>}
      </ul>
      {ci.optimizations.length > 0 && (
        <div className="mt-4">
          <h3 className="mb-2 text-xs font-semibold uppercase text-slate-400">Pipeline optimizations</h3>
          <ul className="space-y-1.5 text-sm">
            {ci.optimizations.map((o) => (
              <li key={o.title + o.evidence} className="text-slate-300">
                <b>{o.title}</b> <span className="text-slate-500">({o.evidence})</span>
                <span className="block text-xs text-slate-400">{o.impact}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  );
}

export function FindingsPanel({ findings, onExplain }: { findings: Finding[]; onExplain?: (f: Finding) => void }) {
  const [open, setOpen] = useState<string | null>(null);
  return (
    <Card id="findings" title={`Findings (${findings.length})`}
      subtitle="Rule = confirmed by a fixed check · AI = hypothesis to verify against the evidence">
      {findings.length === 0 && <p className="text-sm text-slate-400">No findings for this change.</p>}
      <ul className="divide-y divide-slate-800">
        {findings.map((f) => (
          <li key={f.id} className="py-2">
            <button onClick={() => setOpen(open === f.id ? null : f.id)} className="flex w-full items-center gap-3 text-left text-sm">
              <Pill tone={f.severity}>{f.severity}</Pill>
              <span className={`text-xs ${f.source === "rule" ? "text-emerald-400" : "text-violet-300"}`}>
                {f.source === "rule" ? "RULE" : "AI"}
              </span>
              <span className="flex-1 text-slate-200">{f.title}</span>
              <code className="text-xs text-slate-500">{f.file_path.split("/").slice(-2).join("/")}:{f.line_start}</code>
            </button>
            {open === f.id && (
              <div className="mt-2 space-y-2 pl-2 text-sm text-slate-300">
                <p>{f.description}</p>
                <pre className="overflow-x-auto rounded bg-slate-950 p-2 font-mono text-xs text-slate-300">{f.evidence}</pre>
                <p><b>Recommendation:</b> {f.recommendation}</p>
                <p className="text-xs text-slate-500">
                  {f.file_path}:{f.line_start} · confidence {f.confidence} · {f.limitations}
                </p>
                {onExplain && (
                  <button onClick={() => onExplain(f)}
                    className="rounded-md border border-violet-500/60 px-2.5 py-1 text-xs text-violet-200 hover:bg-violet-500/10">
                    Explain this and how to fix it
                  </button>
                )}
              </div>
            )}
          </li>
        ))}
      </ul>
    </Card>
  );
}
