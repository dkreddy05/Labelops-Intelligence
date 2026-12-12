import { z } from "zod";

const PUBLIC_ENV_SCHEMA = z.object({
  VITE_API_BASE_URL: z
    .string()
    .trim()
    .min(1, "VITE_API_BASE_URL must be non-empty")
    .refine(
      (val) => val.startsWith("/") || val.startsWith("http://") || val.startsWith("https://"),
      "VITE_API_BASE_URL must be a relative path (e.g. /api) or http(s) URL",
    )
    .default("/api"),
  VITE_APP_MODE: z.enum(["synthetic"]).default("synthetic"),
});

export type PublicEnv = z.infer<typeof PUBLIC_ENV_SCHEMA>;

const FORBIDDEN_PUBLIC_SECRET_RE = /(?:PASSWORD|SECRET|DATABASE_URL|NEO4J_|POSTGRES_|TOKEN|PRIVATE_KEY)/i;

export function parsePublicEnv(raw: Record<string, unknown>): PublicEnv {
  for (const key of Object.keys(raw)) {
    if (key.startsWith("VITE_") && FORBIDDEN_PUBLIC_SECRET_RE.test(key)) {
      throw new Error(
        `Refusing to expose sensitive configuration via public VITE_* variable: ${key}`,
      );
    }
  }
  return PUBLIC_ENV_SCHEMA.parse({
    VITE_API_BASE_URL: raw.VITE_API_BASE_URL ?? "/api",
    VITE_APP_MODE: raw.VITE_APP_MODE ?? "synthetic",
  });
}

export const env: PublicEnv = parsePublicEnv(import.meta.env);
