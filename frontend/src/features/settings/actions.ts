"use server";

import { revalidatePath } from "next/cache";
import type { ActionState } from "@/lib/server/action";
import { api } from "@/lib/server/api";
import type { Profile } from "@/lib/types";
import { requireSession } from "@/lib/server/session";

const list = (v: FormDataEntryValue | null) => String(v ?? "").split(/[,\n]/).map((s) => s.trim()).filter(Boolean);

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
    },
  };
  const r = await api<Profile>("/api/profile", { method: "PUT", body: JSON.stringify(p) });
  revalidatePath("/settings");
  revalidatePath("/");
  return r.ok ? { ok: true, message: "Saved." } : { message: r.message };
}
