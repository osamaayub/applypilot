"use server";

import { redirect } from "next/navigation";
import { api } from "@/lib/server/api";
import type { ActionState } from "@/lib/server/action";
import { endSession, startSession } from "@/lib/server/session";

type SessionOut = { token: string; expires_at: string; email: string };

function credentials(form: FormData) {
  return { email: String(form.get("email") ?? "").trim(), password: String(form.get("password") ?? "") };
}

export async function login(_: ActionState, form: FormData): Promise<ActionState> {
  const r = await api<SessionOut>("/api/auth/login", { method: "POST", body: JSON.stringify(credentials(form)) });
  if (!r.ok) return { message: r.message };
  await startSession(r.data.token, r.data.expires_at);
  redirect("/");
}

export async function signup(_: ActionState, form: FormData): Promise<ActionState> {
  const c = credentials(form);
  if (c.password !== String(form.get("confirm") ?? "")) return { message: "The two passwords don't match." };
  const r = await api<SessionOut>("/api/auth/signup", { method: "POST", body: JSON.stringify(c) });
  if (!r.ok) return { message: r.message };
  await startSession(r.data.token, r.data.expires_at);
  redirect("/settings");
}

export async function logout() {
  await api("/api/auth/logout", { method: "POST" }); // ends the session on the server too
  await endSession();
  redirect("/login");
}
