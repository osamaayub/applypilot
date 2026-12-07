import { pkTime } from "@/lib/format";
import type { AgentStatus } from "@/lib/types";

export function ActivityLog({ events }: { events: AgentStatus["events"] }) {
  return (
    <section>
      <h2 className="mb-3 text-sm font-semibold uppercase tracking-wider text-slate-400">Activity</h2>
      <ul className="glass divide-y divide-white/5 rounded-2xl text-sm">
        {events.length === 0 && <li className="p-4 text-slate-500">The agent hasn&apos;t run yet. It runs every day at 7 am Pakistan time.</li>}
        {events.map((e, i) => (
          <li key={i} className="flex gap-3 px-4 py-2.5">
            <span className="w-28 shrink-0 text-slate-500">{pkTime(e.at)}</span>
            <span className={e.kind === "error" ? "text-rose-300" : e.kind === "apply" ? "text-emerald-300" : "text-slate-300"}>{e.message}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
