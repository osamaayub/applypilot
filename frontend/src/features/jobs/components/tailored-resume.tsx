import type { Resume, Tailored } from "@/lib/types";

export function TailoredResume({ tailored, resume }: { tailored: Tailored; resume: Resume | null }) {
  const entries = resume ? [...resume.experience.map((e, i) => ({ e, p: `e${i}.` })), ...resume.projects.map((e, i) => ({ e, p: `p${i}.` }))] : [];
  return (
    <section className="glass rounded-2xl p-6 lg:col-span-2">
      <h2 className="mb-1 font-semibold">Tailored resume</h2>
      <p className="mb-4 text-xs text-slate-500">Reordered and reworded for this job. Rewrites that added a number or a technology you don&apos;t have were changed back to your original words.</p>
      {tailored.notes.length > 0 && (
        <ul className="mb-4 space-y-1 rounded-xl border border-amber-400/20 bg-amber-400/5 p-3 text-sm text-amber-200">
          {tailored.notes.map((n, i) => <li key={i}>• {n}</li>)}
        </ul>
      )}
      <p className="font-semibold text-indigo-200">{tailored.headline}</p>
      <p className="mt-2 text-sm text-slate-300">{tailored.summary}</p>
      {entries.map(({ e, p }) => (
        <div key={p} className="mt-4">
          <p className="text-sm font-semibold">{e.title} <span className="font-normal text-slate-500">· {e.org}</span></p>
          <ul className="mt-1 space-y-1">
            {tailored.bullets.filter((b) => b.id.startsWith(p)).map((b) => (
              <li key={b.id} className="text-sm text-slate-300">
                - {b.text} {b.kept_original && <span className="ml-1 rounded bg-white/5 px-1.5 text-[10px] text-slate-500">original</span>}
              </li>
            ))}
          </ul>
        </div>
      ))}
    </section>
  );
}
