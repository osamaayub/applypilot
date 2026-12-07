import { ActionButton } from "@/components/ui/action-button";
import { Pill } from "@/components/ui/score";
import type { Application, Job } from "@/lib/types";
import { applyByEmail, markApplied, prepare, skip } from "../actions";

/** What you can do next with a job, depending on where it is: new, prepared, applied. */
export function JobActions({ job, app }: { job: Job; app: Application | null }) {
  const forJob = <T,>(fn: (id: string) => Promise<T>) => fn.bind(null, job.id);
  return (
    <section className="flex flex-wrap items-start gap-3">
      {!app && <ActionButton action={forJob(prepare)} label="Prepare cover letter and resume" busy="AI is writing (about 20 s)..." />}
      {app && app.status !== "applied" && (
        <>
          {job.apply_email ? (
            <ActionButton action={forJob(applyByEmail)} label={`Send application to ${job.apply_email}`} busy="Sending..."
              confirm={`Send your cover letter and tailored resume to ${job.apply_email} from your Gmail?`} />
          ) : (
            <a href={job.apply_url || job.url} target="_blank" rel="noopener noreferrer"
              className="inline-flex h-10 items-center rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 px-4 text-sm font-semibold">Open the apply page ↗</a>
          )}
          <a href={`/resume/${job.id}`} target="_blank" className="inline-flex h-10 items-center rounded-xl border border-white/10 bg-white/5 px-4 text-sm font-semibold hover:bg-white/10">Download tailored resume (PDF)</a>
          <ActionButton action={forJob(markApplied)} label="I applied myself" busy="Saving..." variant="ghost" />
          <ActionButton action={forJob(prepare)} label="Rewrite" busy="Rewriting..." variant="ghost" />
        </>
      )}
      {app?.status === "applied" && (
        <Pill tone="green">Applied {app.channel === "email" ? "by email" : "manually"}{app.applied_at ? ` on ${new Date(app.applied_at).toLocaleDateString("en-GB")}` : ""}</Pill>
      )}
      {app?.error && <span className="text-sm text-rose-300">Last error: {app.error}</span>}
      {job.status !== "applied" && <ActionButton action={forJob(skip)} label="Skip this job" busy="..." variant="danger" />}
    </section>
  );
}
