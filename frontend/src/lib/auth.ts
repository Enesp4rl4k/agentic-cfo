/**
 * NextAuth configuration — credentials provider that authenticates
 * against the FastAPI backend JWT endpoint.
 *
 * Session strategy: JWT (stateless, stored in HttpOnly cookie).
 * The backend access_token is stored in the NextAuth JWT and forwarded
 * to API calls via the Authorization header.
 */
import type { NextAuthOptions } from "next-auth";
import CredentialsProvider from "next-auth/providers/credentials";
import { freshToken } from "@/lib/authRefresh";
import { syncIdentity } from "@/lib/sessionIdentity";
import { EMAIL_UNVERIFIED, LOGIN_UNAVAILABLE, loginFailureCode } from "@/lib/loginErrors";
import { proxyClientIp } from "@/lib/loginClientIp";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
// The sign-in request is made by this server, not by the browser. Behind the reverse proxy the public API address
// would send it out and back in through Caddy, which then sees the server's own address for every customer (one
// shared login limit). BACKEND_INTERNAL_URL (docker-compose.prod.yml: http://backend:8000) goes straight to the backend
// over the private network, where the client address we forward is believed (TRUSTED_PROXY_COUNT=1).
const LOGIN_API_BASE = process.env.BACKEND_INTERNAL_URL || API_BASE;

function isKnownLoginFailure(code: string): boolean {
  return code === EMAIL_UNVERIFIED || code === LOGIN_UNAVAILABLE || code.startsWith("rate_limited");
}

export const authOptions: NextAuthOptions = {
  // Use JWT strategy — no DB adapter needed on the frontend
  session: { strategy: "jwt", maxAge: 7 * 24 * 60 * 60 },

  pages: {
    signIn:  "/auth/login",
    signOut: "/auth/login",
    error:   "/auth/login",
  },

  providers: [
    CredentialsProvider({
      id:   "credentials",
      name: "Email & Password",
      credentials: {
        email:    { label: "Email",    type: "email" },
        password: { label: "Password", type: "password" },
        access_token:  { label: "SSO access token", type: "text" },
        refresh_token: { label: "SSO refresh token", type: "text" },
        provider:      { label: "SSO provider", type: "text" },
      },

      async authorize(credentials, req) {
        if (credentials?.access_token) {
          try {
            const res = await fetch(`${API_BASE}/api/v1/auth/me`, {
              headers: { Authorization: `Bearer ${credentials.access_token}` },
            });
            if (!res.ok) return null;

            const json = await res.json();
            const user = json?.data;
            if (!user?.user_id || !user?.email) return null;

            return {
              id: user.user_id,
              email: user.email,
              name: user.full_name ?? user.email,
              role: user.role,
              orgId: user.org_id ?? null,
              accessToken: credentials.access_token,
              refreshToken: credentials.refresh_token ?? "",
            };
          } catch {
            return null;
          }
        }

        if (!credentials?.email || !credentials?.password) return null;

        try {
          const headers: Record<string, string> = { "Content-Type": "application/json" };
          const clientIp = proxyClientIp(req?.headers);
          if (clientIp) headers["X-Forwarded-For"] = clientIp;
          const res = await fetch(`${LOGIN_API_BASE}/api/v1/auth/login`, {
            method:  "POST",
            headers,
            body: JSON.stringify({
              email:    credentials.email,
              password: credentials.password,
            }),
          });

          if (res.status === 403) {
            const refused = await res.json().catch(() => null);
            // The address is not verified yet: the login page says so and offers the link again.
            if (refused?.data?.state === "email_unverified") throw new Error(EMAIL_UNVERIFIED);
          }
          // Too many tries, or the backend is down: say so. A wrong password stays one generic answer.
          const failure = loginFailureCode(res.status, res.headers.get("Retry-After"));
          if (failure) throw new Error(failure);
          if (!res.ok) return null;

          const json = await res.json();
          const data = json?.data;
          if (!data?.access_token) return null;

          return {
            id:            data.user.user_id,
            email:         data.user.email,
            name:          data.user.full_name ?? data.user.email,
            role:          data.user.role,
            orgId:         data.user.org_id ?? null,
            accessToken:   data.access_token,
            refreshToken:  data.refresh_token,
          };
        } catch (err) {
          if (err instanceof Error && isKnownLoginFailure(err.message)) throw err;
          // The backend could not be reached at all.
          throw new Error(LOGIN_UNAVAILABLE);
        }
      },
    }),
  ],

  callbacks: {
    /**
     * Persist backend tokens + user metadata in the NextAuth JWT cookie.
     */
    async jwt({ token, user, trigger }) {
      if (user) {
        token.userId       = user.id;
        token.role         = user.role;
        token.orgId        = user.orgId;
        token.accessToken  = user.accessToken;
        token.refreshToken = user.refreshToken;
        return token;
      }
      // Every getSession() passes here: trade the refresh token for a new
      // access token shortly before the 30-minute one expires.
      const fresh = await freshToken(token, { apiBase: API_BASE });
      // `useSession().update()` after creating or switching organisation: the
      // role and organisation in the cookie are the ones from sign-in.
      return trigger === "update" ? syncIdentity(fresh, { apiBase: API_BASE }) : fresh;
    },

    /**
     * Expose needed fields to the client via useSession().
     */
    async session({ session, token }) {
      session.user = {
        ...session.user,
        id:    token.userId,
        role:  token.role,
        orgId: token.orgId ?? null,
      };
      session.accessToken = token.accessToken;
      session.error       = token.error;
      return session;
    },
  },

  secret: process.env.NEXTAUTH_SECRET,
};
