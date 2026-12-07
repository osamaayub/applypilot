import { Pill, ScoreRing } from "@/components/ui/score";
import type { Application, Job } from "@/lib/types";

export function JobHeader({ job, app }: { job: Job; app: Application | null }) {
  return (
    <section className="glass flex flex-wrap items-start justify-between gap-6 rounded-2xl p-6">
      <div className="min-w-0">
        <div className="flex flex-wrap gap-2">
          <Pill>{job.source}</Pill>
          <Pill tone={job.status === "applied" ? "green" : job.status === "failed" ? "rose" : "indigo"}>{job.status}</Pill>
          {job.apply_email && <Pill tone="green">Email apply: {job.apply_email}</Pill>}
        </div>
        <h1 className="mt-3 text-2xl font-semibold">{job.title}</h1>
        <p className="text-slate-400">{job.company} · {job.location || (job.remote ? "Remote" : "")}</p>
        <a href={job.url} target="_blank" rel="noopener noreferrer" className="mt-2 inline-block text-sm text-indigo-300 underline">View the posting</a>
      </div>
      {app && (
        <div className="flex items-center gap-3">
          <ScoreRing score={app.score} />
          <div className="text-sm text-slate-400">
            <div>Match score</div>
            {app.capped && <div className="text-amber-300">Capped: a must-have is missing</div>}
          </div>
        </div>
      )}
    </section>
  );
}
