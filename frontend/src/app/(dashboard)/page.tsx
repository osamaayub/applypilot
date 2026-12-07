import { ActivityLog } from "@/features/jobs/components/activity-log";
import { AgentSummary } from "@/features/jobs/components/agent-summary";
import { JobList } from "@/features/jobs/components/job-list";
import { StatusTabs, TABS } from "@/features/jobs/components/status-tabs";
import { api } from "@/lib/server/api";
import type { AgentStatus, Job, Status } from "@/lib/types";

export default async function Dashboard({ searchParams }: { searchParams: Promise<{ tab?: string }> }) {
  const requested = (await searchParams).tab;
  const tab: Status = TABS.some((t) => t.id === requested) ? (requested as Status) : "new";
  const [status, jobs] = await Promise.all([api<AgentStatus>("/api/status"), api<Job[]>(`/api/jobs?status=${tab}`)]);
  if (!status.ok) return <p className="text-rose-300">{status.message}</p>;

  return (
    <div className="space-y-8">
      <AgentSummary status={status.data} />
      <StatusTabs active={tab} counts={status.data.counts} />
      {jobs.ok ? <JobList jobs={jobs.data} tab={tab} /> : <p className="text-rose-300">{jobs.message}</p>}
      <ActivityLog events={status.data.events} />
    </div>
  );
}
