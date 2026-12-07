"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { api, type Profile } from "@/lib/api";
import { endSession, passwordMatches, requireSession, startSession } from "@/lib/session";

export type ActionState = { ok?: boolean; message?: string } | undefined;

export async function login(_: ActionState, form: FormData): Promise<ActionState> {
  const pw = String(form.get("password") ?? "");
  if (!passwordMatches(pw)) {
    await new Promise((r) => setTimeout(r, 800)); // slow down guessing
    return { message: "Wrong password." };
  }
  await startSession();
  redirect("/");
}

export async function logout() {
  await endSession();
  redirect("/login");
}

async function run(path: string, init: RequestInit, done: string, refresh: string[]): Promise<ActionState> {
  await requireSession();
  const r = await api<Record<string, unknown>>(path, init);
  refresh.forEach((p) => revalidatePath(p));
  return r.ok ? { ok: true, message: done } : { message: r.message };
}

export async function findJobs(): Promise<ActionState> {
  await requireSession();
  const r = await api<{ found: number; kept: number; new: number; sources: Record<string, string> }>("/api/jobs/refresh", { method: "POST" });
  revalidatePath("/");
  if (!r.ok) return { message: r.message };
  const broken = Object.entries(r.data.sources).filter(([, v]) => v.startsWith("error")).map(([k]) => k);
  return { ok: true, message: `Read ${r.data.found} jobs, ${r.data.kept} fit, ${r.data.new} new.` + (broken.length ? ` Not reachable now: ${broken.join(", ")}.` : "") };
}

export async function prepareTop(): Promise<ActionState> {
  await requireSession();
  const r = await api<{ prepared: number; scores: number[]; errors: string[] }>("/api/agent/prepare-top", { method: "POST" });
  revalidatePath("/");
  if (!r.ok) return { message: r.message };
  return { ok: true, message: r.data.prepared ? `Prepared ${r.data.prepared}: scores ${r.data.scores.join(", ")}.` : "Nothing new to prepare. Find jobs first." };
}

export async function prepare(jobId: string): Promise<ActionState> {
  return run(`/api/jobs/${encodeURIComponent(jobId)}/prepare`, { method: "POST" }, "Prepared.", [`/jobs/${jobId}`, "/"]);
}

export async function saveLetter(jobId: string, _: ActionState, form: FormData): Promise<ActionState> {
  return run(`/api/jobs/${encodeURIComponent(jobId)}/letter`, { method: "PUT", body: JSON.stringify({ cover_letter: String(form.get("cover_letter") ?? "") }) },
    "Saved.", [`/jobs/${jobId}`]);
}

export async function applyByEmail(jobId: string): Promise<ActionState> {
  return run(`/api/jobs/${encodeURIComponent(jobId)}/apply`, { method: "POST" }, "Sent from your Gmail.", [`/jobs/${jobId}`, "/"]);
}

export async function markApplied(jobId: string): Promise<ActionState> {
  return run(`/api/jobs/${encodeURIComponent(jobId)}/mark-applied`, { method: "POST" }, "Marked as applied.", [`/jobs/${jobId}`, "/"]);
}

export async function skip(jobId: string): Promise<ActionState> {
  await run(`/api/jobs/${encodeURIComponent(jobId)}/skip`, { method: "POST" }, "Skipped.", ["/"]);
  redirect("/");
}

export async function importJob(_: ActionState, form: FormData): Promise<ActionState> {
  await requireSession();
  const body = Object.fromEntries(["title", "company", "url", "location", "apply_email", "description"].map((k) => [k, String(form.get(k) ?? "").trim()]));
  const r = await api<{ id: string }>("/api/jobs/import", { method: "POST", body: JSON.stringify(body) });
  if (!r.ok) return { message: r.message };
  revalidatePath("/");
  redirect(`/jobs/${r.data.id}`);
}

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
