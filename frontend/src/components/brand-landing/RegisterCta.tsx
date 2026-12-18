"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/**
 * The sign-up link of the landing page. "By invitation" is said only where the server really asks for one
 * (GET /auth/registration says `open: false`); until it answers, and wherever sign-up is open (the local pilot
 * needs no invitation), the plain label stands.
 */
export function useInviteRequired(): boolean {
  const [required, setRequired] = useState(false);
  useEffect(() => {
    let cancelled = false;
    fetch(`${API_BASE}/api/v1/auth/registration`)
      .then((res) => res.json())
      .then((body) => {
        if (!cancelled && body?.data && body.data.open === false) setRequired(true);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);
  return required;
}

export function RegisterCta({ className, open, byInvite }: { className?: string; open: string; byInvite: string }) {
  const invite = useInviteRequired();
  return (
    <Link className={className} href="/auth/register">
      {invite ? byInvite : open}
    </Link>
  );
}

/** The closing sentence under the headline: the invitation sentence only where an invitation is required. */
export function RegisterNote({ className, open, byInvite }: { className?: string; open: string; byInvite: string }) {
  const invite = useInviteRequired();
  return <p className={className}>{invite ? byInvite : open}</p>;
}
