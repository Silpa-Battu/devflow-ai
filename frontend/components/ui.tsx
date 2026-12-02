import type { ReactNode } from "react";

export function Card({ title, subtitle, children, right, id }: {
  title: string; subtitle?: string; children: ReactNode; right?: ReactNode; id?: string;
}) {
  return (
    <section id={id} className="scroll-mt-6 rounded-2xl border border-white/5 bg-[#12122b] p-5">
      <div className="mb-4 flex items-start justify-between gap-4">
        <div>
          <h2 className="text-base font-semibold text-slate-100">{title}</h2>
          {subtitle && <p className="mt-1 text-xs text-slate-500">{subtitle}</p>}
        </div>
        {right}
      </div>
      {children}
    </section>
  );
}

const SEVERITY: Record<string, string> = {
  critical: "bg-red-500/15 text-red-300 ring-red-500/40",
  high: "bg-orange-500/15 text-orange-300 ring-orange-500/40",
  medium: "bg-amber-500/15 text-amber-300 ring-amber-500/40",
  low: "bg-sky-500/15 text-sky-300 ring-sky-500/40",
  info: "bg-slate-500/15 text-slate-300 ring-slate-500/40",
  none: "bg-emerald-500/15 text-emerald-300 ring-emerald-500/40",
};

export function Pill({ tone, children }: { tone: string; children: ReactNode }) {
  return (
    <span className={`inline-flex items-center rounded-md px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${SEVERITY[tone] ?? SEVERITY.info}`}>
      {children}
    </span>
  );
}

export function Spinner() {
  return <span className="inline-block h-4 w-4 animate-spin rounded-full border-2 border-slate-600 border-t-violet-400" />;
}
