"use client";

import { useActionState } from "react";
import { saveLetter } from "../actions";

export function LetterForm({ jobId, initial, locked }: { jobId: string; initial: string; locked: boolean }) {
  const [state, action, pending] = useActionState(saveLetter.bind(null, jobId), undefined);
  return (
    <form action={action} className="space-y-3">
      <textarea name="cover_letter" defaultValue={initial} readOnly={locked} rows={18} className="field font-[inherit] leading-6" />
      <div className="flex items-center gap-3">
        <button disabled={pending || locked} className="h-9 rounded-lg border border-white/10 bg-white/5 px-4 text-sm font-semibold hover:bg-white/10 disabled:opacity-60">
          {pending ? "Saving..." : "Save edits"}
        </button>
        {state?.message && <span className={`text-sm ${state.ok ? "text-emerald-300" : "text-rose-300"}`}>{state.message}</span>}
      </div>
      <p className="text-xs text-slate-500">This exact text is the email body when the agent applies by email.</p>
    </form>
  );
}
