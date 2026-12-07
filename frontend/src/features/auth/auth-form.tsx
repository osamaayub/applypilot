"use client";

import { useActionState } from "react";
import { login, signup } from "./actions";

/** "signup" is shown only while no account exists; after that the page shows "login". */
export function AuthForm({ mode }: { mode: "signup" | "login" }) {
  const isSignup = mode === "signup";
  const [state, action, pending] = useActionState(isSignup ? signup : login, undefined);
  return (
    <form action={action} className="space-y-3">
      <label className="block text-sm text-slate-300" htmlFor="email">Email</label>
      <input id="email" name="email" type="email" required autoFocus autoComplete="email" className="field" />
      <label className="block text-sm text-slate-300" htmlFor="password">Password</label>
      <input id="password" name="password" type="password" required minLength={isSignup ? 10 : 1}
        autoComplete={isSignup ? "new-password" : "current-password"} className="field" />
      {isSignup && (
        <>
          <label className="block text-sm text-slate-300" htmlFor="confirm">Confirm password</label>
          <input id="confirm" name="confirm" type="password" required minLength={10} autoComplete="new-password" className="field" />
          <p className="text-xs text-slate-500">At least 10 characters. This becomes the only account; sign-up closes after this.</p>
        </>
      )}
      {state?.message && <p role="alert" className="text-sm text-rose-300">{state.message}</p>}
      <button disabled={pending} className="h-11 w-full rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 font-semibold disabled:opacity-60">
        {pending ? "Please wait..." : isSignup ? "Create account" : "Sign in"}
      </button>
    </form>
  );
}
