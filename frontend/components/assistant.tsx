"use client";

import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { AssistantSeed, ExplainStart, Explanation } from "@/lib/types";
import { Icon } from "./icons";
import { Card, Pill, Spinner } from "./ui";

function ExplanationView({ e }: { e: Explanation }) {
  return (
    <div className="space-y-4 text-sm">
      <div>
        <p className="text-base font-semibold text-slate-100">{e.summary}</p>
        <p className="mt-1 text-slate-300">{e.what_happened}</p>
      </div>
      {e.root_causes.length > 0 && (
        <div>
          <h4 className="mb-2 text-xs font-semibold uppercase text-slate-400">Likely causes</h4>
          <ul className="space-y-2">
            {e.root_causes.map((c) => (
              <li key={c.cause} className="rounded-lg border border-white/5 bg-black/20 p-3">
                <div className="flex flex-wrap items-center gap-2">
                  <Pill tone={c.confidence === "high" ? "none" : c.confidence === "medium" ? "medium" : "info"}>{c.confidence}</Pill>
                  {!c.grounded && <Pill tone="high">not backed by a fact</Pill>}
                  <span className="text-slate-200">{c.cause}</span>
                </div>
                {c.based_on && <p className="mt-1 text-xs text-slate-500">Based on: {c.based_on}</p>}
              </li>
            ))}
          </ul>
        </div>
      )}
      {e.fix_steps.length > 0 && (
        <div>
          <h4 className="mb-2 text-xs font-semibold uppercase text-slate-400">How to fix it</h4>
          <ol className="space-y-2">
            {e.fix_steps.map((s, i) => (
              <li key={s.step + i} className="flex gap-3">
                <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-violet-600 text-xs font-bold">{i + 1}</span>
                <div className="min-w-0 flex-1">
                  <p className="font-medium text-slate-200">{s.step}</p>
                  {s.detail && <p className="text-slate-400">{s.detail}</p>}
                  {s.code && <pre className="mt-1 overflow-x-auto rounded bg-slate-950 p-2 font-mono text-xs text-emerald-200">{s.code}</pre>}
                </div>
              </li>
            ))}
          </ol>
        </div>
      )}
      {e.verify && <p><b className="text-slate-200">Verify:</b> <span className="text-slate-300">{e.verify}</span></p>}
      {e.prevent && <p><b className="text-slate-200">Prevent next time:</b> <span className="text-slate-300">{e.prevent}</span></p>}
      {e.missing_information && <p className="text-xs text-slate-500">Missing information: {e.missing_information}</p>}
    </div>
  );
}

export function AssistantPanel({ repoId, seed }: { repoId: string | null; seed: AssistantSeed | null }) {
  const [errorText, setErrorText] = useState("");
  const [question, setQuestion] = useState("");
  const [useRepo, setUseRepo] = useState(true);
  const [start, setStart] = useState<ExplainStart | null>(null);
  const [ai, setAi] = useState<Explanation | null>(null);
  const [aiState, setAiState] = useState<"idle" | "running" | "done" | "failed">("idle");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);
  const sectionRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => () => { if (timer.current) clearInterval(timer.current); }, []);

  async function run(body: { error_text?: string; question?: string; finding?: AssistantSeed["finding"] }) {
    if (timer.current) clearInterval(timer.current);
    setBusy(true);
    setError(null);
    setStart(null);
    setAi(null);
    setAiState("idle");
    try {
      const s = await api.explain({ ...body, repo_id: useRepo ? repoId : null, finding: body.finding ?? null });
      setStart(s);
      if (s.job_id) {
        setAiState("running");
        const id = s.job_id;
        timer.current = setInterval(async () => {
          try {
            const job = await api.getExplanation(id);
            if (job.status === "completed" && job.result) {
              setAi(job.result);
              setAiState("done");
              if (timer.current) clearInterval(timer.current);
            } else if (job.status === "failed" || job.status === "interrupted") {
              setAiState("failed");
              if (timer.current) clearInterval(timer.current);
            }
          } catch {
            setAiState("failed");
            if (timer.current) clearInterval(timer.current);
          }
        }, 4000);
      }
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  // "Explain" buttons elsewhere on the page send a seed here.
  const lastSeed = useRef<number | null>(null);
  useEffect(() => {
    if (!seed || seed.key === lastSeed.current) return;
    lastSeed.current = seed.key;
    sectionRef.current?.scrollIntoView({ behavior: "smooth" });
    const timeout = setTimeout(() => {
      setErrorText(seed.error_text ?? "");
      setQuestion(seed.question ?? "");
      run({ error_text: seed.error_text, question: seed.question, finding: seed.finding });
    }, 0);
    return () => clearTimeout(timeout);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [seed]);

  const finalExplanation = ai && !ai.ai_error ? ai : null;

  return (
    <div ref={sectionRef} id="assistant" className="scroll-mt-6">
      <Card title="AI assistant: explain an error" subtitle="Paste an error, stack trace or CI log, or ask a question. DevFlow shows verified facts first, then explains how to fix it.">
        <div className="space-y-3">
          <textarea value={errorText} onChange={(e) => setErrorText(e.target.value)} rows={5}
            placeholder={"e.g.\n> Task :app:compileDebugKotlin FAILED\ne: file:///…/Login.kt:12:5 Unresolved reference: validateEmail"}
            className="w-full rounded-xl border border-white/10 bg-black/30 px-4 py-3 font-mono text-xs outline-none focus:border-violet-400" />
          <div className="flex flex-col gap-3 sm:flex-row">
            <input value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="Your question (optional), e.g. why does this only fail in CI?"
              className="flex-1 rounded-xl border border-white/10 bg-black/30 px-4 py-2.5 text-sm outline-none focus:border-violet-400" />
            <button onClick={() => run({ error_text: errorText, question })} disabled={busy || (!errorText.trim() && !question.trim())}
              className="flex items-center justify-center gap-2 rounded-xl bg-violet-600 px-5 py-2.5 text-sm font-semibold hover:bg-violet-500 disabled:opacity-40">
              <Icon name="search" className="h-4 w-4" /> Explain
            </button>
          </div>
          <label className="flex items-center gap-2 text-xs text-slate-400">
            <input type="checkbox" checked={useRepo} onChange={(e) => setUseRepo(e.target.checked)} disabled={!repoId} />
            {repoId ? `Look up the failing code in ${repoId.replace("__", "/")}` : "Analyze a repository first to let DevFlow show the failing code"}
          </label>
          {error && <p className="rounded-lg bg-red-500/15 px-3 py-2 text-sm text-red-200">{error}</p>}
          {busy && <p className="flex items-center gap-2 text-sm text-slate-400"><Spinner /> Collecting facts…</p>}
        </div>

        {start && (
          <div className="mt-6 grid gap-6 xl:grid-cols-2">
            <div className="space-y-3">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-emerald-300">Facts (verified by DevFlow)</h3>
              {start.facts.log && start.facts.log.errors.length > 0 && start.facts.log.errors.slice(0, 4).map((e) => (
                <pre key={e.line_number} className="overflow-x-auto whitespace-pre-wrap rounded bg-slate-950 p-2 font-mono text-xs text-red-300">
                  <span className="text-slate-500">log line {e.line_number}</span>{"\n"}{e.line}
                </pre>
              ))}
              {start.facts.code.map((c) => (
                <div key={c.path + c.line}>
                  <p className="text-xs text-slate-400"><code>{c.path}:{c.line}</code> (real code from the repository)</p>
                  <pre className="mt-1 overflow-x-auto rounded bg-slate-950 p-2 font-mono text-xs text-slate-300">{c.code}</pre>
                </div>
              ))}
              {start.facts.finding && <p className="text-sm text-slate-300">Finding: <b>{start.facts.finding.title}</b> at <code>{start.facts.finding.file_path}:{start.facts.finding.line_start}</code></p>}
              {!start.facts.has_facts && <p className="text-sm text-slate-500">No error lines or code locations found. The explanation will be general advice.</p>}
            </div>
            <div>
              <h3 className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-violet-300">
                {finalExplanation ? <>AI explanation · {finalExplanation.model} · hypotheses to verify</> : "Instant explanation"}
                {aiState === "running" && <span className="flex items-center gap-2 normal-case text-slate-400"><Spinner /> AI is thinking (can take minutes on a CPU)…</span>}
              </h3>
              <ExplanationView e={finalExplanation ?? start.quick} />
              {!start.job_id && (
                <p className="mt-3 text-xs text-slate-500">AI explanation not available on this server; this is DevFlow&apos;s instant explanation. Run <code>devflow explain</code> locally for the AI version.</p>
              )}
              {(aiState === "failed" || ai?.ai_error) && (
                <p className="mt-3 text-xs text-amber-300">AI explanation unavailable{ai?.ai_error ? `: ${ai.ai_error}` : ""}. Showing DevFlow&apos;s instant explanation.</p>
              )}
            </div>
          </div>
        )}
      </Card>
    </div>
  );
}
