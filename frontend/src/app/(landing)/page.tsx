import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { getToken } from "next-auth/jwt";
import { BrandLanding } from "@/components/brand-landing/BrandLanding";
import { resolveLandingLocale } from "@/components/brand-landing/locale";
import { APP_HOME } from "@/lib/routes";

/**
 * The public landing (Tunç Çağı). It replaced the earlier C-Suite landing,
 * whose components were removed from the codebase.
 *
 * It is for visitors: a person who is already signed in and opens the bare address goes to their own home. The check
 * is here and not in the middleware because a redirect built there takes the server's own host name (`localhost`),
 * which has no session cookie when the person typed `127.0.0.1`; this one is relative to the address they used.
 */
export default async function LandingPage() {
  const jar = await cookies();
  const token = await getToken({
    req: { cookies: Object.fromEntries(jar.getAll().map((c) => [c.name, c.value])), headers: {} } as never,
    secret: process.env.NEXTAUTH_SECRET,
  });
  if (token) redirect(APP_HOME);
  return <BrandLanding locale={await resolveLandingLocale()} />;
}
