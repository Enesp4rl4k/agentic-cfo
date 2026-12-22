"use client";

import { useState } from "react";
import { Download } from "lucide-react";
import { downloadBlob } from "@/components/privacy/types";
import { useI18n } from "@/hooks/useI18n";
import { apiClient } from "@/lib/api/client";

/** The weekly table as a file: the server writes it from the same figures this page shows. */
export function RadarCsvButton({ anchorDate }: Readonly<{ anchorDate: string }>) {
  const { t } = useI18n();
  const copy = t.cashRadar;
  const [failed, setFailed] = useState(false);

  const download = () => {
    setFailed(false);
    void downloadBlob((path, config) => apiClient.get(path, config), "/ledger/cash-radar.csv", `nakit-radari-${anchorDate}.csv`)
      .catch(() => setFailed(true));
  };

  return (
    <span className="flex flex-col items-end gap-1">
      <button
        type="button"
        onClick={download}
        className="inline-flex min-h-[44px] items-center gap-1.5 rounded-md border border-border bg-background px-3 text-sm font-medium hover:bg-accent"
      >
        <Download className="h-4 w-4" aria-hidden="true" />
        {copy.csvDownload}
      </button>
      {failed && <span role="alert" className="text-xs text-destructive">{copy.csvFailed}</span>}
    </span>
  );
}
