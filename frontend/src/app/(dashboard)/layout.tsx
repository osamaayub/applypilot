import Link from "next/link";
import { logout } from "@/features/auth/actions";
import { requireSession } from "@/lib/server/session";

export const dynamic = "force-dynamic";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const me = await requireSession();
  return (
    <>
      <header className="sticky top-0 z-10 border-b border-white/5 bg-[#06070d]/70 backdrop-blur-xl">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <Link href="/" className="flex items-center gap-2.5 font-semibold">
            <span className="grid size-8 place-items-center rounded-lg bg-gradient-to-br from-indigo-500 to-fuchsia-500 text-sm font-bold">A</span>
            ApplyPilot
          </Link>
          <nav className="flex items-center gap-5 text-sm text-slate-300">
            <Link href="/" className="hover:text-white">Jobs</Link>
            <Link href="/queue" className="hover:text-white">Queue</Link>
            <Link href="/import" className="hover:text-white">Add a job</Link>
            <Link href="/settings" className="hover:text-white">Resume and settings</Link>
            <form action={logout} className="flex items-center gap-3">
              <span className="hidden text-xs text-slate-500 md:inline">{me.email}</span>
              <button className="text-slate-500 hover:text-white">Sign out</button>
            </form>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-6 py-8">{children}</main>
    </>
  );
}
