"use client";

import { useOrgSettings } from "@/hooks/useOrgSettings";

/** The company's locale for dates and numbers ("tr-TR" until the settings arrive): one place that says so. */
export function useOrgLocale(): string {
  const { org } = useOrgSettings();
  return org?.locale || "tr-TR";
}
