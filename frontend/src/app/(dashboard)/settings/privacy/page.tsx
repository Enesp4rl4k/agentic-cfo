"use client";

import { BeyondViewerOnly } from "@/components/ui/beyond-viewer-only";
import { PrivacyPanel } from "@/components/privacy/PrivacyPanel";

/** The overview behind this screen is not in a read-only member's scope: they are told so and nothing is asked. */
export default function PrivacySettingsPage() {
  return <BeyondViewerOnly><PrivacyPanel /></BeyondViewerOnly>;
}
