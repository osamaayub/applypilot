import Link from "next/link";
import { notFound } from "next/navigation";
import { applyByEmail, markApplied, prepare, skip } from "@/app/actions";
import { ActionButton } from "@/components/buttons";
import { Pill, ScoreRing } from "@/components/score";
import { api, type Application, type Job, type Profile } from "@/lib/api";
import { LetterForm } from "./letter";

export default async function JobPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const [r, profile] = await Promise.all([api<{ job: Job; application: Application | null }>(`/api/jobs/${encodeURIComponent(id)}`), api<Profile>("/api/profile")]);
  if (!r.ok) {
    if (r.status === 404) notFound();
    return <p className="text-rose-300">{r.message}</p>;
  }
  const { job, application: app } = r.data;
  const resume = profile.ok ? profile.data.resume : null;
  const bound = (fn: (id: string) => Promise<{ ok?: boolean; message?: string } | undefined>) => fn.bind(null, job.id);

  return (
    <div className="space-y-6">
      <Link href="/" className="text-sm text-slate-400 hover:text-white">← All jobs</Link>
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

      <section className="flex flex-wrap items-start gap-3">
        {!app && <ActionButton action={bound(prepare)} label="Prepare cover letter and resume" busy="AI is writing (about 20 s)..." />}
        {app && app.status !== "applied" && (
          <>
            {job.apply_email ? (
              <ActionButton action={bound(applyByEmail)} label={`Send application to ${job.apply_email}`} busy="Sending..."
                confirm={`Send your cover letter and tailored resume to ${job.apply_email} from your Gmail?`} />
            ) : (
              <a href={job.apply_url || job.url} target="_blank" rel="noopener noreferrer"
                className="inline-flex h-10 items-center rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 px-4 text-sm font-semibold">Open the apply page ↗</a>
            )}
            <a href={`/resume/${job.id}`} target="_blank" className="inline-flex h-10 items-center rounded-xl border border-white/10 bg-white/5 px-4 text-sm font-semibold hover:bg-white/10">Download tailored resume (PDF)</a>
            <ActionButton action={bound(markApplied)} label="I applied myself" busy="Saving..." variant="ghost" />
            <ActionButton action={bound(prepare)} label="Rewrite" busy="Rewriting..." variant="ghost" />
          </>
        )}
        {app?.status === "applied" && <Pill tone="green">Applied {app.channel === "email" ? "by email" : "manually"}{app.applied_at ? ` on ${new Date(app.applied_at).toLocaleDateString("en-GB")}` : ""}</Pill>}
        {app?.error && <span className="text-sm text-rose-300">Last error: {app.error}</span>}
        {job.status !== "applied" && <ActionButton action={bound(skip)} label="Skip this job" busy="..." variant="danger" />}
      </section>

      {app && (
        <div className="grid gap-6 lg:grid-cols-2">
          <section className="glass rounded-2xl p-6">
            <h2 className="mb-3 font-semibold">Cover letter</h2>
            <LetterForm jobId={job.id} initial={app.cover_letter} />
          </section>

          <section className="glass rounded-2xl p-6">
            <h2 className="mb-1 font-semibold">Requirements</h2>
            <p className="mb-3 text-xs text-slate-500">Each tick is backed by a quote that was checked against your resume.</p>
            <ul className="space-y-2.5">
              {app.requirements.map((q, i) => (
                <li key={i} className="flex gap-3 text-sm">
                  <span className={q.verdict === "yes" ? "text-emerald-300" : q.verdict === "partial" ? "text-amber-300" : "text-rose-300"}>{q.verdict === "yes" ? "✓" : q.verdict === "partial" ? "~" : "✗"}</span>
                  <span>
                    <span className="font-medium">{q.skill}</span> <span className="text-xs uppercase text-slate-500">{q.importance}</span>
                    {q.quote && <span className="mt-0.5 block text-slate-400">“{q.quote}”</span>}
                  </span>
                </li>
              ))}
            </ul>
          </section>

          <section className="glass rounded-2xl p-6 lg:col-span-2">
            <h2 className="mb-1 font-semibold">Tailored resume</h2>
            <p className="mb-4 text-xs text-slate-500">Reordered and reworded for this job. Rewrites that added a number or a technology you don&apos;t have were changed back to your original words.</p>
            {app.tailored.notes.length > 0 && (
              <ul className="mb-4 space-y-1 rounded-xl border border-amber-400/20 bg-amber-400/5 p-3 text-sm text-amber-200">
                {app.tailored.notes.map((n, i) => <li key={i}>• {n}</li>)}
              </ul>
            )}
            <p className="font-semibold text-indigo-200">{app.tailored.headline}</p>
            <p className="mt-2 text-sm text-slate-300">{app.tailored.summary}</p>
            {resume && [...resume.experience.map((e, i) => ({ e, p: `e${i}.` })), ...resume.projects.map((e, i) => ({ e, p: `p${i}.` }))].map(({ e, p }) => (
              <div key={p} className="mt-4">
                <p className="text-sm font-semibold">{e.title} <span className="font-normal text-slate-500">· {e.org}</span></p>
                <ul className="mt-1 space-y-1">
                  {app.tailored.bullets.filter((b) => b.id.startsWith(p)).map((b) => (
                    <li key={b.id} className="text-sm text-slate-300">
                      - {b.text} {b.kept_original && <span className="ml-1 rounded bg-white/5 px-1.5 text-[10px] text-slate-500">original</span>}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </section>
        </div>
      )}

      <details className="glass rounded-2xl p-6">
        <summary className="cursor-pointer font-semibold">Job description</summary>
        <div className="mt-4 whitespace-pre-wrap text-sm leading-6 text-slate-300">{job.description}</div>
      </details>
    </div>
  );
}
