import { api } from "@/lib/server/api";
import type { AgentStatus, Profile } from "@/lib/types";
import { SettingsForm } from "@/features/settings/settings-form";

export default async function Settings() {
  const [p, s] = await Promise.all([api<Profile>("/api/profile"), api<AgentStatus>("/api/status")]);
  if (!p.ok) return <p className="text-rose-300">{p.message}</p>;
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Resume and settings</h1>
      {s.ok && !s.data.email_ready && (
        <div className="rounded-2xl border border-amber-400/20 bg-amber-400/5 p-5 text-sm text-amber-100">
          <p className="font-semibold">Email applications are off.</p>
          <p className="mt-1 text-amber-200/80">
            To let the agent send applications from your Gmail: turn on 2-Step Verification in your Google account, create an
            app password (Google Account, Security, App passwords), then in Vercel open the <b>applypilot-api</b> project,
            Settings, Environment Variables, and add <code>SMTP_USER</code> (your Gmail address) and <code>SMTP_PASSWORD</code> (the
            16-letter app password). Redeploy. Your normal Gmail password is never used.
          </p>
        </div>
      )}
      <SettingsForm profile={p.data} />
    </div>
  );
}
