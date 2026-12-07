/**
 * Server-only client for the ApplyPilot API. On Vercel every call carries the OIDC token Vercel signs for
 * this project; the API accepts nothing else. Locally (no VERCEL env) the API runs without OIDC.
 */
import "server-only";
import { getVercelOidcToken } from "@vercel/oidc";

export type * from "@/lib/types";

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
