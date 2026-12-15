"use client";

import { useRef, useState, type JSX, type KeyboardEvent } from "react";
import { tabOrder, type BrandLandingMessages, type TabId } from "./content";
import { SailMark } from "./SailMark";
import styles from "./brand.module.css";

/**
 * Four-tab product tour. Follows the WAI-ARIA tabs pattern: roving tabindex,
 * Arrow/Home/End move focus *and* selection, each tab names the one panel it
 * controls, the panel is labelled by the active tab. All text comes from the
 * i18n messages passed in as `copy`. Every figure in a panel belongs to a made-up
 * company: the window is tagged "Örnek" (sample) so no screen can be taken for a real one.
 */

type PanelProps = { copy: BrandLandingMessages["panels"] };
type Row = { name: string; due: string; amount: string };

function RowList({ title, rows }: { title: string; rows: Row[] }) {
  return (
    <div className={styles.breakdown}>
      <b>{title}</b>
      {rows.map((r) => (
        <span key={r.name}>
          <span>{r.name} · {r.due}</span>
          <span className={styles.mono}>{r.amount}</span>
        </span>
      ))}
    </div>
  );
}

function WeekPanel({ copy }: PanelProps) {
  const w = copy.week;
  const usd = w.otherCurrency;
  return (
    <div className={styles.panelBody}>
      <span className={styles.eyebrow}>{w.date}</span>
      <RowList title={w.payTitle} rows={w.pay} />
      <RowList title={w.collectTitle} rows={[...w.collect, { name: usd.name, due: `${usd.due} · ${usd.note}`, amount: usd.amount }]} />
      <div className={styles.pills}>
        <span className={styles.pillWarn}>{w.leftOutTitle}</span>
      </div>
      <p className={styles.muted}>{w.leftOut}</p>
    </div>
  );
}

function MissingPanel({ copy }: PanelProps) {
  const m = copy.missing;
  return (
    <div className={styles.panelBody}>
      <span className={styles.eyebrow}>{m.title}</span>
      <div className={styles.candidates}>
        {m.rows.map((r) => (
          <div key={r.what} className={styles.candidate}>
            <span><b>{r.what}</b> · {r.why}</span>
          </div>
        ))}
      </div>
      <div className={styles.pills}>
        {m.actions.map((a) => (
          <span key={a} className={styles.pillOk}>{a}</span>
        ))}
      </div>
      <p className={styles.muted}>{m.note}</p>
    </div>
  );
}

function CustomerPanel({ copy }: PanelProps) {
  const c = copy.customer;
  return (
    <div className={styles.panelBody}>
      <span className={styles.eyebrow}>{c.title}</span>
      <p className={styles.approvalTitle}><b>{c.overdue}</b></p>
      <div className={styles.pills}>
        {c.marks.map((mark) => (
          <span key={mark} className={styles.pillOk}>{mark}</span>
        ))}
        <span className={styles.pillWarn}>{c.promise}</span>
      </div>
      <div className={styles.candidates}>
        <div className={styles.candidateOn}>
          <span><b>{c.draftTitle}</b> · {c.draft}</span>
        </div>
        <div className={styles.candidate}>
          <span><b>{c.missingTitle}</b> · {c.missingItems.join(" · ")}</span>
        </div>
      </div>
      <p className={styles.muted}>{c.notSent}</p>
    </div>
  );
}

function SummaryPanel({ copy }: PanelProps) {
  const s = copy.summary;
  return (
    <div className={`${styles.panelBody} ${styles.reportRow}`}>
      <div className={styles.paper}>
        <span className={styles.paperHead}><SailMark size={14} small /> {s.paper}</span>
        {s.lines.map((l) => (
          <span key={l.k} className={styles.paperLine}><span>{l.k}</span><b className={styles.mono}>{l.v}</b></span>
        ))}
        <span className={styles.paperHead}>{s.unknownsTitle}</span>
        {s.unknowns.map((u) => (
          <span key={u} className={styles.paperLine}>{u}</span>
        ))}
      </div>
      <div className={styles.archive}>
        <span className={styles.eyebrow}>{s.hideNames}</span>
        <span><span>{s.archive}</span><b>{s.file}</b></span>
      </div>
    </div>
  );
}

const PANELS: Record<TabId, (props: PanelProps) => JSX.Element> = {
  hafta: WeekPanel,
  eksik: MissingPanel,
  musteri: CustomerPanel,
  ozet: SummaryPanel,
};

export function ProductTabs({ copy }: { copy: BrandLandingMessages }) {
  const [active, setActive] = useState<TabId>("hafta");
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const index = tabOrder.indexOf(active);
  const text = copy.tabs[active];
  const Panel = PANELS[active];

  const select = (i: number) => {
    const next = (i + tabOrder.length) % tabOrder.length;
    setActive(tabOrder[next]);
    refs.current[next]?.focus();
  };

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    switch (e.key) {
      case "ArrowRight": e.preventDefault(); select(index + 1); break;
      case "ArrowLeft": e.preventDefault(); select(index - 1); break;
      case "Home": e.preventDefault(); select(0); break;
      case "End": e.preventDefault(); select(tabOrder.length - 1); break;
      default: break;
    }
  };

  return (
    <>
      <div className={styles.tablist} role="tablist" aria-label={copy.product.tablistLabel} onKeyDown={onKeyDown}>
        {tabOrder.map((id, i) => (
          <button
            key={id}
            ref={(node) => {
              refs.current[i] = node;
            }}
            id={`tab-${id}`}
            type="button"
            role="tab"
            className={styles.tab}
            aria-selected={id === active}
            aria-controls="urun-panel"
            tabIndex={id === active ? 0 : -1}
            onClick={() => setActive(id)}
          >
            <span className={styles.tabNum}>{String(i + 1).padStart(2, "0")}</span>
            {copy.tabs[id].label}
          </button>
        ))}
      </div>

      <div className={styles.tourRow}>
        <div className={styles.tourText} key={active}>
          <h3 className={styles.display}>{text.title}</h3>
          <p>{text.body}</p>
          <ul>
            {text.bullets.map((b) => (
              <li key={b}>{b}</li>
            ))}
          </ul>
        </div>
        <div className={styles.window} role="tabpanel" id="urun-panel" aria-labelledby={`tab-${active}`}>
          <div className={styles.windowBar}>
            <span /><span /><span />
            <code>{text.path}</code>
            <em className={styles.sampleTag}>{copy.product.sample}</em>
          </div>
          <div className={styles.windowBody}>
            <div className={styles.windowRail} aria-hidden="true"><SailMark size={26} small ember="#D9652A" /></div>
            <div className={styles.windowMain} key={active}>
              <Panel copy={copy.panels} />
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
