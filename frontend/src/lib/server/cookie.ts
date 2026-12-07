import "server-only";
import { cookies } from "next/headers";

/** The httpOnly cookie that holds the session token the API issued at sign-in. JavaScript in the page can't read it. */
export const SESSION_COOKIE = "applypilot_session";

export async function sessionToken(): Promise<string | undefined> {
  return (await cookies()).get(SESSION_COOKIE)?.value;
}
