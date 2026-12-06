"use client";

import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { Assessment, AssistantSeed, Health, PullImport, ReviewJob, Summary } from "@/lib/types";
import { CiPanel, ChecksPanel, FindingsPanel, RiskPanel, StatusBanner } from "@/components/panels";
import { DecisionPanel } from "@/components/decision";
import { AssistantPanel } from "@/components/assistant";
import { Hero, MobileBar, RecentActivity, RiskDonut, Sidebar, StagePipeline, StatCards } from "@/components/overview";
import { Icon } from "@/components/icons";
import { Card, Pill, Spinner } from "@/components/ui";

const EXAMPLE = "https://github.com/android/nowinandroid/pull/2142";
const PHASES = ["Import pull request and its commits", "Mobile rules, risk and user impact", "GitHub Actions CI evidence", "Recommendation ready"];

type Target = { repoId: string; pr: number | null; pull: PullImport | null };

export default function Dashboard() {
  const [health, setHealth] = useState<Health | null>(null);
  const [offline, setOffline] = useState(false);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [url, setUrl] = useState(EXAMPLE);
  const [phase, setPhase] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [target, setTarget] = useState<Target | null>(null);
  const [assessment, setAssessment] = useState<Assessment | null>(null);
  const [review, setReview] = useState<ReviewJob | null>(null);
  const polling = useRef<ReturnType<typeof setInterval> | null>(null);
  const [seed, setSeed] = useState<AssistantSeed | null>(null);
  const explainText = (error_text: string, question: string) => setSeed({ key: Date.now(), error_text, question });

  const refreshSummary = () => api.summary().then(setSummary).catch(() => undefined);

  useEffect(() => {
    const load = () => {
      api.health().then((h) => { setHealth(h); setOffline(false); }).catch(() => setOffline(true));
      api.summary().then(setSummary).catch(() => undefined);
    };
    load();
    const timer = setInterval(load, 30000);
    return () => {
      clearInterval(timer);
      if (polling.current) clearInterval(polling.current);
    };
  }, []);

  async function analyze() {
    setError(null);
    setAssessment(null);
    setReview(null);
    try {
      setPhase(0);
      let t: Target;
      if (/\/pull\/\d+/.test(url)) {
        const pull = await api.importPull(url.trim());
        t = { repoId: pull.pull.repo_id, pr: pull.pull.number, pull };
      } else {
        const repo = await api.importRepo(url.trim());
        t = { repoId: repo.id, pr: null, pull: null };
      }
      setTarget(t);
      setPhase(1);
      const slow = setTimeout(() => setPhase(2), 4000);   // CI evidence is the slow part
      const a = await api.assess(t.repoId, t.pr ? { pr_number: t.pr } : {});
      clearTimeout(slow);
      setPhase(3);
      setAssessment(a);
      refreshSummary();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong.");
      setPhase(null);
    }
  }

  async function openAssessment(id: string) {
    try {
      const a = await api.getAssessment(id);
      setAssessment(a);
      setTarget({ repoId: a.repo_id, pr: a.pr_number, pull: null });
      setReview(null);
      setPhase(3);
      document.getElementById("release")?.scrollIntoView({ behavior: "smooth" });
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not open that assessment.");
    }
  }

  async function runAiReview() {
    if (!target) return;
    setError(null);
    try {
      const job = target.pr ? await api.startPullReview(target.repoId, target.pr) : await api.startReview(target.repoId);
      setReview(job);
      polling.current = setInterval(async () => {
        try {
          const latest = await api.getReview(job.id);
          setReview(latest);
          if (latest.status !== "queued" && latest.status !== "running") {
            if (polling.current) clearInterval(polling.current);
            if (latest.status === "completed") {
              const a = await api.assess(target.repoId, { ...(target.pr ? { pr_number: target.pr } : {}), review_id: latest.id });
              setAssessment(a);
              refreshSummary();
            }
          }
        } catch (e) {
          if (polling.current) clearInterval(polling.current);
          setError(e instanceof ApiError ? e.message : "Lost track of the AI review.");
        }
      }, 5000);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not start the AI review.");
    }
  }

  const busy = phase !== null && phase < 3;
  const reviewRunning = review && (review.status === "queued" || review.status === "running");
  const pull = target?.pull?.pull;

  return (
    <div id="top" className="flex min-h-screen bg-[#0a0a1a] text-slate-100">
      <Sidebar health={health} offline={offline} />

      <main className="min-w-0 flex-1 space-y-6 p-6 lg:p-8">
        <MobileBar health={health} offline={offline} />
        <Hero>
          <div className="flex flex-col gap-3 sm:flex-row">
            <input value={url} onChange={(e) => setUrl(e.target.value)} placeholder={EXAMPLE}
              className="flex-1 rounded-xl border border-white/10 bg-black/30 px-4 py-3 font-mono text-sm outline-none focus:border-violet-400" />
            <button onClick={analyze} disabled={busy || !url.trim()}
              className="flex items-center justify-center gap-2 rounded-xl bg-violet-600 px-6 py-3 font-semibold shadow-lg shadow-violet-900/50 hover:bg-violet-500 disabled:opacity-40">
              <Icon name="play" className="h-4 w-4" /> Start analysis
            </button>
          </div>
          <p className="mt-2 text-xs text-slate-400">GitHub pull request link (recommended) or repository link. Repository code is never executed.</p>
          {error && <p className="mt-3 rounded-lg bg-red-500/15 px-3 py-2 text-sm text-red-200">{error}</p>}
        </Hero>

        <StatCards s={summary} />

        <div className="grid gap-6 xl:grid-cols-2">
          <Card title="Repository analysis" subtitle={pull ? `#${pull.number} ${pull.title}` : "Progress of the current analysis"}>
            {phase === null ? (
              <p className="text-sm text-slate-500">Paste a pull request link above and press Start analysis.</p>
            ) : (
              <>
                <ul className="space-y-2.5">
                  {PHASES.map((p, i) => (
                    <li key={p} className="flex items-center gap-3 text-sm">
                      {i < phase || phase === 3 ? <span className="text-emerald-400"><Icon name="check" /></span>
                        : i === phase ? <Spinner /> : <span className="h-4 w-4 rounded-full border border-white/20" />}
                      <span className={i <= phase ? "text-slate-200" : "text-slate-500"}>{p}</span>
                    </li>
                  ))}
                </ul>
                <div className="mt-4 h-2 overflow-hidden rounded-full bg-white/10">
                  <div className="h-full rounded-full bg-gradient-to-r from-violet-500 to-indigo-400 transition-all duration-700"
                    style={{ width: `${phase === 3 ? 100 : ((phase + 0.5) / PHASES.length) * 100}%` }} />
                </div>
                {pull && (
                  <p className="mt-4 text-xs text-slate-400">
                    by {pull.author} · {pull.head_ref} → {pull.base_ref} · {target?.pull?.changes.files_changed} files ·{" "}
                    <span className="text-emerald-400">+{target?.pull?.changes.lines_added}</span>{" "}
                    <span className="text-red-400">−{target?.pull?.changes.lines_deleted}</span>
                  </p>
                )}
              </>
            )}
          </Card>

          <Card id="pipeline" title="Release pipeline" subtitle="DevFlow's checks for this change"
            right={assessment ? <Pill tone={assessment.ci_status === "passed" ? "none" : assessment.ci_status === "failed" ? "critical" : "info"}>CI {assessment.ci_status}</Pill> : undefined}>
            {assessment ? <StagePipeline a={assessment} /> : <p className="text-sm text-slate-500">Stages appear after an analysis.</p>}
          </Card>
        </div>

        <div className="grid gap-6 xl:grid-cols-3">
          <Card title="Risk overview" subtitle="Risk levels across all assessments"><RiskDonut s={summary} /></Card>
          <Card title="Recent activity" subtitle="Click to open an assessment"><RecentActivity s={summary} onOpen={openAssessment} /></Card>
          <Card title="Release recommendation" subtitle="Current analysis">
            {assessment ? (
              <a href="#release" className="block rounded-xl border border-violet-500/30 bg-violet-500/10 p-4 hover:border-violet-400">
                <p className="text-lg font-semibold">
                  {{ blocked: "⛔ Blocked", insufficient_evidence: "❔ Insufficient evidence", ready_with_warnings: "⚠️ Ready with warnings", ready: "✅ Ready" }[assessment.status]}
                </p>
                <p className="mt-1 text-sm text-slate-300">{assessment.recommendation}</p>
                <p className="mt-3 text-xs text-violet-300">View details →</p>
              </a>
            ) : <p className="text-sm text-slate-500">No analysis yet.</p>}
          </Card>
        </div>

        {assessment && (
          <>
            <StatusBanner a={assessment} />
            <div className="grid gap-6 xl:grid-cols-3">
              <div className="space-y-6 xl:col-span-2">
                <RiskPanel risk={assessment.risk} />
                <CiPanel ci={assessment.ci} status={assessment.ci_status} onExplain={explainText} />
                <FindingsPanel findings={assessment.findings}
                  onExplain={(f) => setSeed({ key: Date.now(), finding: f, question: `Explain "${f.title}" and how to fix it.` })} />
              </div>
              <div className="space-y-6">
                <ChecksPanel checks={assessment.checks} />
                <Card title="AI code review" subtitle="Local model via Ollama. Slow on CPU-only machines; reviews the most important changed file.">
                  {health?.ai_enabled === false ? (
                    <p className="text-sm text-slate-400">
                      Not available on this hosted demo (no AI model on free hosting). Run it locally with Ollama:{" "}
                      <code className="text-violet-300">devflow check --ai</code>
                    </p>
                  ) : assessment.review_id ? (
                    <p className="text-sm text-emerald-300">✅ Included in this assessment.</p>
                  ) : reviewRunning ? (
                    <p className="flex items-center gap-2 text-sm text-slate-300">
                      <Spinner /> {review?.status}… {review?.progress.current_file ? `reviewing ${review.progress.current_file.split("/").pop()}` : ""}
                    </p>
                  ) : (
                    <>
                      <button onClick={runAiReview} disabled={busy}
                        className="rounded-lg border border-violet-500 px-4 py-2 text-sm text-violet-200 hover:bg-violet-500/10 disabled:opacity-40">
                        Run AI review
                      </button>
                      {review?.status === "failed" && <p className="mt-2 text-sm text-red-300">Review failed: {review.error}</p>}
                    </>
                  )}
                </Card>
                <DecisionPanel key={assessment.id} a={assessment} locked={!!health?.decisions_locked} onDecided={(a) => { setAssessment(a); refreshSummary(); }} />
              </div>
            </div>
          </>
        )}

        <AssistantPanel repoId={target?.repoId ?? null} seed={seed} />

        <footer className="pt-4 text-center text-xs text-slate-600">
          DevFlow AI recommends; developers decide. Risk is a rule-based indicator, not a validated prediction.
        </footer>
      </main>
    </div>
  );
}
