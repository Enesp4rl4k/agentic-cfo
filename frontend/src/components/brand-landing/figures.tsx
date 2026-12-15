import styles from "./brand.module.css";

/**
 * Mythological figures, black-figure technique: a one-colour silhouette
 * (`currentColor`), details incised in the ground colour (`--inc`), one ember
 * detail each. Decorative only (`aria-hidden`), always faint and in the
 * background. Their motion is CSS and stops under `prefers-reduced-motion`.
 */

type FigureProps = { className?: string; width?: number; height?: number };

export function TrojanHorse({ className, width = 270, height = 248 }: FigureProps) {
  const wheel = (cx: number) => (
    <g key={cx} className={styles.spin} style={{ transformOrigin: `${cx}px 194px` }}>
      <circle cx={cx} cy="194" r="13" fill="currentColor" />
      <path
        d={`M${cx} 183 L${cx} 205 M${cx - 11} 194 L${cx + 11} 194 M${cx - 8} 186 L${cx + 8} 202 M${cx + 8} 186 L${cx - 8} 202`}
        fill="none"
        stroke="var(--inc)"
        strokeWidth="1.4"
      />
    </g>
  );
  return (
    <svg viewBox="0 0 240 220" width={width} height={height} className={className} aria-hidden="true" focusable="false">
      <g className={styles.rock} style={{ transformOrigin: "120px 186px" }}>
        <g fill="currentColor">
          <rect x="22" y="174" width="186" height="10" rx="2" />
          <path d="M46 126 L58 126 L58 176 L46 176 Z M70 126 L82 126 L82 176 L70 176 Z M144 126 L156 126 L156 176 L144 176 Z M166 126 L178 126 L178 176 L166 176 Z" />
          <rect x="38" y="84" width="152" height="54" rx="14" />
          <path d="M150 92 L168 30 L194 36 L178 100 Z" />
          <path d="M166 26 C176 16 200 20 216 40 L220 52 C214 58 202 56 194 52 L176 46 Z" />
          <path d="M170 26 L174 6 L183 24 Z" />
          <path d="M42 92 C20 100 16 126 24 152 L31 150 C27 128 31 110 46 104 Z" />
          <path d="M168 34 L160 32 L165 42 L156 42 L162 52 L153 54 L158 64 L150 68 L156 76 L148 82 L154 90 Z" />
        </g>
        <g fill="none" stroke="var(--inc)" strokeWidth="1.2" strokeLinecap="round" opacity=".75">
          <path d="M44 98 L184 98 M40 111 L188 111 M42 124 L186 124 M158 52 L184 58 M155 66 L181 72 M152 80 L178 86" />
          <path d="M52 132 L52 170 M76 132 L76 170 M150 132 L150 170 M172 132 L172 170 M46 152 L82 136 M144 152 L178 136" />
          <circle cx="204" cy="36" r="3" />
        </g>
        <rect className={styles.pulse} x="102" y="104" width="26" height="22" rx="2" fill="#7A3A1C" />
      </g>
      {[50, 96, 142, 186].map(wheel)}
    </svg>
  );
}

export function Wolf({ className, width = 250, height = 208 }: FigureProps) {
  return (
    <svg viewBox="0 0 240 200" width={width} height={height} className={className} aria-hidden="true" focusable="false">
      <g fill="currentColor">
        <path d="M8 198 L40 178 L120 172 L202 176 L234 198 Z" />
        <g className={styles.tail} style={{ transformOrigin: "62px 114px" }}>
          <path d="M62 110 C38 112 20 128 18 158 C24 152 30 150 36 150 C32 160 34 168 38 174 C44 154 54 140 66 130 Z" />
        </g>
        <g className={styles.breath} style={{ transformOrigin: "120px 116px" }}>
          <path d="M58 116 C64 92 104 84 150 88 C170 90 182 100 184 116 C184 132 168 140 140 142 L96 142 C76 142 60 134 58 116 Z" />
          <path d="M150 90 C164 80 172 74 180 70 L192 110 C186 128 172 136 160 138 Z" />
        </g>
        <path d="M164 132 C168 148 170 162 172 178 L182 178 C180 162 178 146 176 130 Z" />
        <path d="M148 134 C150 150 150 164 150 178 L160 178 C160 162 160 148 160 132 Z" />
        <path d="M72 128 C62 140 60 150 66 160 C68 166 64 172 60 178 L72 178 C78 170 80 160 78 152 C80 144 84 138 88 134 Z" />
        <path d="M90 136 C92 148 94 160 94 178 L104 178 C106 160 104 146 102 138 Z" />
        <path d="M170 94 C172 76 178 62 188 54 C196 50 206 52 214 58 C222 62 230 66 234 72 C233 78 226 81 214 81 L206 82 C200 88 194 98 188 110 Z" />
        <g className={styles.ear} style={{ transformOrigin: "196px 56px" }}><path d="M186 56 L190 36 L198 52 Z M196 54 L204 36 L207 56 Z" /></g>
      </g>
      <circle className={styles.pulse} cx="214" cy="64" r="3.4" fill="#D9A07E" />
      <g fill="none" stroke="var(--inc)" strokeWidth="1.1" strokeLinecap="round" opacity=".8">
        <path d="M176 84 l6 10 M172 94 l6 10 M168 104 l6 10 M180 74 l6 10 M80 136 Q110 144 140 136 M208 64 q4 -3 9 0 M226 72 l6 1 M214 78 q8 2 16 -1" />
      </g>
    </svg>
  );
}

export function TreeOfLife({ className, width = 28, height = 34 }: FigureProps) {
  return (
    <svg viewBox="0 0 200 240" width={width} height={height} className={className} aria-hidden="true" focusable="false">
      <circle cx="100" cy="22" r="10" fill="#C2561C" />
      <path d="M94 204 L91 118 L109 118 L106 204 Z" fill="currentColor" />
      <g fill="none" stroke="currentColor" strokeWidth="6" strokeLinecap="round">
        <path d="M100 152 C80 142 66 126 60 106" /><path d="M100 152 C120 142 134 126 140 106" />
        <path d="M100 130 C86 118 80 100 82 80" /><path d="M100 130 C114 118 120 100 118 80" />
        <path d="M100 122 L100 62" /><path d="M96 206 C82 214 66 218 48 226" /><path d="M104 206 C118 214 134 218 152 226" />
      </g>
      <g fill="currentColor">
        <circle cx="60" cy="100" r="15" /><circle cx="140" cy="100" r="15" /><circle cx="82" cy="74" r="13" />
        <circle cx="118" cy="74" r="13" /><circle cx="100" cy="54" r="15" />
      </g>
    </svg>
  );
}
