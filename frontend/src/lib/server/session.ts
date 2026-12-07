import "server-only";
import { createHmac, timingSafeEqual } from "node:crypto";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";

/**
 * A single-user app: one password (APP_PASSWORD) and a signed, httpOnly session cookie.
 * The cookie holds only an expiry time and an HMAC of it, signed with SESSION_SECRET.
 */
export const SESSION_COOKIE = "applypilot_session";
const DAYS = 14;

function secret(): string {
  const s = process.env.SESSION_SECRET;
  if (!s || s.length < 32) throw new Error("SESSION_SECRET must be set (32+ characters)");
  return s;
}

function sign(value: string): string {
  return createHmac("sha256", secret()).update(value).digest("base64url");
}

function equal(a: string, b: string): boolean {
  const x = Buffer.from(a);
  const y = Buffer.from(b);
  return x.length === y.length && timingSafeEqual(x, y);
}

export function passwordMatches(input: string): boolean {
  const expected = process.env.APP_PASSWORD;
  if (!expected) return false;
  // compare HMACs so the comparison takes the same time whatever the input length
  return equal(sign(`pw:${input}`), sign(`pw:${expected}`));
}

export async function startSession(): Promise<void> {
  const exp = String(Date.now() + DAYS * 864e5);
  (await cookies()).set(SESSION_COOKIE, `${exp}.${sign(exp)}`, {
    httpOnly: true, secure: process.env.NODE_ENV === "production", sameSite: "lax", path: "/", maxAge: DAYS * 86400,
  });
}

export async function endSession(): Promise<void> {
  (await cookies()).delete(SESSION_COOKIE);
}

export async function hasSession(): Promise<boolean> {
  const raw = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!raw) return false;
  const [exp, sig] = raw.split(".");
  if (!exp || !sig || !equal(sig, sign(exp))) return false;
  return Number(exp) > Date.now();
}

/** Call at the top of every protected page, route handler and server action. */
export async function requireSession(): Promise<void> {
  if (!(await hasSession())) redirect("/login");
}
