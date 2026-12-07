"use client";

import { useActionState } from "react";
import { importJob } from "@/app/actions";

export function ImportForm() {
  const [state, action, pending] = useActionState(importJob, undefined);
  return (
    <form action={action} className="glass space-y-4 rounded-2xl p-6">
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="space-y-1 text-sm">Job title<input name="title" required minLength={2} className="field" placeholder="Full Stack Developer" /></label>
        <label className="space-y-1 text-sm">Company<input name="company" required className="field" placeholder="Acme" /></label>
        <label className="space-y-1 text-sm">Link to the posting<input name="url" type="url" className="field" placeholder="https://www.linkedin.com/jobs/view/..." /></label>
        <label className="space-y-1 text-sm">Location<input name="location" className="field" placeholder="Islamabad or Remote" /></label>
      </div>
      <label className="block space-y-1 text-sm">Application email (only if the posting asks you to email a CV)
        <input name="apply_email" type="email" className="field" placeholder="careers@company.com" />
      </label>
      <label className="block space-y-1 text-sm">Job description
        <textarea name="description" required minLength={50} rows={12} className="field" placeholder="Paste the full job description" />
      </label>
      {state?.message && <p className="text-sm text-rose-300">{state.message}</p>}
      <button disabled={pending} className="h-11 rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 px-6 font-semibold disabled:opacity-60">{pending ? "Adding..." : "Add job"}</button>
    </form>
  );
}
