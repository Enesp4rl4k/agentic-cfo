/** Server only (uses node:net): never import this from a page. */
import { isIP } from "net";

/**
 * The address of the person signing in, for the backend's per-address limits, from the request the Next.js
 * server received. That request came through the one proxy in front of it (Caddy), which writes the address it
 * saw as the LAST `X-Forwarded-For` entry; earlier entries are the client's own claims and are not read.
 * Not an IP address (or no header at all): null, and nothing is forwarded.
 */
export function proxyClientIp(headers: Record<string, unknown> | undefined): string | null {
  const raw = headers?.["x-forwarded-for"];
  const text = Array.isArray(raw) ? raw.join(",") : typeof raw === "string" ? raw : "";
  const last = text.split(",").map((p) => p.trim()).filter(Boolean).pop();
  return last && isIP(last) ? last : null;
}
