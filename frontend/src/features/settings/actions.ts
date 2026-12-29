"use server";

import { revalidatePath } from "next/cache";
import type { ActionState } from "@/lib/server/action";
import { api } from "@/lib/server/api";
import type { Profile, TargetCompany } from "@/lib/types";
import { requireSession } from "@/lib/server/session";

const list = (v: FormDataEntryValue | null) => String(v ?? "").split(/[,\n]/).map((s) => s.trim()).filter(Boolean);

const EMAIL = /^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/;

/** "Company, email, website" per line. Returns the companies, or the first line that doesn't parse. */
function companies(v: FormDataEntryValue | null): { ok: TargetCompany[] } | { bad: string } {
  const out: TargetCompany[] = [];
  for (const line of String(v ?? "").split("\n").map((l) => l.trim()).filter(Boolean)) {
    const [name, email, website = ""] = line.split(",").map((x) => x.trim());
    if (!name || !email || !EMAIL.test(email)) return { bad: line };
    out.push({ name, email, website });
  }
  return { ok: out };
}

export async function saveSettings(_: ActionState, form: FormData): Promise<ActionState> {
  await requireSession();
  const current = await api<Profile>("/api/profile");
  if (!current.ok) return { message: current.message };
  let resume = current.data.resume;
  try {
    resume = JSON.parse(String(form.get("resume") ?? ""));
  } catch {
    return { message: "The resume is not valid JSON. Nothing was saved." };
  }
  const targets = companies(form.get("target_companies"));
  if ("bad" in targets) return { message: `This company line needs "Company, email, website": ${targets.bad}` };
  const p: Profile = {
    resume,
    preferences: {
      ...current.data.preferences,
      titles: list(form.get("titles")),
      locations: list(form.get("locations")),
      exclude: list(form.get("exclude")),
      remote: form.get("remote") === "on",
      companies_greenhouse: list(form.get("companies_greenhouse")),
      companies_lever: list(form.get("companies_lever")),
      companies_ashby: list(form.get("companies_ashby")),
      min_score_to_prepare: Number(form.get("min_score_to_prepare")),
      autopilot: form.get("autopilot") === "on",
      min_score_to_apply: Number(form.get("min_score_to_apply")),
      daily_apply_cap: Number(form.get("daily_apply_cap")),
      find_hiring_emails: form.get("find_hiring_emails") === "on",
      target_companies: targets.ok,
      open_applications_per_day: Number(form.get("open_applications_per_day")),
      max_job_age_days: Number(form.get("max_job_age_days")) || current.data.preferences.max_job_age_days,
      open_application_role: String(form.get("open_application_role") ?? "").trim() || "Full-Stack Developer",
    },
  };
  const r = await api<Profile>("/api/profile", { method: "PUT", body: JSON.stringify(p) });
  revalidatePath("/settings");
  revalidatePath("/");
  return r.ok ? { ok: true, message: "Saved." } : { message: r.message };
}
