import Link from "next/link";
import { Pill } from "@/components/ui/score";
import { ago } from "@/lib/format";
import type { Job, Status } from "@/lib/types";

export function JobList({ jobs, tab }: { jobs: Job[]; tab: Status }) {
  if (jobs.length === 0) {
    return (
      <div className="glass rounded-2xl p-10 text-center text-slate-400">
        {tab === "new" ? (
          <>No new jobs yet. Click <b className="text-slate-200">Find jobs now</b>, or <Link href="/import" className="text-indigo-300 underline">add one from LinkedIn, Indeed or Upwork</Link>.</>
        ) : "Nothing here yet."}
      </div>
    );
  }
  return (
    <ul className="glass divide-y divide-white/5 overflow-hidden rounded-2xl">
      {jobs.map((j) => (
        <li key={j.id}>
          <Link href={`/jobs/${j.id}`} className="flex items-center gap-4 px-5 py-4 transition hover:bg-white/[0.03]">
            <span title="Quick stack match (before AI)"
              className={`grid size-11 shrink-0 place-items-center rounded-xl text-sm font-bold ${j.quick_score >= 70 ? "bg-emerald-400/15 text-emerald-300" : j.quick_score >= 45 ? "bg-amber-400/15 text-amber-300" : "bg-white/5 text-slate-400"}`}>
              {j.quick_score}
            </span>
            <span className="min-w-0 flex-1">
              <span className="block truncate font-medium">{j.title}</span>
              <span className="block truncate text-sm text-slate-400">{j.company} · {j.location || (j.remote ? "Remote" : "")} · {j.source}</span>
            </span>
            <span className="hidden shrink-0 flex-col items-end gap-1 sm:flex">
              {j.has_email && <Pill tone="green">{j.email_source === "careers page" ? "Email (from their site)" : "Email apply"}</Pill>}
              <span className="text-xs text-slate-500">{ago(j.posted_at ?? j.created_at)}</span>
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
