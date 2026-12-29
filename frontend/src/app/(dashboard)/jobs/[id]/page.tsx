import Link from "next/link";
import { notFound } from "next/navigation";
import { JobActions } from "@/features/jobs/components/job-actions";
import { JobHeader } from "@/features/jobs/components/job-header";
import { LetterForm } from "@/features/jobs/components/letter-form";
import { RequirementsCard } from "@/features/jobs/components/requirements-card";
import { TailoredResume } from "@/features/jobs/components/tailored-resume";
import { api } from "@/lib/server/api";
import type { Application, Job, Profile } from "@/lib/types";

export default async function JobPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const [r, profile] = await Promise.all([
    api<{ job: Job; application: Application | null }>(`/api/jobs/${encodeURIComponent(id)}`),
    api<Profile>("/api/profile"),
  ]);
  if (!r.ok) {
    if (r.status === 404) notFound();
    return <p className="text-rose-300">{r.message}</p>;
  }
  const { job, application: app } = r.data;

  return (
    <div className="space-y-6">
      <Link href="/" className="text-sm text-slate-400 hover:text-white">← All jobs</Link>
      <JobHeader job={job} app={app} />
      <JobActions job={job} app={app} />
      {app && (
        <div className="grid gap-6 lg:grid-cols-2">
          <section className="glass rounded-2xl p-6">
            <h2 className="mb-3 font-semibold">Cover letter</h2>
            <LetterForm key={app.created_at} jobId={job.id} initial={app.cover_letter} locked={app.status === "applied" || app.status === "sending"} />
          </section>
          <RequirementsCard requirements={app.requirements} />
          <TailoredResume tailored={app.tailored} resume={app.resume ?? (profile.ok ? profile.data.resume : null)} />
        </div>
      )}
      <details className="glass rounded-2xl p-6">
        <summary className="cursor-pointer font-semibold">Job description</summary>
        <div className="mt-4 whitespace-pre-wrap text-sm leading-6 text-slate-300">{job.description}</div>
      </details>
    </div>
  );
}
