import Link from "next/link";
import type { Status } from "@/lib/types";

export const TABS: { id: Status; label: string }[] = [
  { id: "new", label: "New" },
  { id: "prepared", label: "Ready to apply" },
  { id: "sending", label: "Check if sent" },
  { id: "applied", label: "Applied" },
  { id: "failed", label: "Failed" },
  { id: "skipped", label: "Skipped" },
  { id: "filtered", label: "Filtered out" },
];

export function StatusTabs({ active, counts }: { active: Status; counts: Partial<Record<Status, number>> }) {
  return (
    <nav className="flex flex-wrap gap-2">
      {TABS.map((t) => (
        <Link key={t.id} href={`/?tab=${t.id}`}
          className={`rounded-full border px-4 py-1.5 text-sm ${active === t.id ? "border-transparent bg-gradient-to-r from-indigo-600 to-violet-600 text-white" : "border-white/10 bg-white/5 text-slate-300 hover:text-white"}`}>
          {t.label} <span className="ml-1 opacity-70">{counts[t.id] ?? 0}</span>
        </Link>
      ))}
    </nav>
  );
}
