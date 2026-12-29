<template>
  <div>
    <h1 class="page-title">Connect to Claude</h1>
    <p class="page-sub">
      Let Claude (or another AI assistant) use Satish for you: check prices, ask people to pay you, and pay for things you ask
      it to. You decide what each key can do, and you can pause it at any time.
    </p>

    <section class="card how">
      <b>How payments stay safe</b>
      <ul class="small">
        <li>Your main wallet's keys never leave this phone. Claude can't spend from it; it can only <b>ask</b>, and you approve each payment here with the usual checks.</li>
        <li>For small Lightning payments without asking, fund an <b>agent wallet</b>: a separate wallet with only spending money in it, capped by the limits you set.</li>
        <li>You get a Telegram message for every payment Claude makes or asks for.</li>
      </ul>
    </section>

    <!-- Waiting approvals -->
    <section v-if="ov?.approvals.length" class="card approvals">
      <h2>Waiting for you</h2>
      <ul class="rows">
        <li v-for="a in ov.approvals" :key="a.id">
          <div>
            <b>{{ a.amount_sats.toLocaleString() }} sats</b> to <span class="mono">{{ a.to }}</span>
            <div v-if="a.note" class="small">“{{ a.note }}”</div>
            <div class="small dim">{{ a.reason }}</div>
          </div>
          <NuxtLink class="btn small primary" :to="{ path: '/', query: { ap: a.id } }">Review</NuxtLink>
        </li>
      </ul>
    </section>

    <!-- 1. Keys -->
    <section class="card">
      <h2>1. Keys</h2>
      <p class="small dim">Each key is one connection (for example Claude on claude.ai). Revoke it and that connection stops at once.</p>
      <ul class="rows">
        <li v-for="k in ov?.keys || []" :key="k.id" class="key">
          <div class="grow">
            <b>{{ k.name }}</b>
            <span v-if="k.paused" class="chip warn">paused</span>
            <span v-for="s in k.scopes" :key="s" class="chip">{{ scopeName[s] }}</span>
            <div class="small dim">
              <template v-if="k.scopes.includes('pay')">
                Up to {{ k.max_per_payment_sats.toLocaleString() }} sats a payment, {{ k.max_per_day_sats.toLocaleString() }} a day
                · {{ (k.spent_today_sats || 0).toLocaleString() }} spent in 24h
              </template>
              <template v-else>Can't pay</template>
              · {{ k.last_used_at ? `used ${new Date(k.last_used_at).toLocaleString()}` : "never used" }}
            </div>
          </div>
          <div class="acts">
            <button class="btn small" @click="togglePause(k.id, !k.paused)">{{ k.paused ? "Resume" : "Pause" }}</button>
            <button class="btn small ghost" @click="revoke(k.id)">Revoke</button>
          </div>
        </li>
      </ul>

      <form class="new" @submit.prevent="createKey">
        <input v-model="form.name" maxlength="60" placeholder="Name, e.g. Claude" aria-label="Key name" />
        <label class="check"><input type="checkbox" checked disabled /> See my account, prices and payment requests</label>
        <label class="check"><input v-model="form.request" type="checkbox" /> Ask people to pay me</label>
        <label class="check"><input v-model="form.pay" type="checkbox" /> Pay for things I ask</label>
        <div v-if="form.pay" class="limits">
          <label>Most per payment (sats)<input v-model.number="form.perPayment" type="number" min="0" :max="ov?.ceilings.max_per_payment_sats" /></label>
          <label>Most per day (sats)<input v-model.number="form.perDay" type="number" min="0" :max="ov?.ceilings.max_per_day_sats" /></label>
          <span class="small dim">Above these, or from your main wallet, Claude has to ask you.</span>
        </div>
        <button class="btn primary" :disabled="!form.name.trim() || busy">Create key</button>
        <p v-if="error" class="small err">{{ error }}</p>
      </form>

      <div v-if="newSecret" class="secret">
        <b>Copy your key now. You won't see it again.</b>
        <div class="mono addr">{{ newSecret }}</div>
        <button class="btn small" @click="copy(newSecret, 'key')">{{ copied === "key" ? "Copied ✓" : "Copy key" }}</button>

        <b class="step">On claude.ai or the Claude app</b>
        <ol class="small">
          <li>Settings → Connectors → <b>Add custom connector</b>.</li>
          <li>Name it Satish, and use this URL:
            <div class="mono addr">{{ mcpUrl }}</div>
            <button class="btn small" @click="copy(mcpUrl, 'url')">{{ copied === "url" ? "Copied ✓" : "Copy URL" }}</button>
          </li>
          <li>Click Connect. A Satish page opens: paste the key there.</li>
        </ol>
        <b class="step">In Claude Code</b>
        <pre class="code">{{ claudeCode }}</pre>
        <button class="btn small" @click="copy(claudeCode, 'cc')">{{ copied === "cc" ? "Copied ✓" : "Copy command" }}</button>
      </div>
    </section>

    <!-- 2. Agent wallet -->
    <section class="card">
      <h2>2. Agent wallet</h2>
      <template v-if="!ov?.wallet.available">
        <p class="small dim">The agent wallet isn't switched on for this server. Claude can still ask you to approve payments.</p>
      </template>
      <template v-else-if="!ov.wallet.exists">
        <p class="small dim">
          A separate Lightning wallet for Claude's spending money. Unlike your main wallet, Satish's server holds its keys so
          Claude can pay without your phone: keep only small amounts in it. You can move everything back any time.
        </p>
        <button class="btn primary" :disabled="busy" @click="setupWallet">Set up the agent wallet</button>
      </template>
      <template v-else>
        <div class="balance">
          <span class="big">{{ wallet?.balance_sats?.toLocaleString() ?? "…" }}</span> sats
          <span class="small dim">· holds up to {{ ov.ceilings.max_wallet_sats.toLocaleString() }}</span>
        </div>
        <form class="row" @submit.prevent="topup">
          <input v-model.number="topupAmount" type="number" min="1" placeholder="Amount in sats" aria-label="Top-up amount" />
          <button class="btn small primary" :disabled="!topupAmount || busy">Add from my Lightning</button>
        </form>
        <div class="acts">
          <button class="btn small ghost" :disabled="busy || !wallet?.balance_sats" @click="withdraw">Move it all back to my wallet</button>
          <button v-if="wallet && !wallet.balance_sats" class="btn small ghost" :disabled="busy" @click="removeWallet">Remove the agent wallet</button>
        </div>
        <p v-if="walletMsg" class="small">{{ walletMsg }}</p>
      </template>
    </section>

    <!-- 3. Activity -->
    <section class="card">
      <h2>3. What Claude did</h2>
      <p v-if="!payments.length" class="small dim">Nothing yet.</p>
      <ul class="rows">
        <li v-for="p in payments" :key="p.id">
          <div>
            <b>{{ p.amount_sats.toLocaleString() }} sats</b> to <span class="mono">{{ p.to }}</span>
            <div class="small dim">
              {{ statusName[p.status] }} · {{ p.route === "agent_wallet" ? "agent wallet" : "your approval" }}
              · {{ new Date(p.created_at).toLocaleString() }}<template v-if="p.note"> · “{{ p.note }}”</template>
            </div>
          </div>
        </li>
      </ul>
    </section>
  </div>
</template>

<script setup lang="ts">
import type { AgentOverview, AgentPayment, AgentScope } from "@xp/api-client";

const api = useXpApi();
const router = useRouter();
const config = useRuntimeConfig();
const base = computed(() => {
  const b = String(config.public.apiBase || "");
  return b.startsWith("http") ? b.replace(/\/$/, "") : location.origin;
});
const mcpUrl = computed(() => `${base.value}/api/mcp`);
const claudeCode = computed(
  () => `claude mcp add --transport http satish ${mcpUrl.value} \\\n  --header "Authorization: Bearer ${newSecret.value || "sat_agent_..."}"`,
);

const scopeName: Record<AgentScope, string> = { read: "see", request: "request", pay: "pay" };
const statusName: Record<AgentPayment["status"], string> = {
  sent: "Paid", pending: "Paying", failed: "Failed", awaiting_approval: "Waiting for you",
  approved: "You paid it", declined: "You declined", expired: "Expired",
};

const ov = ref<AgentOverview | null>(null);
const wallet = ref<{ balance_sats?: number } | null>(null);
const payments = ref<AgentPayment[]>([]);
const form = reactive({ name: "Claude", request: true, pay: true, perPayment: 5000, perDay: 20000 });
const newSecret = ref("");
const busy = ref(false);
const error = ref("");
const walletMsg = ref("");
const topupAmount = ref<number | null>(10000);
const copied = ref("");

async function load() {
  try {
    ov.value = await api.agentOverview();
    payments.value = (await api.agentPayments()).data;
    if (ov.value.wallet.exists) wallet.value = await api.agentWallet().catch(() => null);
  } catch {
    /* signed out */
  }
}
onMounted(load);

function msg(e: unknown, fallback: string) {
  return e instanceof Error ? e.message : fallback;
}

async function createKey() {
  busy.value = true;
  error.value = "";
  try {
    const scopes: AgentScope[] = ["read"];
    if (form.request) scopes.push("request");
    if (form.pay) scopes.push("pay");
    const k = await api.agentCreateKey({
      name: form.name.trim(), scopes, max_per_payment_sats: form.perPayment || 0, max_per_day_sats: form.perDay || 0,
    });
    newSecret.value = k.secret;
    await load();
  } catch (e) {
    error.value = msg(e, "Couldn't create the key.");
  } finally {
    busy.value = false;
  }
}
async function togglePause(id: string, paused: boolean) {
  await api.agentUpdateKey(id, { paused });
  await load();
}
async function revoke(id: string) {
  if (!window.confirm("Revoke this key? Claude loses access through it at once.")) return;
  await api.agentRevokeKey(id);
  await load();
}
async function setupWallet() {
  busy.value = true;
  walletMsg.value = "";
  try {
    await api.agentCreateWallet();
    await load();
  } catch (e) {
    walletMsg.value = msg(e, "Couldn't set it up.");
  } finally {
    busy.value = false;
  }
}
async function topup() {
  busy.value = true;
  walletMsg.value = "";
  try {
    const { invoice } = await api.agentTopup(topupAmount.value || undefined);
    // Pay it from the Lightning wallet on this phone, with the normal review.
    await router.push({ path: "/", query: { pay: `lightning:${invoice}` } });
  } catch (e) {
    walletMsg.value = msg(e, "Couldn't make a top-up invoice.");
  } finally {
    busy.value = false;
  }
}
async function withdraw() {
  if (!window.confirm("Move everything in the agent wallet back to your own Lightning wallet?")) return;
  busy.value = true;
  walletMsg.value = "";
  try {
    const r = await api.agentWithdraw();
    walletMsg.value = `Moved ${r.amount_sats.toLocaleString()} sats to your wallet (fee ${r.fee_sats.toLocaleString()}).`;
    await load();
  } catch (e) {
    walletMsg.value = msg(e, "Couldn't move it.");
  } finally {
    busy.value = false;
  }
}
async function removeWallet() {
  if (!window.confirm("Remove the empty agent wallet? Claude will need your approval for every payment.")) return;
  try {
    await api.agentRemoveWallet();
    wallet.value = null;
    await load();
  } catch (e) {
    walletMsg.value = msg(e, "Couldn't remove it.");
  }
}
async function copy(text: string, what: string) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    /* ignore */
  }
  copied.value = what;
  setTimeout(() => (copied.value = ""), 2000);
}
</script>

<style scoped>
.how ul { margin: 6px 0 0; padding-left: 18px; }
.how li { margin: 4px 0; }
.approvals { border-color: var(--orange); }
.rows { list-style: none; padding: 0; margin: 8px 0; }
.rows li { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 8px 0; border-bottom: 1px solid var(--border); }
.key { flex-wrap: wrap; }
.grow { flex: 1; min-width: 180px; }
.acts { display: flex; gap: 6px; }
.new { display: flex; flex-direction: column; gap: 8px; margin-top: 10px; }
.new > input, .limits input, .row input { padding: 8px 10px; border-radius: 10px; border: 1px solid var(--border); background: var(--bg); color: var(--text); }
.check { display: flex; gap: 8px; align-items: center; font-size: 14px; }
.limits { display: flex; flex-wrap: wrap; gap: 8px; align-items: end; }
.limits label { display: flex; flex-direction: column; font-size: 12px; gap: 4px; flex: 1; min-width: 130px; }
.row { display: flex; gap: 6px; flex-wrap: wrap; margin: 10px 0; }
.row input { flex: 1; min-width: 120px; }
.secret { display: flex; flex-direction: column; gap: 6px; padding: 10px; border: 1px dashed var(--orange); border-radius: 10px; margin-top: 10px; }
.secret ol { margin: 0; padding-left: 18px; }
.secret li { margin: 4px 0; }
.step { margin-top: 8px; }
.addr { word-break: break-all; font-size: 13px; }
.mono { font-family: ui-monospace, monospace; }
.code { background: var(--bg); border: 1px solid var(--border); border-radius: 10px; padding: 10px; font-size: 12px; overflow-x: auto; white-space: pre; margin: 0; }
.chip { font-size: 11px; padding: 1px 8px; border-radius: 999px; border: 1px solid var(--border); margin-left: 4px; }
.chip.warn { border-color: var(--orange); color: var(--orange); }
.balance { margin: 6px 0; }
.big { font-size: 28px; font-weight: 700; }
.err { color: var(--red); }
</style>
