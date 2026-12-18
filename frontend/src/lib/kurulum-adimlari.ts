import type { BaslangicDurumu } from "@/lib/api/baslangic";

/** The required setup steps and which are done: ONE definition, read by the setup page and the strip above every page. */
export interface KurulumAdimlari {
  /** company, data, analysis, radar start (automation is optional and not counted) */
  zorunlu: [boolean, boolean, boolean, boolean];
  tamam: number;
  toplam: number;
}

export const KURULUM_ADIM_SAYISI = 4;

export function kurulumAdimlari(durum: BaslangicDurumu, radarBaslangicBakiyesiVar: boolean): KurulumAdimlari {
  // Done means nothing of the person's is left in it: a completed analysis next to one that still waits for
  // approval (or is running) is a step in progress, said as such inside the step.
  const analizTamam = durum.tamamlanan_analiz > 0 && durum.onay_bekleyen.length === 0 && durum.analizler.calisan === 0;
  const zorunlu: KurulumAdimlari["zorunlu"] = [
    durum.firma.var,
    durum.veri.analiz_sayisi > 0 || durum.veri.parasut_bagli,
    analizTamam,
    // The opening balance is a fact of a completed statement, whatever else is still waiting.
    durum.tamamlanan_analiz > 0 && radarBaslangicBakiyesiVar,
  ];
  return { zorunlu, tamam: zorunlu.filter(Boolean).length, toplam: KURULUM_ADIM_SAYISI };
}
