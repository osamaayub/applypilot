import { ImportForm } from "@/features/jobs/components/import-form";

export default function ImportPage() {
  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <h1 className="text-2xl font-semibold">Add a job</h1>
      <p className="text-slate-400">
        For LinkedIn, Indeed, Upwork or any site the agent can&apos;t read on its own: paste the link and the job text. The agent
        then scores it and writes the cover letter and tailored resume like any other job.
      </p>
      <ImportForm />
    </div>
  );
}
