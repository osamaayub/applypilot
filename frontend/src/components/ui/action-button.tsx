"use client";

import { useActionState } from "react";
import type { ActionState } from "@/lib/server/action";

const styles = {
  primary: "bg-gradient-to-r from-indigo-600 to-violet-600 text-white shadow-lg shadow-indigo-900/40 hover:brightness-110",
  ghost: "border border-white/10 bg-white/5 text-slate-200 hover:border-indigo-400/50 hover:bg-white/10",
  danger: "border border-rose-500/30 bg-rose-500/10 text-rose-200 hover:bg-rose-500/20",
};

/** A button that runs a server action, shows a spinner while it works, then the result message. */
export function ActionButton({ action, label, busy, variant = "primary", confirm }: {
  action: () => Promise<ActionState>; label: string; busy: string; variant?: keyof typeof styles; confirm?: string;
}) {
  const [state, run, pending] = useActionState<ActionState>(async () => action(), undefined);
  return (
    <form action={run} onSubmit={(e) => { if (confirm && !window.confirm(confirm)) e.preventDefault(); }} className="inline-flex flex-col gap-1">
      <button disabled={pending} className={`inline-flex h-10 items-center justify-center gap-2 rounded-xl px-4 text-sm font-semibold transition disabled:opacity-60 ${styles[variant]}`}>
        {pending && <span className="size-3.5 animate-spin rounded-full border-2 border-white/30 border-t-white" />}
        {pending ? busy : label}
      </button>
      {state?.message && <span className={`max-w-xs text-xs ${state.ok ? "text-emerald-300" : "text-rose-300"}`}>{state.message}</span>}
    </form>
  );
}
