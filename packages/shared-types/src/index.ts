/**
 * Shared TypeScript contracts mirroring xp_core/schemas/api.py.
 *
 * These types are the single source of truth for the Nuxt app and the
 * api-client package. Keep them in sync with the FastAPI response models.
 */

export type Env = "dev" | "regtest" | "testnet" | "staging" | "prod";

export interface ComponentStatus {
  name: string;
  status: "ok" | "error" | "not_configured";
  detail: string | null;
}

export interface HealthOut {
  status: "ok" | "degraded";
  env: Env;
  version: string;
  database: ComponentStatus;
  queue: ComponentStatus;
  lightning: ComponentStatus;
}

export interface CapabilitiesOut {
  wallets: string;
  lightning: string;
  notes: string[];
}

export interface UserOut {
  id: string;
  display_name: string | null;
  status: string;
  created_at: string;
}

export interface SessionOut {
  session_token: string;
  user: UserOut;
  mode: "telegram" | "dev";
}

export interface SessionInfo {
  id: string;
  created_via: string;
  created_at: string;
  last_used_at: string | null;
  expires_at: string;
}

export interface NotificationOut {
  id: string;
  kind: string;
  payload: Record<string, unknown> | null;
  job_id: string | null;
  run_id: string | null;
  read_at: string | null;
  relay_status: string | null;
  created_at: string;
}

export interface NotificationsPageOut {
  notifications: NotificationOut[];
  unread: number;
}

export interface AccountClosureOut {
  status: string;
  closed_at: string;
  erased: Record<string, number>;
  anonymized: Record<string, number>;
  retained: string[];
  disclosures: string[];
}
