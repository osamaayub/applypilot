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
          <p className="font-semibold">{s.data.can_notify ? "Email reaches only you for now." : "Email is off."}</p>
          <p className="mt-1 text-amber-200/80">{s.data.email_help}.</p>
        </div>
      )}
      <SettingsForm profile={p.data} />
    </div>
  );
}
