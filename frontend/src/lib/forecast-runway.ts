import type { RunwayBlock } from "@/types";

/** A scenario's runway is a figure only when a proven balance and a measured burn stand behind it. */
export const runwayKnown = (basis: RunwayBlock["status"] | undefined) =>
  basis === undefined || basis === "computed" || basis === "not_burning";
