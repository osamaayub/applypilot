/** Shared types, safe for client and server. They mirror backend/app/domain/models.py. */
export type Status = "new" | "skipped" | "prepared" | "sending" | "applied" | "failed" | "filtered";
export type Job = {
  id: string; source: string; title: string; company: string; location: string; remote: boolean; url: string;
  apply_url: string; apply_email: string; email_source?: string; description?: string; posted_at: string | null; quick_score: number;
  status: Status; created_at: string | null; has_email?: boolean;
};
export type Requirement = { skill: string; importance: "must" | "nice"; verdict: "yes" | "partial" | "no"; quote: string | null; verified: boolean };
export type SkillGroup = { group: string; items: string[] };
export type Entry = { title: string; org: string; location: string; dates: string; bullets: string[] };
export type Resume = { name: string; headline: string; contact: string[]; summary: string; skills: SkillGroup[]; experience: Entry[]; projects: Entry[]; education: Entry[] };
export type Preferences = {
  titles: string[]; locations: string[]; remote: boolean; exclude: string[]; companies_greenhouse: string[]; companies_lever: string[];
  companies_ashby: string[]; min_score_to_prepare: number; autopilot: boolean; min_score_to_apply: number; daily_apply_cap: number;
  find_hiring_emails: boolean; target_companies: TargetCompany[]; open_applications_per_day: number; open_application_role: string; max_job_age_days: number;
};
export type TargetCompany = { name: string; email: string; website: string };
export type QueueItem = { job: Job; score: number; capped: boolean; cover_letter: string };
export type Profile = { resume: Resume; preferences: Preferences };
export type Tailored = { headline: string; summary: string; skills: SkillGroup[]; bullets: { id: string; text: string; kept_original: boolean }[]; notes: string[] };
export type Application = {
  job_id: string; score: number; capped: boolean; requirements: Requirement[]; cover_letter: string; tailored: Tailored;
  resume?: Resume | null;
  status: "prepared" | "sending" | "applied" | "failed"; channel: "" | "email" | "manual"; error: string; applied_at: string | null; created_at: string | null;
};
export type AgentStatus = { counts: Partial<Record<Status, number>>; email_ready: boolean; can_notify: boolean; email_help: string; ai_ready: boolean; autopilot: boolean; applied_today: number; events: { at: string; kind: string; message: string }[] };
