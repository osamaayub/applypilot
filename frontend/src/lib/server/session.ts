import "server-only";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { api } from "@/lib/server/api";
import { SESSION_COOKIE, sessionToken } from "@/lib/server/cookie";

/**
 * Accounts live in the FastAPI backend (scrypt-hashed password, one owner only). At sign-in the API returns a
 * random session token; we keep it in an httpOnly cookie and send it with every API call. The API checks it,
 * so a forged or expired cookie gets nothing.
 */
export type Me = { email: string };

export async function startSession(token: string, expiresAt: string): Promise<void> {
  (await cookies()).set(SESSION_COOKIE, token, {
    httpOnly: true, secure: process.env.NODE_ENV === "production", sameSite: "lax", path: "/", expires: new Date(expiresAt),
  });
}

export async function endSession(): Promise<void> {
  (await cookies()).delete(SESSION_COOKIE);
}

/** The signed-in owner, or null. Asks the API, so a revoked or expired session counts as signed out. */
export async function currentUser(): Promise<Me | null> {
  if (!(await sessionToken())) return null;
  const r = await api<Me>("/api/auth/me");
  if (r.ok) return r.data;
  if (r.status === 401) return null;
  throw new Error(r.message);
}

/** Call at the top of every protected page, route handler and server action. */
export async function requireSession(): Promise<Me> {
  const me = await currentUser();
  if (!me) redirect("/login");
  return me;
}
