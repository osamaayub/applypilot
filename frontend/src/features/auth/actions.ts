"use server";

import { redirect } from "next/navigation";
import type { ActionState } from "@/lib/server/action";
import { endSession, passwordMatches, startSession } from "@/lib/server/session";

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
