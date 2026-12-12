/** @type {import('next').NextConfig} */

// Bundle analyzer — run: ANALYZE=true npm run build
// Then open .next/analyze/client.html
const withBundleAnalyzer = process.env.ANALYZE === "true"
  ? (await import("@next/bundle-analyzer").then((m) => m.default({ enabled: true })))
  : (cfg) => cfg;

const nextConfig = {
  output: "standalone",
  distDir: process.env.NEXT_DIST_DIR || ".next",

  // The app uses no next/image, so the /_next/image optimizer is switched off. Next 14.2.35 had open advisories
  // in that endpoint (GHSA-2464-fhr4-w9xw, GHSA-2xp9-vwfh-vxw4, critical RCE); Next 15.5.x fixes them, and the
  // switch stays as defence in depth (docs/ops/dependency-audit.md).
  images: { unoptimized: true },

  // This is a fully client-side dashboard app: every route is rendered on demand (the root layout reads cookies()
  // and headers() for the locale and the CSP nonce), so there is no static prerendering. The Next 14 option
  // `experimental.missingSuspenseWithCSRBailout` was removed in Next 15 and is no longer needed here.

  // ── Performance: compiler optimizations ────────────────────────────────────
  compiler: {
    // Remove console.log in production builds
    removeConsole: process.env.NODE_ENV === "production"
      ? { exclude: ["error", "warn"] }
      : false,
  },

  // ── Security Headers ───────────────────────────────────────────────────────
  // The Content-Security-Policy is not here: it carries a per-request nonce, so src/middleware.ts sets it
  // (policy in src/lib/csp.ts, CSP_REPORT_ONLY switch). Caddy adds only HSTS and `?`-defaults of these.
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          // Legacy auditor off (OWASP): "1; mode=block" is itself an attack surface in old browsers; the CSP replaces it.
          { key: "X-XSS-Protection", value: "0" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=(), usb=(), bluetooth=(), accelerometer=(), gyroscope=(), magnetometer=(), browsing-topics=()" },
        ],
      },
      // The reset link carries a one-time token: never let the address leave in a Referer.
      // Listed after the rule above, so for this path it replaces that rule's Referrer-Policy.
      {
        source: "/auth/:page(reset-password|verify-email)",
        headers: [
          { key: "Referrer-Policy", value: "no-referrer" },
          { key: "Cache-Control", value: "no-store" },
        ],
      },
    ];
  },

  // ── Webpack: split large vendor chunks ─────────────────────────────────────
  webpack(config, { isServer }) {
    if (!isServer) {
      config.optimization.splitChunks = {
        ...config.optimization.splitChunks,
        cacheGroups: {
          // Recharts is large (~500KB) — isolate in its own chunk
          recharts: {
            test: /[\\/]node_modules[\\/]recharts[\\/]/,
            name: "recharts",
            chunks: "all",
            priority: 30,
          },
          // Radix UI primitives — shared across many components
          radix: {
            test: /[\\/]node_modules[\\/]@radix-ui[\\/]/,
            name: "radix",
            chunks: "all",
            priority: 20,
          },
          // lucide-react icon library — tree-shaken per import but still large
          lucide: {
            test: /[\\/]node_modules[\\/]lucide-react[\\/]/,
            name: "lucide",
            chunks: "all",
            priority: 15,
          },
        },
      };
    }
    return config;
  },
};

export default withBundleAnalyzer(nextConfig);
