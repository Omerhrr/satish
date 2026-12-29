<template>
  <div class="page-wrap">
    <nav v-if="wallet.state.stored" class="tabbar" aria-label="Wallet">
      <NuxtLink v-for="t in walletTabs" :key="t.key" :to="t.key === 'home' ? '/' : { path: '/', query: { s: t.key } }" :class="{ on: walletOn(t.key) }">
        {{ tr(t.label) }}
      </NuxtLink>
    </nav>

    <main class="page">
      <slot />
    </main>
  </div>
</template>

<script setup lang="ts">
useTelegram();
const { t: tr } = useI18n();
const route = useRoute();
const wallet = useWallet();

const walletTabs = [
  { key: "home", label: "tab.home" },
  { key: "history", label: "tab.history" },
  { key: "activity", label: "tab.activity" },
  { key: "contacts", label: "tab.contacts" },
  { key: "settings", label: "tab.settings" },
];

function walletOn(key: string) {
  if (route.path === "/settings" || route.path === "/recovery" || route.path === "/developers" || route.path === "/agents") return key === "settings";
  if (route.path !== "/") return false;
  return ((route.query.s as string) || "home") === key;
}
</script>
