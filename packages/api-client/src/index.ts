/**
 * Typed API client for the Satish API.
 *
 * Two transport modes:
 * - Gateway mode (`apiPort` set): same-origin requests tagged with the
 *   XTransformPort query param, for sandboxes that expose a single port.
 * - Direct mode (`apiBase` set): absolute origin, e.g. http://127.0.0.1:8001.
 */

import type {
  AccountClosureOut,
  CapabilitiesOut,
  HealthOut,
  NotificationsPageOut,
  NotificationOut,
  SessionInfo,
  SessionOut,
  UserOut,
} from "@xp/shared-types";

export interface DevKey {
  id: string;
  name: string;
  prefix: string;
  network: string;
  created_at: string;
  last_used_at: string | null;
  secret: string | null; // only right after creating it
}

export interface DevHook {
  id: string;
  url: string;
  events: string[];
  secret: string;
  active: boolean;
  created_at: string;
}

export interface PriceAlert {
  id: string;
  currency: string;
  direction: "above" | "below";
  target: number;
  active: boolean;
  triggered_at: string | null;
  created_at: string;
}

export interface SavingsGoal {
  id: string;
  name: string;
  target_amount: number;
  currency: string; // "SAT" or a fiat code
  deadline: string | null;
  weekly_reminder: boolean;
  reached_at: string | null;
  created_at: string;
}

export type AgentScope = "read" | "request" | "pay";
export interface AgentKey {
  id: string;
  name: string;
  prefix: string;
  scopes: AgentScope[];
  paused: boolean;
  max_per_payment_sats: number;
  max_per_day_sats: number;
  spent_today_sats: number | null;
  created_at: string;
  last_used_at: string | null;
}
export interface AgentPayment {
  id: string;
  status: "sent" | "pending" | "failed" | "awaiting_approval" | "approved" | "declined" | "expired";
  route: "agent_wallet" | "approval";
  to: string;
  kind: "username" | "lightning" | "bitcoin";
  amount_sats: number;
  fee_sats: number | null;
  note: string | null;
  reason: string | null;
  created_at: string;
  decided_at: string | null;
}
export interface AgentOverview {
  keys: AgentKey[];
  wallet: { available: boolean; exists: boolean; network: string };
  ceilings: { max_per_payment_sats: number; max_per_day_sats: number; max_wallet_sats: number };
  approvals: AgentPayment[];
}

export interface XpClientConfig {
  apiPort?: string | number;
  apiBase?: string;
  fetchImpl?: typeof fetch;
  /** Raw bearer token provider; set by the Mini App from local storage. */
  getToken?: () => string | null;
}

export interface XpClient {
  health: () => Promise<HealthOut>;
  capabilities: () => Promise<CapabilitiesOut>;
  authTelegram: (initData?: string) => Promise<SessionOut>;
  me: () => Promise<UserOut>;
  devKeys: () => Promise<DevKey[]>;
  devCreateKey: (name: string, network: string) => Promise<DevKey>;
  devRevokeKey: (id: string) => Promise<void>;
  devHooks: () => Promise<DevHook[]>;
  devCreateHook: (url: string, events?: string[]) => Promise<DevHook>;
  devDeleteHook: (id: string) => Promise<void>;
  devTestHook: (id: string) => Promise<{ delivered: boolean; status_code: number | null; error: string | null }>;
  devDeliveries: (id: string) => Promise<{ id: string; event: string; status: string; attempts: number; last_status_code: number | null; last_error: string | null; created_at: string }[]>;
  devCreatePaymentRequest: (body: Record<string, unknown>) => Promise<Record<string, any>>;
  devPaymentRequests: () => Promise<{ data: Record<string, any>[] }>;
  devPaymentRequest: (id: string) => Promise<Record<string, any>>;
  devDemoShop: () => Promise<{ url: string }>;
  agentOverview: () => Promise<AgentOverview>;
  agentCreateKey: (body: { name: string; scopes: AgentScope[]; max_per_payment_sats: number; max_per_day_sats: number }) => Promise<AgentKey & { secret: string }>;
  agentUpdateKey: (id: string, body: Partial<Pick<AgentKey, "paused" | "scopes" | "max_per_payment_sats" | "max_per_day_sats" | "name">>) => Promise<AgentKey>;
  agentRevokeKey: (id: string) => Promise<void>;
  agentCreateWallet: () => Promise<{ exists: boolean; balance_sats: number }>;
  agentWallet: () => Promise<{ exists: boolean; available: boolean; balance_sats?: number; history?: { direction: string; amount_sats: number; fee_sats?: number; status?: string; at?: number }[] }>;
  agentTopup: (amount_sats?: number) => Promise<{ invoice: string; balance_sats: number }>;
  agentWithdraw: (amount_sats?: number) => Promise<{ status: string; amount_sats: number; fee_sats: number }>;
  agentRemoveWallet: () => Promise<void>;
  agentPayments: () => Promise<{ data: AgentPayment[] }>;
  agentApproval: (id: string) => Promise<AgentPayment & { destination: string; key_name: string }>;
  agentApprovalDone: (id: string, ref?: string) => Promise<AgentPayment>;
  agentApprovalDecline: (id: string) => Promise<AgentPayment>;
  currentNames: (network: string, identityPubkeys: string[]) => Promise<Record<string, string>>;
  groupPayment: (id: string) => Promise<{ id: string; kind: string; to_username: string; amount_sats: number; display: string; note: string | null; already_paid: boolean }>;
  groupPaid: (id: string, ref: string) => Promise<{ status: string }>;
  priceAlerts: () => Promise<PriceAlert[]>;
  addPriceAlert: (a: { currency: string; direction: "above" | "below"; target: number }) => Promise<PriceAlert>;
  deletePriceAlert: (id: string) => Promise<void>;
  goals: () => Promise<SavingsGoal[]>;
  addGoal: (g: { name: string; target_amount: number; currency: string; deadline?: string | null }) => Promise<SavingsGoal>;
  goalReached: (id: string) => Promise<SavingsGoal>;
  deleteGoal: (id: string) => Promise<void>;
  linkStart: () => Promise<{ code: string; poll_token: string; expires_in: number; bot_username: string | null }>;
  /** null while waiting for /link in Telegram. */
  linkPoll: (pollToken: string) => Promise<SessionOut | null>;
  logout: () => Promise<{ status: string; revoked: boolean }>;
  listSessions: () => Promise<SessionInfo[]>;
  revokeSession: (sessionId: string) => Promise<{ status: string; session_id: string }>;
  listNotifications: () => Promise<NotificationsPageOut>;
  markNotificationRead: (notificationId: string) => Promise<NotificationOut>;
  exportAccount: () => Promise<Response>;
  closeAccount: (confirm: "CLOSE") => Promise<AccountClosureOut>;
  handleCheck: (username: string, network: string) => Promise<{ username: string; available: boolean; reason: string | null }>;
  handleClaim: (body: HandleClaimIn) => Promise<HandleMeOut>;
  handleMe: (network: string) => Promise<HandleMeOut>;
  handleTopUp: (body: { network: string; identity_pubkey: string; addresses: SignedAddressIn[] }) => Promise<HandleMeOut>;
  handleAddress: (username: string, network: string) => Promise<IssuedAddressOut>;
  createRequest: (body: { network: string; amount_sats?: number; note?: string }) => Promise<PaymentRequestOut>;
  listRequests: () => Promise<PaymentRequestOut[]>;
  getRequest: (id: string) => Promise<PaymentRequestOut>;
  cancelRequest: (id: string) => Promise<PaymentRequestOut>;
  btcPrice: () => Promise<{ btc_ngn: number; btc_usd: number | null; updated_at: number; source: string }>;
  /** Price of 1 BTC in every currency (code -> price). */
  btcRates: () => Promise<{ btc: Record<string, number>; updated_at: number; source: string }>;
  onrampStatus: () => Promise<{ enabled: boolean; default_fiat: string }>;
  onrampLink: (body: { address: string; fiat?: string; amount?: number }) => Promise<{ url: string; expires_at: string }>;
  handleLightningPublish: (body: { network: string; identity_pubkey: string; ln_network: string; spark_address: string; signature: string }) => Promise<HandleLightningOut>;
  handleLightning: (username: string, network: string) => Promise<HandleLightningOut>;
  alertsStatus: (network: string) => Promise<WalletAlertsOut>;
  alertsSet: (body: { network: string; enabled: boolean; addresses?: string[] }) => Promise<WalletAlertsOut>;
  alertsWatch: (body: { network: string; addresses: string[] }) => Promise<WalletAlertsOut>;
}

export interface HandleLightningOut {
  username: string;
  identity_pubkey: string;
  ln_network: string;
  spark_address: string;
  signature: string;
}

export interface WalletAlertsOut {
  enabled: boolean;
  watched: number;
}

/** Plain-language error text for people, not developers. */
export function friendlyError(status: number, detail: string): string {
  if (status === 401) return "You're not signed in. Please open Satish from the Telegram bot.";
  if (status === 403) return "That isn't available on your account.";
  if (status === 404) {
    // Our own 404s explain themselves ("No Satish user called @x."); framework ones say "Not Found".
    const own = detail.trim();
    return own && own !== "Not Found" && /\s/.test(own) ? own : "We couldn't find that. It may have been removed.";
  }
  if (status === 429) return "You're going a bit fast. Please wait a moment and try again.";
  if (status >= 500) return "Something went wrong on our side. Please try again shortly.";
  // 400/409/422: the server's reason is usually meaningful; keep it short.
  const text = detail.replace(/^[A-Z_]+:\s*/, "").trim();
  return text ? text.charAt(0).toUpperCase() + text.slice(1) : "That didn't work. Please try again.";
}

export interface SignedAddressIn {
  address: string;
  index: number;
  signature: string;
}
export interface HandleClaimIn {
  network: string;
  username: string;
  identity_pubkey: string;
  addresses: SignedAddressIn[];
}
export interface HandleMeOut {
  username: string | null;
  identity_pubkey: string | null;
  available: number;
  max_index: number;
  issued_max_index: number;
  lightning_address?: string | null;
  lightning_network?: string | null;
}
export interface IssuedAddressOut {
  username: string;
  address: string;
  signature: string;
  identity_pubkey: string;
  reused: boolean;
}
export interface PaymentRequestOut {
  id: string;
  url: string;
  network: string;
  username: string;
  address: string;
  signature: string;
  identity_pubkey: string;
  amount_sats: number | null;
  note: string | null;
  status: "open" | "paid" | "cancelled";
  paid_sats: number;
  created_at: string;
  paid_at: string | null;
}

export function createXpClient(config: XpClientConfig = {}): XpClient {
  const doFetch = config.fetchImpl ?? fetch;

  function buildUrl(path: string): string {
    let url = path.startsWith("/") ? path : `/${path}`;
    if (config.apiPort) {
      url += (url.includes("?") ? "&" : "?") + `XTransformPort=${config.apiPort}`;
      // Gateway mode: same-origin. In a browser `fetch` resolves it naturally;
      // outside a browser an explicit origin keeps it callable.
      if (typeof window === "undefined" && typeof process !== "undefined") {
        const origin = process.env.XP_CLIENT_ORIGIN;
        if (origin) url = origin + url;
      }
    } else {
      url = (config.apiBase ?? "http://127.0.0.1:8001").replace(/\/$/, "") + url;
    }
    return url;
  }

  async function request<T>(path: string, init?: RequestInit): Promise<T> {
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      ...((init?.headers as Record<string, string>) ?? {}),
    };
    const token = config.getToken?.();
    if (token) headers.Authorization = `Bearer ${token}`;
    const res = await doFetch(buildUrl(path), {
      ...init,
      headers,
    });
    if (!res.ok) {
      let detail = res.statusText;
      try {
        const body = (await res.json()) as { detail?: unknown };
        if (typeof body?.detail === "string") {
          detail = body.detail;
        } else if (body?.detail && typeof body.detail === "object") {
          const reasons = (body.detail as { reasons?: string[] }).reasons;
          if (Array.isArray(reasons)) detail = reasons.join("; ");
          else detail = JSON.stringify(body.detail);
        }
      } catch {
        /* keep statusText */
      }
      throw new Error(friendlyError(res.status, detail));
    }
    if (res.status === 204) return undefined as T;
    if (res.status === 202) return { pending: true } as T;
    return (await res.json()) as T;
  }

  async function requestRaw(path: string): Promise<Response> {
    const headers: Record<string, string> = {};
    const token = config.getToken?.();
    if (token) headers.Authorization = `Bearer ${token}`;
    const res = await doFetch(buildUrl(path), { headers });
    if (!res.ok) throw new Error(`Satish API ${res.status}: ${res.statusText}`);
    return res;
  }

  return {
    health: () => request<HealthOut>("/api/v1/health"),
    capabilities: () => request<CapabilitiesOut>("/api/v1/capabilities"),
    me: () => request<UserOut>("/api/v1/auth/me"),
    devKeys: () => request("/api/v1/dev/keys"),
    devCreateKey: (name, network) => request("/api/v1/dev/keys", { method: "POST", body: JSON.stringify({ name, network }) }),
    devRevokeKey: (id) => request<void>(`/api/v1/dev/keys/${id}`, { method: "DELETE" }),
    devHooks: () => request("/api/v1/dev/webhooks"),
    devCreateHook: (url, events) => request("/api/v1/dev/webhooks", { method: "POST", body: JSON.stringify({ url, events: events ?? ["request.paid"] }) }),
    devDeleteHook: (id) => request<void>(`/api/v1/dev/webhooks/${id}`, { method: "DELETE" }),
    devTestHook: (id) => request(`/api/v1/dev/webhooks/${id}/test`, { method: "POST" }),
    devDeliveries: (id) => request(`/api/v1/dev/webhooks/${id}/deliveries`),
    devCreatePaymentRequest: (body) => request("/api/v1/dev/payment-requests", { method: "POST", body: JSON.stringify(body) }),
    devPaymentRequests: () => request("/api/v1/dev/payment-requests"),
    devDemoShop: () => request("/api/v1/dev/demo-shop", { method: "POST" }),
    agentOverview: () => request("/api/v1/agent"),
    agentCreateKey: (body) => request("/api/v1/agent/keys", { method: "POST", body: JSON.stringify(body) }),
    agentUpdateKey: (id, body) => request(`/api/v1/agent/keys/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
    agentRevokeKey: (id) => request<void>(`/api/v1/agent/keys/${id}`, { method: "DELETE" }),
    agentCreateWallet: () => request("/api/v1/agent/wallet", { method: "POST" }),
    agentWallet: () => request("/api/v1/agent/wallet"),
    agentTopup: (amount_sats) => request("/api/v1/agent/wallet/topup", { method: "POST", body: JSON.stringify({ amount_sats: amount_sats ?? null }) }),
    agentWithdraw: (amount_sats) => request("/api/v1/agent/wallet/withdraw", { method: "POST", body: JSON.stringify({ amount_sats: amount_sats ?? null }) }),
    agentRemoveWallet: () => request<void>("/api/v1/agent/wallet", { method: "DELETE" }),
    agentPayments: () => request("/api/v1/agent/payments"),
    agentApproval: (id) => request(`/api/v1/agent/approvals/${encodeURIComponent(id)}`),
    agentApprovalDone: (id, ref) => request(`/api/v1/agent/approvals/${encodeURIComponent(id)}/done`, { method: "POST", body: JSON.stringify({ ref: ref ?? null }) }),
    agentApprovalDecline: (id) => request(`/api/v1/agent/approvals/${encodeURIComponent(id)}/decline`, { method: "POST" }),
    devPaymentRequest: (id) => request(`/api/v1/dev/payment-requests/${encodeURIComponent(id)}`),
    currentNames: (network, identityPubkeys) =>
      request("/api/v1/handles/current-names", { method: "POST", body: JSON.stringify({ network, identity_pubkeys: identityPubkeys }) }),
    groupPayment: (id) => request(`/api/v1/group/${id}`),
    groupPaid: (id, ref) => request(`/api/v1/group/${id}/paid`, { method: "POST", body: JSON.stringify({ ref }) }),
    priceAlerts: () => request("/api/v1/alerts/price"),
    addPriceAlert: (a) => request("/api/v1/alerts/price", { method: "POST", body: JSON.stringify(a) }),
    deletePriceAlert: (id) => request<void>(`/api/v1/alerts/price/${id}`, { method: "DELETE" }),
    goals: () => request("/api/v1/goals"),
    addGoal: (g) => request("/api/v1/goals", { method: "POST", body: JSON.stringify(g) }),
    goalReached: (id) => request(`/api/v1/goals/${id}/reached`, { method: "POST" }),
    deleteGoal: (id) => request<void>(`/api/v1/goals/${id}`, { method: "DELETE" }),
    linkStart: () => request("/api/v1/auth/link/start", { method: "POST" }),
    linkPoll: async (pollToken) => {
      const r = await request<SessionOut | { pending: true }>("/api/v1/auth/link/poll", {
        method: "POST",
        body: JSON.stringify({ poll_token: pollToken }),
      });
      return r && "session_token" in r ? r : null;
    },
    authTelegram: (initData = "") =>
      request<SessionOut>("/api/v1/auth/telegram", {
        method: "POST",
        body: JSON.stringify({ init_data: initData }),
      }),
    logout: () =>
      request<{ status: string; revoked: boolean }>("/api/v1/auth/logout", { method: "POST" }),
    listSessions: () => request<SessionInfo[]>("/api/v1/auth/sessions"),
    revokeSession: (sessionId) =>
      request<{ status: string; session_id: string }>(`/api/v1/auth/sessions/${sessionId}`, {
        method: "DELETE",
      }),
    listNotifications: () => request<NotificationsPageOut>("/api/v1/notifications"),
    markNotificationRead: (notificationId) =>
      request<NotificationOut>(`/api/v1/notifications/${notificationId}/read`, {
        method: "POST",
      }),
    exportAccount: () => requestRaw("/api/v1/account/export"),
    handleCheck: (username, network) =>
      request(`/api/v1/handles/check?username=${encodeURIComponent(username)}&network=${network}`),
    handleClaim: (body) => request("/api/v1/handles/claim", { method: "POST", body: JSON.stringify(body) }),
    handleMe: (network) => request(`/api/v1/handles/me?network=${network}`),
    handleTopUp: (body) => request("/api/v1/handles/addresses", { method: "POST", body: JSON.stringify(body) }),
    handleAddress: (username, network) =>
      request(`/api/v1/handles/${encodeURIComponent(username)}/address?network=${network}`, { method: "POST" }),
    createRequest: (body) => request("/api/v1/requests", { method: "POST", body: JSON.stringify(body) }),
    listRequests: () => request("/api/v1/requests"),
    getRequest: (id) => request(`/api/v1/requests/${encodeURIComponent(id)}`),
    cancelRequest: (id) => request(`/api/v1/requests/${encodeURIComponent(id)}/cancel`, { method: "POST" }),
    btcPrice: () => request("/api/v1/price/btc"),
    btcRates: () => request("/api/v1/price/rates"),
    onrampStatus: () => request("/api/v1/onramp/status"),
    onrampLink: (body) => request("/api/v1/onramp/link", { method: "POST", body: JSON.stringify(body) }),
    handleLightningPublish: (body) => request("/api/v1/handles/lightning", { method: "POST", body: JSON.stringify(body) }),
    handleLightning: (username, network) =>
      request(`/api/v1/handles/${encodeURIComponent(username)}/lightning?network=${network}`),
    alertsStatus: (network) => request(`/api/v1/wallet/alerts?network=${network}`),
    alertsSet: (body) => request("/api/v1/wallet/alerts", { method: "PUT", body: JSON.stringify(body) }),
    alertsWatch: (body) => request("/api/v1/wallet/alerts/addresses", { method: "POST", body: JSON.stringify(body) }),
    closeAccount: (confirm) =>
      request<AccountClosureOut>("/api/v1/account/closure", {
        method: "POST",
        body: JSON.stringify({ confirm }),
      }),
  };
}
