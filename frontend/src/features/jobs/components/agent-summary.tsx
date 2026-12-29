import { ActionButton } from "@/components/ui/action-button";
import { Pill } from "@/components/ui/score";
import type { AgentStatus } from "@/lib/types";
import { findJobs, prepareTop } from "../actions";

export function AgentSummary({ status }: { status: AgentStatus }) {
  return (
    <section className="flex flex-wrap items-end justify-between gap-6">
      <div>
        <h1 className="text-3xl font-semibold tracking-tight">Your job agent</h1>
        <p className="mt-1 text-slate-400">Islamabad and remote roles that fit your resume. Every document is checked against your real experience.</p>
        <div className="mt-3 flex flex-wrap gap-2">
          <Pill tone={status.ai_ready ? "green" : "rose"}>{status.ai_ready ? "AI ready" : "AI not set up: add GROQ_API_KEY"}</Pill>
          <Pill tone={status.autopilot ? "green" : "slate"}>Autopilot {status.autopilot ? "on" : "off"}</Pill>
          <Pill tone={status.email_ready ? "green" : "amber"}>{status.email_ready ? "Email sending ready" : status.can_notify ? "Email to you only: verify a domain" : "Email sending not set up"}</Pill>
          <Pill tone="indigo">Applied today: {status.applied_today}</Pill>
        </div>
      </div>
      <div className="flex flex-wrap items-start gap-3">
        <ActionButton action={findJobs} label="Find jobs now" busy="Reading job boards..." />
        <ActionButton action={prepareTop} label="Prepare top matches" busy="Writing documents..." variant="ghost" />
      </div>
    </section>
  );
}
