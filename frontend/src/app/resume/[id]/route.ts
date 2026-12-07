import { apiRaw } from "@/lib/server/api";
import { currentUser } from "@/lib/server/session";

/** Streams the (tailored) resume PDF from the API. "base" = the untailored resume. */
export async function GET(_: Request, { params }: { params: Promise<{ id: string }> }) {
  if (!(await currentUser())) return new Response("Sign in first", { status: 401 });
  const { id } = await params;
  if (!/^[a-z0-9]{1,32}$/i.test(id)) return new Response("Not found", { status: 404 });
  const r = await apiRaw(`/api/jobs/${id}/resume.pdf`);
  if (!r.ok) return new Response("Could not build the PDF", { status: r.status });
  return new Response(await r.arrayBuffer(), {
    headers: { "Content-Type": "application/pdf", "Content-Disposition": 'inline; filename="Resume.pdf"', "Cache-Control": "private, no-store" },
  });
}
