"use client";

import { useActionState } from "react";
import { saveSettings } from "./actions";
import { ActionButton } from "@/components/ui/action-button";
import { outreachNow } from "@/features/jobs/actions";
import type { Profile } from "@/lib/types";

function Text({ name, label, value, hint }: { name: string; label: string; value: string[]; hint?: string }) {
  return (
    <label className="block space-y-1 text-sm">
      {label}
      <textarea name={name} defaultValue={value.join(", ")} rows={2} className="field" />
      {hint && <span className="text-xs text-slate-500">{hint}</span>}
    </label>
  );
}

function Num({ name, label, value, max, min = 0 }: { name: string; label: string; value: number; max: number; min?: number }) {
  return (
    <label className="block space-y-1 text-sm">{label}<input name={name} type="number" min={min} max={max} defaultValue={value} className="field" /></label>
  );
}

export function SettingsForm({ profile }: { profile: Profile }) {
  const [state, action, pending] = useActionState(saveSettings, undefined);
  const p = profile.preferences;
  return (
    <form action={action} className="grid gap-6 lg:grid-cols-2">
      <section className="glass space-y-4 rounded-2xl p-6">
        <h2 className="font-semibold">What to look for</h2>
        <Text name="titles" label="Job titles containing any of" value={p.titles} />
        <Text name="locations" label="On-site cities that are fine" value={p.locations} hint="Remote jobs open to Pakistan are always included when Remote is on." />
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" name="remote" defaultChecked={p.remote} /> Include remote jobs</label>
        <Text name="exclude" label="Skip jobs that mention" value={p.exclude} />
        <Num name="max_job_age_days" label="Ignore jobs posted more than this many days ago" value={p.max_job_age_days} min={1} max={365} />
        <Text name="companies_greenhouse" label="Greenhouse company boards" value={p.companies_greenhouse} hint="The name in boards.greenhouse.io/NAME, e.g. vercel" />
        <Text name="companies_lever" label="Lever company boards" value={p.companies_lever} hint="The name in jobs.lever.co/NAME" />
        <Text name="companies_ashby" label="Ashby company boards" value={p.companies_ashby} hint="The name in jobs.ashbyhq.com/NAME" />
      </section>
      <section className="glass space-y-4 rounded-2xl p-6">
        <h2 className="font-semibold">Autopilot</h2>
        <label className="flex items-start gap-2 text-sm">
          <input type="checkbox" name="autopilot" defaultChecked={p.autopilot} className="mt-1" />
          <span>Send email applications automatically every morning, for jobs that ask for applications by email and score high enough. If the address doesn&apos;t match the company, it waits for you.</span>
        </label>
        <Num name="min_score_to_apply" label="Lowest score to auto-apply" value={p.min_score_to_apply} max={100} />
        <Num name="daily_apply_cap" label="Most applications per day" value={p.daily_apply_cap} max={20} />
        <Num name="min_score_to_prepare" label="Skip prepared jobs scoring below" value={p.min_score_to_prepare} max={100} />
        <label className="flex items-start gap-2 text-sm">
          <input type="checkbox" name="find_hiring_emails" defaultChecked={p.find_hiring_emails} className="mt-1" />
          <span>For good matches without an email, look for the company&apos;s hiring email (careers@, jobs@, hr@) on its own website.</span>
        </label>
        <h2 className="pt-2 font-semibold">Open applications</h2>
        <p className="text-xs text-slate-500">
          Companies you&apos;d like to work for, even without a posted opening. One per line: <code>Company, hiring email, website</code>.
          With Autopilot on, the agent writes a letter from your resume and their website and emails each company once, ever.
        </p>
        <textarea name="target_companies" rows={6} className="field font-mono text-xs" spellCheck={false}
          placeholder={"Acme Tech, careers@acme.pk, https://acme.pk\nBeta Labs, hr@betalabs.com, betalabs.com"}
          defaultValue={p.target_companies.map((c) => [c.name, c.email, c.website].filter(Boolean).join(", ")).join("\n")} />
        <Num name="open_applications_per_day" label="Open applications per day (part of the daily limit above)" value={p.open_applications_per_day} max={10} />
        <label className="block space-y-1 text-sm">Role to apply for
          <input name="open_application_role" defaultValue={p.open_application_role} maxLength={80} className="field" />
        </label>
        <ActionButton action={outreachNow} label="Send today's open applications now" busy="Writing and sending..."
          confirm="Email open applications to the next companies on your list now? Save your settings first." variant="ghost" />
        <h2 className="pt-2 font-semibold">Your resume</h2>
        <p className="text-xs text-slate-500">The single source of truth. Cover letters and tailored resumes can only use facts written here.</p>
        <textarea name="resume" defaultValue={JSON.stringify(profile.resume, null, 2)} rows={18} className="field font-mono text-xs" spellCheck={false} />
        <a href="/resume/base" target="_blank" className="inline-block text-sm text-indigo-300 underline">Preview as PDF</a>
      </section>
      <div className="flex items-center gap-3 lg:col-span-2">
        <button disabled={pending} className="h-11 rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 px-6 font-semibold disabled:opacity-60">{pending ? "Saving..." : "Save settings"}</button>
        {state?.message && <span className={`text-sm ${state.ok ? "text-emerald-300" : "text-rose-300"}`}>{state.message}</span>}
      </div>
    </form>
  );
}
