import type { Metadata } from "next";
import { resolveLandingLocale } from "@/components/brand-landing/locale";
import { brand } from "@/lib/branding";
import { getMessages } from "@/lib/i18n";

/**
 * Landing layout — no auth required, no sidebar. Served at / for unauthenticated
 * visitors; the brand landing (DESIGN.md → Brand layer) renders inside it.
 *
 * The brand fonts come from `@/lib/brand-fonts`, scoped by variable so the app's Inter stays untouched.
 */
export async function generateMetadata(): Promise<Metadata> {
  const { hero } = getMessages(await resolveLandingLocale()).brandLanding;
  return {
    title: `${brand.name} — ${hero.titleBefore}${hero.titleEm}${hero.titleAfter}`,
    description: hero.lead,
  };
}

export default async function LandingLayout({ children }: { children: React.ReactNode }) {
  return (
    <div lang={await resolveLandingLocale()}>
      {children}
    </div>
  );
}
