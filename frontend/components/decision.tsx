"use client";

import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { Assessment } from "@/lib/types";
import { Card } from "./ui";

export function DecisionPanel({ a, onDecided, locked = false }: { a: Assessment; onDecided: (a: Assessment) => void; locked?: boolean }) {
  const [reviewer, setReviewer] = useState("");
  const [note, setNote] = useState("");
  const [token, setToken] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const d = a.decision;
  const againstAdvice = a.status === "blocked" || a.status === "insufficient_evidence";

  async function submit(decision: "approve" | "reject") {
    setBusy(true);
    setError(null);
    try {
      onDecided(await api.decide(a.id, decision, reviewer, note, token));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="Human decision" subtitle="DevFlow recommends. You decide. Decisions are recorded and cannot be edited."
      right={<a href={api.reportUrl(a.id)} target="_blank" rel="noreferrer"
        className="rounded-md border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:border-violet-400 hover:text-violet-300">
        Open report (.md)</a>}>
      {d.decision ? (
        <div className={`rounded-lg p-4 ${d.decision === "approve" ? "bg-emerald-500/10 text-emerald-200" : "bg-red-500/10 text-red-200"}`}>
          <p className="text-lg font-semibold">{d.decision === "approve" ? "✅ Approved" : "⛔ Rejected"} by {d.reviewer}</p>
          <p className="text-xs opacity-70">{d.decided_at && new Date(d.decided_at).toLocaleString()}</p>
          {d.overrode_recommendation && <p className="mt-2 text-sm">⚠️ This approval overrode DevFlow&apos;s recommendation.</p>}
          {d.note && <p className="mt-2 text-sm italic">&ldquo;{d.note}&rdquo;</p>}
        </div>
      ) : (
        <div className="space-y-3">
          <input value={reviewer} onChange={(e) => setReviewer(e.target.value)} placeholder="Your name"
            className="w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-violet-400" />
          <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={2}
            placeholder={againstAdvice ? "Justification (required to approve against the recommendation)" : "Note (optional)"}
            className="w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-violet-400" />
          {locked && (
            <>
              <input value={token} onChange={(e) => setToken(e.target.value)} type="password" placeholder="Owner decision token"
                className="w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-violet-400" />
              <p className="text-xs text-slate-500">On this public demo only the owner can record decisions. Everything else is open to try.</p>
            </>
          )}
          <div className="flex gap-3">
            <button disabled={busy || !reviewer.trim()} onClick={() => submit("approve")}
              className="rounded-md bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-40">
              Approve release
            </button>
            <button disabled={busy || !reviewer.trim()} onClick={() => submit("reject")}
              className="rounded-md bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-500 disabled:opacity-40">
              Reject
            </button>
          </div>
          {againstAdvice && <p className="text-xs text-amber-300">Approving now would override DevFlow&apos;s recommendation and is flagged in the audit trail.</p>}
          {error && <p className="text-sm text-red-300">{error}</p>}
        </div>
      )}
    </Card>
  );
}
