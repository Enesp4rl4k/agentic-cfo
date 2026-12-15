/**
 * What the sign-up API said, in plain words per field.
 *
 * The API answers 422 with `{ error, details: [{ loc: ["body", "email"], type, ... }] }` (the request envelope),
 * 400 with `{ detail }` when an address is taken and verification is off, and 403 when sign-up is closed. The page
 * used to read `detail` only and said "Kayıt başarısız." for all of them. This maps each to the copy in
 * `t.firstRun.registerErrors`; it adds nothing the API did not already say (an existing address is named only when
 * the API itself says so).
 */
export type RegisterField = "fullName" | "email" | "password";
export type RegisterErrorKey = "emailInvalid" | "emailTaken" | "passwordShort" | "passwordRejected" | "nameInvalid" | "general";

export type RegisterFailure = {
  fields: Partial<Record<RegisterField, RegisterErrorKey>>;
  general: RegisterErrorKey | null;
};

const FIELD_OF: Record<string, RegisterField> = { email: "email", password: "password", full_name: "fullName" };

type Detail = { loc?: unknown[]; type?: string };

function fieldKey(field: RegisterField, type: string): RegisterErrorKey {
  if (field === "email") return "emailInvalid";
  if (field === "fullName") return "nameInvalid";
  return type === "string_too_short" ? "passwordShort" : "passwordRejected";
}

export function registerFailure(status: number, body: unknown): RegisterFailure {
  const data = (body ?? {}) as { details?: unknown; detail?: unknown };
  const fields: RegisterFailure["fields"] = {};
  if (status === 422 && Array.isArray(data.details)) {
    for (const item of data.details as Detail[]) {
      const field = FIELD_OF[String(item?.loc?.[1] ?? "")];
      if (field && !fields[field]) fields[field] = fieldKey(field, String(item?.type ?? ""));
    }
  }
  if (status === 400 && typeof data.detail === "string" && data.detail.toLowerCase().includes("zaten kayıtlı")) {
    fields.email = "emailTaken";
  }
  return { fields, general: Object.keys(fields).length ? null : "general" };
}

const EMAIL_SHAPE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

/** The mistakes that can be said before anything is sent. */
export function accountStepErrors(v: { fullName: string; email: string; password: string }): RegisterFailure["fields"] {
  const out: RegisterFailure["fields"] = {};
  if (!v.fullName.trim()) out.fullName = "nameInvalid";
  if (!EMAIL_SHAPE.test(v.email.trim())) out.email = "emailInvalid";
  if (v.password.length < 8) out.password = "passwordShort";
  return out;
}

/** The first field with an error, in the order the form shows them. */
export function firstInvalid(fields: RegisterFailure["fields"]): RegisterField | null {
  return (["fullName", "email", "password"] as const).find((f) => fields[f]) ?? null;
}
