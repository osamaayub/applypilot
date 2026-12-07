import { redirect } from "next/navigation";
import { hasSession } from "@/lib/server/session";
import { LoginForm } from "@/features/auth/login-form";

export default async function Login() {
  if (await hasSession()) redirect("/");
  return (
    <main className="grid min-h-screen place-items-center px-6">
      <div className="glass w-full max-w-sm rounded-3xl p-8">
        <div className="mb-6 flex items-center gap-3">
          <span className="grid size-10 place-items-center rounded-xl bg-gradient-to-br from-indigo-500 to-fuchsia-500 font-bold">A</span>
          <div>
            <h1 className="text-lg font-semibold">ApplyPilot</h1>
            <p className="text-xs text-slate-400">Your private job application agent</p>
          </div>
        </div>
        <LoginForm />
      </div>
    </main>
  );
}
