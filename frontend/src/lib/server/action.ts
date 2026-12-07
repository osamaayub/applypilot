import "server-only";

// Not a "use server" module on purpose: run() must not become a client-callable action.

import { revalidatePath } from "next/cache";
import { api } from "@/lib/server/api";
import { requireSession } from "@/lib/server/session";

export type ActionState = { ok?: boolean; message?: string } | undefined;

/** Every mutation goes through here: session check, API call, cache refresh, a message for the UI. */
export async function run(path: string, init: RequestInit, done: string, refresh: string[]): Promise<ActionState> {
  await requireSession();
  const r = await api<Record<string, unknown>>(path, init);
  refresh.forEach((p) => revalidatePath(p));
  return r.ok ? { ok: true, message: done } : { message: r.message };
}
