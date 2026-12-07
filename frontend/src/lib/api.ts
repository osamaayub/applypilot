import "server-only";
import { getVercelOidcToken } from "@vercel/oidc";

/** Types mirror backend/app/models.py */
export type Status = "new" | "skipped" | "prepared" | "applied" | "failed";
export type Job = {
  id: string; source: string; title: string; company: string; location: string; remote: boolean; url: string;
  apply_url: string; apply_email: string; description?: string; posted_at: string | null; quick_score: number;
  status: Status; created_at: string | null; has_email?: boolean;
};
export type Requirement = { skill: string; importance: "must" | "nice"; verdict: "yes" | "partial" | "no"; quote: string | null; verified: boolean };
export type SkillGroup = { group: string; items: string[] };
export type Entry = { title: string; org: string; location: string; dates: string; bullets: string[] };
export type Resume = { name: string; headline: string; contact: string[]; summary: string; skills: SkillGroup[]; experience: Entry[]; projects: Entry[]; education: Entry[] };
export type Preferences = {
  titles: string[]; locations: string[]; remote: boolean; exclude: string[]; companies_greenhouse: string[]; companies_lever: string[];
  companies_ashby: string[]; min_score_to_prepare: number; autopilot: boolean; min_score_to_apply: number; daily_apply_cap: number;
};
export type Profile = { resume: Resume; preferences: Preferences };
export type Tailored = { headline: string; summary: string; skills: SkillGroup[]; bullets: { id: string; text: string; kept_original: boolean }[]; notes: string[] };
export type Application = {
  job_id: string; score: number; capped: boolean; requirements: Requirement[]; cover_letter: string; tailored: Tailored;
  status: "prepared" | "applied" | "failed"; channel: "" | "email" | "manual"; error: string; applied_at: string | null; created_at: string | null;
};
export type AgentStatus = { counts: Partial<Record<Status, number>>; email_ready: boolean; autopilot: boolean; applied_today: number; events: { at: string; kind: string; message: string }[] };

const API = process.env.API_URL ?? "http://localhost:8000";

/** On Vercel each request carries a short-lived OIDC token signed for this project; the API only accepts that. */
async function authorization(): Promise<string | undefined> {
  if (!process.env.VERCEL) return undefined;
  try {
    return `Bearer ${await getVercelOidcToken()}`;
  } catch {
    return undefined;
  }
}

export type Result<T> = { ok: true; data: T } | { ok: false; status: number; message: string };

export async function api<T>(path: string, init?: RequestInit): Promise<Result<T>> {
  const headers = new Headers(init?.headers);
  headers.set("Content-Type", "application/json");
  const auth = await authorization();
  if (auth) headers.set("Authorization", auth);
  try {
    const res = await fetch(`${API}${path}`, { ...init, headers, cache: "no-store" });
    const body = await res.json().catch(() => null);
    if (!res.ok) {
      const d = body?.detail;
      return { ok: false, status: res.status, message: typeof d === "string" ? d : Array.isArray(d) ? `${d[0]?.loc?.at(-1)}: ${d[0]?.msg}` : "Something went wrong." };
    }
    return { ok: true, data: body as T };
  } catch {
    return { ok: false, status: 503, message: "The agent server is not reachable." };
  }
}

/** For binary responses (the resume PDF). */
export async function apiRaw(path: string): Promise<Response> {
  const headers = new Headers();
  const auth = await authorization();
  if (auth) headers.set("Authorization", auth);
  return fetch(`${API}${path}`, { headers, cache: "no-store" });
}
