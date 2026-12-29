"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { run, type ActionState } from "@/lib/server/action";
import { api } from "@/lib/server/api";
import { requireSession } from "@/lib/server/session";

export async function findJobs(): Promise<ActionState> {
  await requireSession();
  const r = await api<{ found: number; kept: number; new: number; filtered_saved: number; sources: Record<string, string> }>("/api/jobs/refresh", { method: "POST" });
  revalidatePath("/");
  if (!r.ok) return { message: r.message };
  const broken = Object.entries(r.data.sources).filter(([, v]) => v.startsWith("error")).map(([k]) => k);
  return { ok: true, message: `Read ${r.data.found} jobs, ${r.data.kept} fit, ${r.data.new} new, ${r.data.filtered_saved} more saved as filtered out.` + (broken.length ? ` Not reachable now: ${broken.join(", ")}.` : "") };
}

export async function prepareTop(): Promise<ActionState> {
  await requireSession();
  const r = await api<{ prepared: number; scores: number[]; errors: string[] }>("/api/agent/prepare-top", { method: "POST" });
  revalidatePath("/");
  if (!r.ok) return { message: r.message };
  if (!r.data.prepared && r.data.errors.length) return { message: `The AI couldn't prepare any job: ${r.data.errors.slice(0, 3).join("; ")}. Please try again in a few minutes.` };
  return { ok: true, message: r.data.prepared ? `Prepared ${r.data.prepared}: scores ${r.data.scores.join(", ")}.${r.data.errors.length ? ` ${r.data.errors.length} failed.` : ""}` : "Nothing new to prepare. Find jobs first." };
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

export async function markNotSent(jobId: string): Promise<ActionState> {
  return run(`/api/jobs/${encodeURIComponent(jobId)}/not-sent`, { method: "POST" }, "You can send it again.", [`/jobs/${jobId}`, "/"]);
}

export async function skip(jobId: string): Promise<ActionState> {
  const r = await run(`/api/jobs/${encodeURIComponent(jobId)}/skip`, { method: "POST" }, "Skipped.", ["/"]);
  if (!r?.ok) return r;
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

export async function outreachNow(): Promise<ActionState> {
  await requireSession();
  const r = await api<{ open_applications: { sent: number; companies?: string[]; reason?: string; errors?: string[]; not_contacted_yet?: number };
    digest: { sent: boolean; reason?: string } }>("/api/agent/outreach", { method: "POST" });
  revalidatePath("/");
  if (!r.ok) return { message: r.message };
  const o = r.data.open_applications;
  if (o.reason) return { message: `Not sent: ${o.reason}.` };
  return { ok: true, message: o.sent ? `Sent open applications to ${o.companies?.join(", ")}. ${o.not_contacted_yet} left on your list.`
    : `Nothing sent today.${o.errors?.length ? " " + o.errors.join("; ") : ""}` };
}
