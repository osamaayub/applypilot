import Link from "next/link";
import { ActionButton } from "@/components/ui/action-button";
import { CopyButton } from "@/components/ui/copy-button";
import { Pill, ScoreRing } from "@/components/ui/score";
import type { QueueItem } from "@/lib/types";
import { markApplied, skip } from "../actions";

/** Jobs the agent can't send by email: everything is written, you paste and submit (about 30 seconds each). */
export function QueueList({ items }: { items: QueueItem[] }) {
  if (items.length === 0) {
    return <div className="glass rounded-2xl p-10 text-center text-slate-400">Nothing waiting. Jobs that need a website form show up here once they are prepared.</div>;
  }
  return (
    <ol className="space-y-4">
      {items.map(({ job, score, capped, cover_letter }, i) => (
        <li key={job.id} className="glass flex flex-col gap-4 rounded-2xl p-5 md:flex-row md:items-center">
          <div className="flex min-w-0 flex-1 items-center gap-4">
            <span className="text-sm text-slate-500">{i + 1}</span>
            <ScoreRing score={score} size={48} />
            <div className="min-w-0">
              <Link href={`/jobs/${job.id}`} className="block truncate font-medium hover:underline">{job.title}</Link>
              <span className="block truncate text-sm text-slate-400">{job.company} · {job.location || "Remote"} · {job.source}</span>
              {capped && <Pill tone="amber">A must-have skill is missing</Pill>}
            </div>
          </div>
          <div className="flex flex-wrap items-start gap-2">
            <a href={job.apply_url || job.url} target="_blank" rel="noopener noreferrer"
              className="inline-flex h-10 items-center rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 px-4 text-sm font-semibold">1. Open apply page ↗</a>
            <CopyButton text={cover_letter} label="2. Copy cover letter" />
            <a href={`/resume/${job.id}`} target="_blank" className="inline-flex h-10 items-center rounded-xl border border-white/10 bg-white/5 px-4 text-sm font-semibold hover:bg-white/10">3. Resume PDF</a>
            <ActionButton action={markApplied.bind(null, job.id)} label="4. Done, I applied" busy="Saving..." variant="ghost" />
            <ActionButton action={skip.bind(null, job.id)} label="Skip" busy="..." variant="danger" />
          </div>
        </li>
      ))}
    </ol>
  );
}
