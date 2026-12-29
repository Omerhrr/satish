/**
 * Satish in your language. A small built-in translator (no extra library):
 * t("key") returns the text in the chosen language, falling back to English.
 *
 * Nigerian languages first (Hausa, Yoruba, Igbo, Pidgin), then widely used
 * African and world languages. Translations of the main screens; anything
 * not yet translated shows in English. Native speakers should review these.
 */

export const LANGUAGES = [
  { code: "en", name: "English" },
  { code: "pcm", name: "Naijá (Pidgin)" },
  { code: "ha", name: "Hausa" },
  { code: "yo", name: "Yorùbá" },
  { code: "ig", name: "Igbo" },
  { code: "fr", name: "Français" },
  { code: "ar", name: "العربية", rtl: true },
  { code: "sw", name: "Kiswahili" },
  { code: "pt", name: "Português" },
  { code: "es", name: "Español" },
  { code: "am", name: "አማርኛ" },
  { code: "zu", name: "isiZulu" },
] as const;

export type Lang = (typeof LANGUAGES)[number]["code"];

type Dict = Record<string, string>;

const en: Dict = {
  "nav.wallet": "Wallet",
  "tab.home": "Home",
  "tab.history": "History",
  "tab.activity": "Activity",
  "tab.contacts": "Address book",
  "tab.settings": "Settings",
  
  
  "w.savings": "Bitcoin savings",
  "w.savingsTest": "Bitcoin savings (test)",
  "w.show": "Show",
  "w.hide": "Hide",
  "w.hidden": "Balance hidden",
  "w.receive": "Receive",
  "w.send": "Send",
  "w.buy": "Buy bitcoin",
  "w.request": "Request",
  "w.updating": "Updating…",
  "w.tapRefresh": "Tap to refresh",
  "w.recent": "Recent",
  "w.seeAll": "See all",
  "w.nothingYet": "Nothing yet. Tap Receive to get your address, or share your username.",
  "w.received": "Received",
  "w.sent": "Sent",
  "w.waiting": "Waiting to confirm",
  "set.language": "Language and money",
  "set.languageRow": "Language",
  "set.currencyRow": "Show amounts in",
  
  
  
  
  
  
  
  
  "amt.yourMoney": "sats or your money",
};

const T: Record<Lang, Dict> = {
  en,
  pcm: {
    "nav.wallet": "Wallet", "tab.home": "Home", "tab.history": "Wetin don happen", "tab.activity": "Activity",
    "tab.contacts": "Contacts", "tab.settings": "Settings", 
    "w.savings": "Your bitcoin", "w.savingsTest": "Your bitcoin (test)", "w.show": "Show am", "w.hide": "Hide am", "w.hidden": "Balance dey hide",
    "w.receive": "Collect", "w.send": "Send", "w.buy": "Buy bitcoin", "w.request": "Ask for money", "w.updating": "E dey update…",
    "w.tapRefresh": "Touch am to refresh", "w.recent": "Latest", "w.seeAll": "See everything",
    "w.nothingYet": "Nothing never land. Touch Collect to see your address, or share your username.",
    "w.received": "Collect", "w.sent": "Send", "w.waiting": "E dey wait to confirm",
    "set.language": "Language and money", "set.languageRow": "Language", "set.currencyRow": "Show money for",
    
    
    "amt.yourMoney": "sats or naira/dollar",
  },
  ha: {
    "nav.wallet": "Walat", "tab.home": "Gida", "tab.history": "Tarihi", "tab.activity": "Ayyuka",
    "tab.contacts": "Lambobin sadarwa", "tab.settings": "Saituna", 
    "w.savings": "Ajiyar bitcoin", "w.savingsTest": "Ajiyar bitcoin (gwaji)", "w.show": "Nuna", "w.hide": "Ɓoye", "w.hidden": "An ɓoye ma'auni",
    "w.receive": "Karɓa", "w.send": "Aika", "w.buy": "Sayi bitcoin", "w.request": "Nemi kuɗi", "w.updating": "Ana sabuntawa…",
    "w.tapRefresh": "Taɓa don sabuntawa", "w.recent": "Na baya-bayan nan", "w.seeAll": "Duba duka",
    "w.nothingYet": "Babu komai tukuna. Taɓa Karɓa don samun adireshinka, ko raba sunan mai amfani.",
    "w.received": "An karɓa", "w.sent": "An aika", "w.waiting": "Ana jiran tabbatarwa",
    "set.language": "Harshe da kuɗi", "set.languageRow": "Harshe", "set.currencyRow": "Nuna kuɗi a",
    
    
    "amt.yourMoney": "sats ko kuɗinka",
  },
  yo: {
    "nav.wallet": "Àpò owó", "tab.home": "Ilé", "tab.history": "Ìtàn", "tab.activity": "Ìṣe",
    "tab.contacts": "Àwọn olùbásọ̀rọ̀", "tab.settings": "Ètò", 
    "w.savings": "Ìfowópamọ́ bitcoin", "w.savingsTest": "Ìfowópamọ́ bitcoin (ìdánwò)", "w.show": "Fihàn", "w.hide": "Fi pamọ́", "w.hidden": "A ti fi iye owó pamọ́",
    "w.receive": "Gbà", "w.send": "Fi ránṣẹ́", "w.buy": "Ra bitcoin", "w.request": "Béèrè owó", "w.updating": "Ń ṣe àtúnṣe…",
    "w.tapRefresh": "Tẹ̀ láti tún un ṣe", "w.recent": "Àìpẹ́", "w.seeAll": "Wo gbogbo rẹ̀",
    "w.nothingYet": "Kò sí nǹkan kan síbẹ̀. Tẹ Gbà láti rí àdírẹ́sì rẹ, tàbí pín orúkọ rẹ.",
    "w.received": "Ó dé", "w.sent": "A fi ránṣẹ́", "w.waiting": "Ń dúró de ìjẹ́rìísí",
    "set.language": "Èdè àti owó", "set.languageRow": "Èdè", "set.currencyRow": "Fi owó hàn ní",
    
    
    "amt.yourMoney": "sats tàbí owó rẹ",
  },
  ig: {
    "nav.wallet": "Obere akpa ego", "tab.home": "Ụlọ", "tab.history": "Akụkọ", "tab.activity": "Ọrụ",
    "tab.contacts": "Ndị kọntaktị", "tab.settings": "Ntọala", 
    "w.savings": "Nchekwa bitcoin", "w.savingsTest": "Nchekwa bitcoin (nnwale)", "w.show": "Gosi", "w.hide": "Zoo", "w.hidden": "Ezoro ego dị",
    "w.receive": "Nata", "w.send": "Zipu", "w.buy": "Zụta bitcoin", "w.request": "Rịọ ego", "w.updating": "Na-emelite…",
    "w.tapRefresh": "Pịa ka ọ mee ọhụrụ", "w.recent": "Nke ọhụrụ", "w.seeAll": "Hụ ha niile",
    "w.nothingYet": "Ọ dịbeghị ihe ọ bụla. Pịa Nata ka ị hụ adreesị gị, ma ọ bụ kesaa aha gị.",
    "w.received": "Natara", "w.sent": "Zipụrụ", "w.waiting": "Na-eche nkwenye",
    "set.language": "Asụsụ na ego", "set.languageRow": "Asụsụ", "set.currencyRow": "Gosi ego na",
    
    
    "amt.yourMoney": "sats ma ọ bụ ego gị",
  },
  fr: {
    "nav.wallet": "Portefeuille", "tab.home": "Accueil", "tab.history": "Historique", "tab.activity": "Activité",
    "tab.contacts": "Carnet d'adresses", "tab.settings": "Réglages", 
    "w.savings": "Épargne bitcoin", "w.savingsTest": "Épargne bitcoin (test)", "w.show": "Afficher", "w.hide": "Masquer", "w.hidden": "Solde masqué",
    "w.receive": "Recevoir", "w.send": "Envoyer", "w.buy": "Acheter du bitcoin", "w.request": "Demander", "w.updating": "Mise à jour…",
    "w.tapRefresh": "Touchez pour actualiser", "w.recent": "Récent", "w.seeAll": "Tout voir",
    "w.nothingYet": "Rien pour l'instant. Touchez Recevoir pour obtenir votre adresse, ou partagez votre nom d'utilisateur.",
    "w.received": "Reçu", "w.sent": "Envoyé", "w.waiting": "En attente de confirmation",
    "set.language": "Langue et devise", "set.languageRow": "Langue", "set.currencyRow": "Afficher les montants en",
    
    
    "amt.yourMoney": "sats ou votre monnaie",
  },
  ar: {
    "nav.wallet": "المحفظة", "tab.home": "الرئيسية", "tab.history": "السجل", "tab.activity": "النشاط",
    "tab.contacts": "جهات الاتصال", "tab.settings": "الإعدادات", 
    "w.savings": "مدخرات البيتكوين", "w.savingsTest": "مدخرات البيتكوين (تجريبي)", "w.show": "إظهار", "w.hide": "إخفاء", "w.hidden": "الرصيد مخفي",
    "w.receive": "استلام", "w.send": "إرسال", "w.buy": "شراء بيتكوين", "w.request": "طلب", "w.updating": "جارٍ التحديث…",
    "w.tapRefresh": "اضغط للتحديث", "w.recent": "الأحدث", "w.seeAll": "عرض الكل",
    "w.nothingYet": "لا شيء بعد. اضغط استلام للحصول على عنوانك أو شارك اسم المستخدم.",
    "w.received": "مستلم", "w.sent": "مرسل", "w.waiting": "بانتظار التأكيد",
    "set.language": "اللغة والعملة", "set.languageRow": "اللغة", "set.currencyRow": "عرض المبالغ بـ",
    
    
    "amt.yourMoney": "ساتوشي أو عملتك",
  },
  sw: {
    "nav.wallet": "Pochi", "tab.home": "Nyumbani", "tab.history": "Historia", "tab.activity": "Shughuli",
    "tab.contacts": "Anwani", "tab.settings": "Mipangilio", 
    "w.savings": "Akiba ya bitcoin", "w.savingsTest": "Akiba ya bitcoin (majaribio)", "w.show": "Onyesha", "w.hide": "Ficha", "w.hidden": "Salio limefichwa",
    "w.receive": "Pokea", "w.send": "Tuma", "w.buy": "Nunua bitcoin", "w.request": "Omba", "w.updating": "Inasasisha…",
    "w.tapRefresh": "Gusa kusasisha", "w.recent": "Za karibuni", "w.seeAll": "Ona zote",
    "w.nothingYet": "Bado hakuna kitu. Gusa Pokea kupata anwani yako, au shiriki jina lako la mtumiaji.",
    "w.received": "Imepokelewa", "w.sent": "Imetumwa", "w.waiting": "Inasubiri uthibitisho",
    "set.language": "Lugha na pesa", "set.languageRow": "Lugha", "set.currencyRow": "Onyesha kiasi kwa",
    
    
    "amt.yourMoney": "sats au pesa yako",
  },
  pt: {
    "nav.wallet": "Carteira", "tab.home": "Início", "tab.history": "Histórico", "tab.activity": "Atividade",
    "tab.contacts": "Contatos", "tab.settings": "Definições", 
    "w.savings": "Poupança em bitcoin", "w.savingsTest": "Poupança em bitcoin (teste)", "w.show": "Mostrar", "w.hide": "Ocultar", "w.hidden": "Saldo oculto",
    "w.receive": "Receber", "w.send": "Enviar", "w.buy": "Comprar bitcoin", "w.request": "Pedir", "w.updating": "A atualizar…",
    "w.tapRefresh": "Toque para atualizar", "w.recent": "Recentes", "w.seeAll": "Ver tudo",
    "w.nothingYet": "Ainda nada. Toque em Receber para obter o seu endereço ou partilhe o seu nome de utilizador.",
    "w.received": "Recebido", "w.sent": "Enviado", "w.waiting": "A aguardar confirmação",
    "set.language": "Idioma e moeda", "set.languageRow": "Idioma", "set.currencyRow": "Mostrar valores em",
    
    
    "amt.yourMoney": "sats ou a sua moeda",
  },
  es: {
    "nav.wallet": "Billetera", "tab.home": "Inicio", "tab.history": "Historial", "tab.activity": "Actividad",
    "tab.contacts": "Contactos", "tab.settings": "Ajustes", 
    "w.savings": "Ahorro en bitcoin", "w.savingsTest": "Ahorro en bitcoin (prueba)", "w.show": "Mostrar", "w.hide": "Ocultar", "w.hidden": "Saldo oculto",
    "w.receive": "Recibir", "w.send": "Enviar", "w.buy": "Comprar bitcoin", "w.request": "Cobrar", "w.updating": "Actualizando…",
    "w.tapRefresh": "Toca para actualizar", "w.recent": "Reciente", "w.seeAll": "Ver todo",
    "w.nothingYet": "Nada todavía. Toca Recibir para ver tu dirección o comparte tu nombre de usuario.",
    "w.received": "Recibido", "w.sent": "Enviado", "w.waiting": "Esperando confirmación",
    "set.language": "Idioma y moneda", "set.languageRow": "Idioma", "set.currencyRow": "Mostrar importes en",
    
    
    "amt.yourMoney": "sats o tu moneda",
  },
  am: {
    "nav.wallet": "ቦርሳ", "tab.home": "መነሻ", "tab.history": "ታሪክ", "tab.settings": "ቅንብሮች", 
    "w.receive": "ተቀበል", "w.send": "ላክ", "w.buy": "ቢትኮይን ግዛ", "w.request": "ጠይቅ", "w.recent": "የቅርብ ጊዜ",
    "set.language": "ቋንቋ እና ገንዘብ", "set.languageRow": "ቋንቋ", "set.currencyRow": "መጠን አሳይ በ",
  },
  zu: {
    "nav.wallet": "Isikhwama", "tab.home": "Ekhaya", "tab.history": "Umlando", "tab.settings": "Izilungiselelo", 
    "w.receive": "Thola", "w.send": "Thumela", "w.buy": "Thenga i-bitcoin", "w.request": "Cela", "w.recent": "Okwakamuva",
    "set.language": "Ulimi nemali", "set.languageRow": "Ulimi", "set.currencyRow": "Bonisa amanani ku-",
  },
};

const LANG_KEY = "satish_lang";

function detect(): Lang {
  try {
    const saved = localStorage.getItem(LANG_KEY) as Lang | null;
    if (saved && saved in T) return saved;
  } catch {
    /* ignore */
  }
  const tg = (globalThis as any).Telegram?.WebApp?.initDataUnsafe?.user?.language_code as string | undefined;
  for (const raw of [tg, ...(navigator.languages || [navigator.language])]) {
    const base = String(raw || "").toLowerCase().split("-")[0] as Lang;
    if (base && base in T) return base;
  }
  return "en";
}

const lang = ref<Lang>(typeof window !== "undefined" ? detect() : "en");

function applyDir(l: Lang) {
  if (typeof document === "undefined") return;
  const meta = LANGUAGES.find((x) => x.code === l);
  document.documentElement.lang = l;
  document.documentElement.dir = meta && "rtl" in meta && meta.rtl ? "rtl" : "ltr";
}
if (typeof window !== "undefined") applyDir(lang.value);

export function useI18n() {
  function t(key: string, vars?: Record<string, string | number>): string {
    let s = T[lang.value]?.[key] ?? en[key] ?? key;
    if (vars) for (const [k, v] of Object.entries(vars)) s = s.replace(`{${k}}`, String(v));
    return s;
  }
  function setLang(l: Lang) {
    lang.value = l;
    applyDir(l);
    try {
      localStorage.setItem(LANG_KEY, l);
    } catch {
      /* ignore */
    }
  }
  return { t, lang, setLang, LANGUAGES };
}
