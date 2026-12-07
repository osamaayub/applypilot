import Link from "next/link";
import { findJobs, prepareTop } from "@/app/actions";
import { ActionButton } from "@/components/buttons";
import { Pill } from "@/components/score";
import { api, type AgentStatus, type Job, type Status } from "@/lib/api";

const TABS: { id: Status; label: string }[] = [
  { id: "new", label: "New" },
  { id: "prepared", label: "Ready to apply" },
  { id: "applied", label: "Applied" },
  { id: "failed", label: "Failed" },
  { id: "skipped", label: "Skipped" },
];

function ago(iso: string | null) {
  if (!iso) return "";
  const d = Math.round((Date.now() - new Date(iso).getTime()) / 864e5);
  return d <= 0 ? "today" : d === 1 ? "1 day ago" : `${d} days ago`;
}

export default async function Dashboard({ searchParams }: { searchParams: Promise<{ tab?: string }> }) {
  const tab = ((await searchParams).tab as Status) || "new";
  const [status, jobs] = await Promise.all([api<AgentStatus>("/api/status"), api<Job[]>(`/api/jobs?status=${tab}`)]);
  if (!status.ok) return <p className="text-rose-300">{status.message}</p>;
  const s = status.data;

  return (
    <div className="space-y-8">
      <section className="flex flex-wrap items-end justify-between gap-6">
        <div>
          <h1 className="text-3xl font-semibold tracking-tight">Your job agent</h1>
          <p className="mt-1 text-slate-400">Islamabad and remote roles that fit your resume. Every document is checked against your real experience.</p>
          <div className="mt-3 flex flex-wrap gap-2">
            <Pill tone={s.autopilot ? "green" : "slate"}>Autopilot {s.autopilot ? "on" : "off"}</Pill>
            <Pill tone={s.email_ready ? "green" : "amber"}>{s.email_ready ? "Email sending ready" : "Email sending not set up"}</Pill>
            <Pill tone="indigo">Applied today: {s.applied_today}</Pill>
          </div>
        </div>
        <div className="flex flex-wrap items-start gap-3">
          <ActionButton action={findJobs} label="Find jobs now" busy="Reading job boards..." />
          <ActionButton action={prepareTop} label="Prepare top matches" busy="Writing documents..." variant="ghost" />
        </div>
      </section>

      <nav className="flex flex-wrap gap-2">
        {TABS.map((t) => (
          <Link key={t.id} href={`/?tab=${t.id}`}
            className={`rounded-full border px-4 py-1.5 text-sm ${tab === t.id ? "border-transparent bg-gradient-to-r from-indigo-600 to-violet-600 text-white" : "border-white/10 bg-white/5 text-slate-300 hover:text-white"}`}>
            {t.label} <span className="ml-1 opacity-70">{s.counts[t.id] ?? 0}</span>
          </Link>
        ))}
      </nav>

      <section className="glass overflow-hidden rounded-2xl">
        {!jobs.ok ? <p className="p-6 text-rose-300">{jobs.message}</p> : jobs.data.length === 0 ? (
          <div className="p-10 text-center text-slate-400">
            {tab === "new" ? <>No new jobs yet. Click <b className="text-slate-200">Find jobs now</b>, or <Link href="/import" className="text-indigo-300 underline">add one from LinkedIn, Indeed or Upwork</Link>.</> : "Nothing here yet."}
          </div>
        ) : (
          <ul className="divide-y divide-white/5">
            {jobs.data.map((j) => (
              <li key={j.id}>
                <Link href={`/jobs/${j.id}`} className="flex items-center gap-4 px-5 py-4 transition hover:bg-white/[0.03]">
                  <span className={`grid size-11 shrink-0 place-items-center rounded-xl text-sm font-bold ${j.quick_score >= 70 ? "bg-emerald-400/15 text-emerald-300" : j.quick_score >= 45 ? "bg-amber-400/15 text-amber-300" : "bg-white/5 text-slate-400"}`}
                    title="Quick stack match (before AI)">{j.quick_score}</span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-medium">{j.title}</span>
                    <span className="block truncate text-sm text-slate-400">{j.company} · {j.location || (j.remote ? "Remote" : "")} · {j.source}</span>
                  </span>
                  <span className="hidden shrink-0 flex-col items-end gap-1 sm:flex">
                    {j.has_email && <Pill tone="green">Email apply</Pill>}
                    <span className="text-xs text-slate-500">{ago(j.posted_at ?? j.created_at)}</span>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section>
        <h2 className="mb-3 text-sm font-semibold uppercase tracking-wider text-slate-400">Activity</h2>
        <ul className="glass divide-y divide-white/5 rounded-2xl text-sm">
          {s.events.length === 0 && <li className="p-4 text-slate-500">The agent hasn&apos;t run yet. It runs every day at 7 am Pakistan time.</li>}
          {s.events.map((e, i) => (
            <li key={i} className="flex gap-3 px-4 py-2.5">
              <span className="w-28 shrink-0 text-slate-500">{new Date(e.at).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Karachi" })}</span>
              <span className={e.kind === "error" ? "text-rose-300" : e.kind === "apply" ? "text-emerald-300" : "text-slate-300"}>{e.message}</span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
