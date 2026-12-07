import { redirect } from "next/navigation";
import { api } from "@/lib/server/api";
import { currentUser } from "@/lib/server/session";
import { AuthForm } from "@/features/auth/auth-form";

export const dynamic = "force-dynamic";

export default async function Login() {
  if (await currentUser().catch(() => null)) redirect("/");
  const status = await api<{ signup_open: boolean }>("/api/auth/status");
  const signup = status.ok && status.data.signup_open;
  return (
    <main className="grid min-h-screen place-items-center px-6">
      <div className="glass w-full max-w-sm rounded-3xl p-8">
        <div className="mb-6 flex items-center gap-3">
          <span className="grid size-10 place-items-center rounded-xl bg-gradient-to-br from-indigo-500 to-fuchsia-500 font-bold">A</span>
          <div>
            <h1 className="text-lg font-semibold">{signup ? "Create your account" : "ApplyPilot"}</h1>
            <p className="text-xs text-slate-400">Your private job application agent</p>
          </div>
        </div>
        {status.ok ? <AuthForm mode={signup ? "signup" : "login"} /> : <p className="text-sm text-rose-300">{status.message}</p>}
      </div>
    </main>
  );
}
