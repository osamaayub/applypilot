import { QueueList } from "@/features/jobs/components/queue-list";
import { api } from "@/lib/server/api";
import type { QueueItem } from "@/lib/types";

export default async function Queue() {
  const r = await api<QueueItem[]>("/api/queue");
  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-semibold">Your queue</h1>
        <p className="mt-1 max-w-2xl text-sm text-slate-400">
          These jobs want an application through their website (LinkedIn, company forms), so the agent can&apos;t send them by itself.
          The cover letter and tailored resume are ready: open the page, paste, attach, submit, then mark it done.
          If email is set up, you also get this list by email every morning.
        </p>
      </header>
      {r.ok ? <QueueList items={r.data} /> : <p className="text-rose-300">{r.message}</p>}
    </div>
  );
}
