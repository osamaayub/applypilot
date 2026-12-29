/**
 * Server-only client for the ApplyPilot API. Every call carries two things: the OIDC token Vercel signs for
 * this project (proves the call comes from this frontend) and the owner's session token from the httpOnly
 * cookie (proves who is signed in). Locally (no VERCEL env) the API runs without OIDC.
 */
import "server-only";
import { getVercelOidcToken } from "@vercel/oidc";
import { sessionToken } from "@/lib/server/cookie";

export type * from "@/lib/types";

const API = process.env.API_URL ?? "http://localhost:8000";

/** On Vercel each request carries a short-lived OIDC token signed for this project; the API only accepts that. */
async function authHeaders(headers: Headers): Promise<void> {
  const auth = await authorization();
  if (auth) headers.set("Authorization", auth);
  const token = await sessionToken();
  if (token) headers.set("X-Session-Token", token);
}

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
  await authHeaders(headers);
  try {
    const res = await fetch(`${API}${path}`, { ...init, headers, cache: "no-store" });
    const body = await res.json().catch(() => null);
    if (!res.ok) {
      const d = body?.detail;
      return { ok: false, status: res.status, message: typeof d === "string" ? d : Array.isArray(d) ? `${d[0]?.loc?.at(-1)}: ${d[0]?.msg}` : res.status === 504 ? "This took too long and was stopped. Please try again." : "Something went wrong." };
    }
    return { ok: true, data: body as T };
  } catch {
    return { ok: false, status: 503, message: "The agent server is not reachable." };
  }
}

/** For binary responses (the resume PDF). */
export async function apiRaw(path: string): Promise<Response> {
  const headers = new Headers();
  await authHeaders(headers);
  return fetch(`${API}${path}`, { headers, cache: "no-store" });
}
