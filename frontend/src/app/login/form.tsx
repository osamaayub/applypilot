"use client";

import { useActionState } from "react";
import { login } from "@/app/actions";

export function LoginForm() {
  const [state, action, pending] = useActionState(login, undefined);
  return (
    <form action={action} className="space-y-3">
      <label className="block text-sm text-slate-300" htmlFor="password">Password</label>
      <input id="password" name="password" type="password" required autoFocus autoComplete="current-password" className="field" />
      {state?.message && <p className="text-sm text-rose-300">{state.message}</p>}
      <button disabled={pending} className="h-11 w-full rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 font-semibold disabled:opacity-60">
        {pending ? "Checking..." : "Sign in"}
      </button>
    </form>
  );
}
