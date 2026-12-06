"use client";

import type { Assessment, Health, ReleaseStatus, Summary } from "@/lib/types";
import { Icon } from "./icons";

const NAV = [
  ["home", "Dashboard", "#top"],
  ["code", "Repository Analysis", "#analyze"],
  ["search", "Code Review", "#findings"],
  ["play", "Pipeline Insights", "#pipeline"],
  ["rocket", "Release Advisor", "#release"],
  ["shield", "AI Assistant", "#assistant"],
];

export function Sidebar({ health, offline }: { health: Health | null; offline: boolean }) {
  const aiReady = health?.ollama === "reachable" && health.model_installed;
  return (
    <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col border-r border-white/5 bg-[#0b0b1e] p-5 lg:flex">
      <div className="mb-8 flex items-center gap-3">
        <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-violet-500 to-indigo-600 text-lg font-bold">∞</div>
        <div>
          <p className="text-lg font-semibold">DevFlow <span className="text-violet-400">AI</span></p>
          <p className="text-xs text-slate-500">Build · Analyze · Release</p>
        </div>
      </div>
      <nav className="space-y-1">
        {NAV.map(([icon, label, href], i) => (
          <a key={label} href={href}
            className={`flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition ${i === 0 ? "bg-violet-600 text-white shadow-lg shadow-violet-900/40" : "text-slate-400 hover:bg-white/5 hover:text-slate-200"}`}>
            <Icon name={icon} /> {label}
          </a>
        ))}
      </nav>
      <div className="mt-auto rounded-xl border border-white/5 bg-white/[0.03] p-4 text-sm">
        <p className="flex items-center gap-2 font-medium">
          <span className={`h-2.5 w-2.5 rounded-full ${offline ? "bg-red-500" : "bg-emerald-400"}`} />
          {offline ? "Backend offline" : "System online"}
        </p>
        <p className="mt-1 text-xs text-slate-500">
          {offline ? "Server offline or waking up" : health?.ai_enabled === false ? "AI runs locally (devflow --ai)"
            : aiReady ? `Ollama · ${health?.model}` : "Ollama · model unavailable"}
        </p>
      </div>
    </aside>
  );
}

export function MobileBar({ health, offline }: { health: Health | null; offline: boolean }) {
  const aiReady = health?.ollama === "reachable" && health.model_installed;
  return (
    <div className="flex items-center justify-between rounded-2xl border border-white/5 bg-[#0b0b1e] px-4 py-3 lg:hidden">
      <div className="flex items-center gap-2">
        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-violet-500 to-indigo-600 font-bold">∞</div>
        <p className="font-semibold">DevFlow <span className="text-violet-400">AI</span></p>
      </div>
      <p className="flex items-center gap-2 text-xs text-slate-400">
        <span className={`h-2 w-2 rounded-full ${offline ? "bg-red-500" : "bg-emerald-400"}`} />
        {offline ? "Backend offline" : health?.ai_enabled === false ? "Online · AI runs locally" : aiReady ? `Online · ${health?.model}` : "Online · AI unavailable"}
      </p>
    </div>
  );
}

const FEATURES = [
  ["check", "Code review", "with evidence"],
  ["shield", "Explained risk", "and user impact"],
  ["chart", "CI/CD failure", "analysis"],
  ["rocket", "Release", "recommendations"],
];

export function Hero({ children }: { children: React.ReactNode }) {
  return (
    <section id="analyze" className="relative overflow-hidden rounded-2xl border border-violet-500/20 bg-gradient-to-br from-[#1a1442] via-[#14123a] to-[#0d1030] p-8">
      <div className="pointer-events-none absolute -right-20 -top-20 h-72 w-72 rounded-full bg-violet-600/20 blur-3xl" />
      <div className="relative grid gap-8 xl:grid-cols-[1.3fr_1fr]">
        <div>
          <h1 className="text-3xl font-bold md:text-4xl">Welcome to <span className="text-violet-400">DevFlow AI</span></h1>
          <p className="mt-3 max-w-xl text-slate-300">
            Your assistant for mobile code review, CI/CD analysis and release decisions.
            Paste a GitHub pull request to get an explained recommendation. You make the final call.
          </p>
          <div className="mt-6">{children}</div>
        </div>
        <div className="grid grid-cols-2 content-center gap-3">
          {FEATURES.map(([icon, a, b]) => (
            <div key={a} className="flex items-center gap-3 rounded-xl border border-white/10 bg-white/[0.04] px-4 py-3 text-sm">
              <span className="text-violet-300"><Icon name={icon} /></span>
              <span className="leading-tight">{a}<br /><span className="text-slate-400">{b}</span></span>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

function Stat({ icon, tone, label, value, hint }: { icon: string; tone: string; label: string; value: string; hint: string }) {
  return (
    <div className="flex items-center gap-4 rounded-2xl border border-white/5 bg-[#12122b] p-5">
      <div className={`flex h-12 w-12 items-center justify-center rounded-xl ${tone}`}><Icon name={icon} className="h-6 w-6" /></div>
      <div>
        <p className="text-sm text-slate-400">{label}</p>
        <p className="text-2xl font-bold">{value}</p>
        <p className="text-xs text-slate-500">{hint}</p>
      </div>
    </div>
  );
}

export function StatCards({ s }: { s: Summary | null }) {
  const ciTotal = s ? s.ci_results.passed + s.ci_results.failed : 0;
  const issues = s ? s.findings_by_severity.critical + s.findings_by_severity.high + s.findings_by_severity.medium : 0;
  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <Stat icon="db" tone="bg-violet-500/15 text-violet-300" label="Repositories analyzed"
        value={s ? String(s.repositories) : "–"} hint={s ? `${s.assessments} release assessments` : "loading"} />
      <Stat icon="check" tone="bg-emerald-500/15 text-emerald-300" label="CI passed"
        value={s && ciTotal ? `${Math.round((s.ci_results.passed / ciTotal) * 100)}%` : "–"}
        hint={ciTotal ? `${s?.ci_results.passed} of ${ciTotal} assessed commits` : "no CI results yet"} />
      <Stat icon="alert" tone="bg-orange-500/15 text-orange-300" label="Risks found"
        value={s ? String(issues) : "–"} hint="critical + high + medium findings" />
      <Stat icon="clock" tone="bg-sky-500/15 text-sky-300" label="Avg. analysis time"
        value={s?.average_analysis_seconds != null ? `${Math.round(s.average_analysis_seconds)}s` : "–"}
        hint="rules + risk + CI (AI review excluded)" />
    </div>
  );
}

const STAGE_STYLE = {
  pass: ["border-emerald-400 text-emerald-300 bg-emerald-500/10", "Passed", "text-emerald-400"],
  warning: ["border-amber-400 text-amber-300 bg-amber-500/10", "Warning", "text-amber-400"],
  fail: ["border-red-400 text-red-300 bg-red-500/10", "Failed", "text-red-400"],
  missing: ["border-slate-500 text-slate-400 bg-slate-500/10", "Missing", "text-slate-400"],
} as const;

export function StagePipeline({ a }: { a: Assessment }) {
  const find = (name: string) => a.checks.find((c) => c.check === name)?.result ?? "missing";
  const worst = (...r: string[]) =>
    (["fail", "missing", "warning", "pass"].find((x) => r.includes(x)) ?? "pass") as keyof typeof STAGE_STYLE;
  const decision = a.decision.decision;
  const stages: [string, string, keyof typeof STAGE_STYLE, string?][] = [
    ["code", "Code checks", worst(find("Critical findings"), find("High-severity findings"))],
    ["search", "AI review", worst(find("AI code review"))],
    ["play", "CI/CD", worst(find("CI/CD pipeline"))],
    ["shield", "Risk", worst(find("Release risk"))],
    ["rocket", "Human decision", decision === "approve" ? "pass" : decision === "reject" ? "fail" : "missing",
      decision ? (decision === "approve" ? "Approved" : "Rejected") : "Pending"],
  ];
  return (
    <div className="flex items-start justify-between gap-2">
      {stages.map(([icon, label, state, text], i) => (
        <div key={label} className="flex flex-1 items-start">
          <div className="flex flex-1 flex-col items-center text-center">
            <div className={`flex h-12 w-12 items-center justify-center rounded-full border-2 ${STAGE_STYLE[state][0]}`}>
              <Icon name={icon} />
            </div>
            <p className="mt-2 text-sm font-medium">{label}</p>
            <p className={`text-xs ${STAGE_STYLE[state][2]}`}>{text ?? STAGE_STYLE[state][1]}</p>
          </div>
          {i < stages.length - 1 && <div className="mt-6 h-0.5 flex-1 bg-white/10" />}
        </div>
      ))}
    </div>
  );
}

const RISK_COLORS: Record<string, string> = { low: "#34d399", medium: "#fbbf24", high: "#fb923c", critical: "#f87171" };

export function RiskDonut({ s }: { s: Summary | null }) {
  const entries = s ? (Object.entries(s.by_risk) as [string, number][]) : [];
  const total = entries.reduce((n, [, v]) => n + v, 0);
  const r = 40, c = 2 * Math.PI * r;
  let offset = 0;
  return (
    <div className="flex items-center gap-6">
      <svg viewBox="0 0 100 100" className="h-32 w-32 -rotate-90">
        <circle cx="50" cy="50" r={r} fill="none" stroke="#1e1b3a" strokeWidth="12" />
        {total > 0 && entries.map(([level, v]) => {
          const len = (v / total) * c;
          const el = <circle key={level} cx="50" cy="50" r={r} fill="none" stroke={RISK_COLORS[level]} strokeWidth="12"
            strokeDasharray={`${len} ${c - len}`} strokeDashoffset={-offset} />;
          offset += len;
          return el;
        })}
      </svg>
      <ul className="space-y-2 text-sm">
        {entries.map(([level, v]) => (
          <li key={level} className="flex items-center gap-3">
            <span className="h-2.5 w-2.5 rounded-full" style={{ background: RISK_COLORS[level] }} />
            <span className="w-20 capitalize text-slate-300">{level} risk</span>
            <span className="font-medium">{total ? `${Math.round((v / total) * 100)}%` : "0%"}</span>
            <span className="text-xs text-slate-500">({v})</span>
          </li>
        ))}
        {total === 0 && <li className="text-xs text-slate-500">No assessments yet.</li>}
      </ul>
    </div>
  );
}

const STATUS_TEXT: Record<ReleaseStatus, [string, string]> = {
  blocked: ["⛔", "blocked"], insufficient_evidence: ["❔", "insufficient evidence"],
  ready_with_warnings: ["⚠️", "ready with warnings"], ready: ["✅", "ready"],
};

function ago(iso: string) {
  const mins = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  if (mins < 60) return `${mins}m ago`;
  if (mins < 1440) return `${Math.round(mins / 60)}h ago`;
  return `${Math.round(mins / 1440)}d ago`;
}

export function RecentActivity({ s, onOpen }: { s: Summary | null; onOpen: (id: string) => void }) {
  if (!s || s.recent.length === 0) return <p className="text-sm text-slate-500">No activity yet. Analyze a pull request to start.</p>;
  return (
    <ul className="space-y-3">
      {s.recent.map((r) => (
        <li key={r.id}>
          <button onClick={() => onOpen(r.id)} className="flex w-full items-center gap-3 text-left text-sm hover:text-violet-300">
            <span>{STATUS_TEXT[r.status][0]}</span>
            <span className="flex-1">
              {r.repo_id.replace("__", "/")}{r.pr_number ? ` #${r.pr_number}` : ""}: {STATUS_TEXT[r.status][1]}
              {r.decision && (
                <span className="text-slate-500"> · {r.decision === "approve" ? "approved" : "rejected"} by {r.reviewer}</span>
              )}
            </span>
            <span className="text-xs text-slate-500">{ago(r.created_at)}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}
