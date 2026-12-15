/**
 * Structure of the brand landing. Copy does NOT live here: every visible string, sample names and
 * amounts included, is in `lib/i18n/messages/{tr,en}.ts` under `brandLanding` (the U4 gate keeps new copy
 * out of components). The sample company is made up and every panel is tagged as a sample.
 */
import type { MessageTree } from "@/lib/i18n";

export type BrandLandingMessages = MessageTree["brandLanding"];

export const tabOrder = ["hafta", "eksik", "musteri", "ozet"] as const;
export type TabId = (typeof tabOrder)[number];
