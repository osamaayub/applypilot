import type { Requirement } from "@/lib/types";

const MARK = { yes: ["✓", "text-emerald-300"], partial: ["~", "text-amber-300"], no: ["✗", "text-rose-300"] } as const;

export function RequirementsCard({ requirements }: { requirements: Requirement[] }) {
  return (
    <section className="glass rounded-2xl p-6">
      <h2 className="mb-1 font-semibold">Requirements</h2>
      <p className="mb-3 text-xs text-slate-500">Each tick is backed by a quote that was checked against your resume.</p>
      <ul className="space-y-2.5">
        {requirements.map((q, i) => (
          <li key={i} className="flex gap-3 text-sm">
            <span className={MARK[q.verdict][1]}>{MARK[q.verdict][0]}</span>
            <span>
              <span className="font-medium">{q.skill}</span> <span className="text-xs uppercase text-slate-500">{q.importance}</span>
              {q.quote && <span className="mt-0.5 block text-slate-400">“{q.quote}”</span>}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
