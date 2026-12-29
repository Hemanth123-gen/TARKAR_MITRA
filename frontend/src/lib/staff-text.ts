"use client";
// Staff screens (officer, supervisor, admin) show ONE language at a time, chosen in the sidebar.
// Each text is written in English in the code and looked up here: x("Dashboard") -> "डॅशबोर्ड" in Marathi.
// A text that is not in the list stays English (never blank). Default: English. The choice is a preference,
// not personal data, so it is kept in localStorage (separate from the citizen's language).
// REVIEW: Marathi and Hindi need a native-speaker check, same as lib/i18n.ts.
import { useCallback, useEffect, useSyncExternalStore } from "react";
import PAGES from "@/lib/staff-text-pages";

export type StaffLang = "en" | "mr" | "hi";
export const STAFF_LANGS: { code: StaffLang; label: string }[] = [
  { code: "en", label: "English" }, { code: "mr", label: "मराठी" }, { code: "hi", label: "हिंदी" },
];
const KEY = "tm_staff_lang";
const listeners = new Set<() => void>();

/** [Marathi, Hindi] for each English text. */
const SHELL: Record<string, [string, string]> = {
  // sidebar and top bar
  "Dashboard": ["डॅशबोर्ड", "डैशबोर्ड"],
  "Sensitive queue": ["संवेदनशील तक्रारी", "संवेदनशील शिकायतें"],
  "Visit plan": ["भेटीची योजना", "दौरे की योजना"],
  "Complaints": ["तक्रारी", "शिकायतें"],
  "Assignments": ["सोपवलेली कामे", "सौंपे गए काम"],
  "Duplicates": ["दुहेरी तक्रारी", "दोहरी शिकायतें"],
  "SLA alerts": ["मुदत सूचना", "समय-सीमा सूचनाएँ"],
  "Disputes": ["आक्षेप", "आपत्तियाँ"],
  "Categories": ["प्रकार", "श्रेणियाँ"],
  "Departments": ["विभाग", "विभाग"],
  "Policies": ["धोरणे", "नीतियाँ"],
  "Feature flags & demo": ["सुविधा व डेमो", "सुविधाएँ व डेमो"],
  "Trust & Scale Centre": ["विश्वास व क्षमता केंद्र", "भरोसा व क्षमता केंद्र"],
  "Status page": ["सेवा स्थिती", "सेवा स्थिति"],
  "Sign out": ["बाहेर पडा", "साइन आउट"],
  "Staff sign in": ["कर्मचारी लॉगिन", "कर्मचारी लॉगिन"],
  "Open menu": ["मेनू उघडा", "मेनू खोलें"],
  "Close menu": ["मेनू बंद करा", "मेनू बंद करें"],
  "Menu": ["मेनू", "मेनू"],
  "Language": ["भाषा", "भाषा"],
  "Main menu": ["मुख्य मेनू", "मुख्य मेनू"],
  "Work": ["काम", "काम"],
  "Administration": ["प्रशासन", "प्रशासन"],
  "System": ["प्रणाली", "प्रणाली"],
  "Officer workspace": ["अधिकारी कक्ष", "अधिकारी कक्ष"],
  "District admin": ["जिल्हा प्रशासन", "ज़िला प्रशासन"],
  "Staff": ["कर्मचारी", "कर्मचारी"],
  "Officer": ["अधिकारी", "अधिकारी"],
  "Sensitive-case officer": ["संवेदनशील प्रकरण अधिकारी", "संवेदनशील मामलों के अधिकारी"],
  "Supervisor": ["पर्यवेक्षक", "पर्यवेक्षक"],
  "Administrator": ["प्रशासक", "प्रशासक"],
  "AI system": ["AI प्रणाली", "AI प्रणाली"],
  "Skip to main content": ["मुख्य मजकुराकडे जा", "मुख्य सामग्री पर जाएँ"],
  "Checking your session…": ["तुमचे सत्र तपासत आहोत…", "आपका सत्र जाँचा जा रहा है…"],
  "Redirecting to sign in…": ["लॉगिनकडे नेत आहोत…", "लॉगिन पर ले जा रहे हैं…"],
  "Not available for your role": ["तुमच्या भूमिकेसाठी उपलब्ध नाही", "आपकी भूमिका के लिए उपलब्ध नहीं"],
  "This page is for:": ["हे पान यांच्यासाठी आहे:", "यह पेज इनके लिए है:"],
  "Go to dashboard": ["डॅशबोर्डवर जा", "डैशबोर्ड पर जाएँ"],
  "Nanded District Grievance Cell": ["नांदेड जिल्हा तक्रार निवारण कक्ष", "नांदेड ज़िला शिकायत निवारण प्रकोष्ठ"],

  // sign-in pages
  "Officer sign in": ["अधिकारी लॉगिन", "अधिकारी लॉगिन"],
  "Administrator sign in": ["प्रशासक लॉगिन", "प्रशासक लॉगिन"],
  "Sign in with your staff account": ["तुमच्या कर्मचारी खात्याने लॉगिन करा", "अपने कर्मचारी खाते से लॉगिन करें"],
  "Enter your 2-step code": ["तुमचा 2-स्तरीय कोड टाका", "अपना 2-चरण कोड डालें"],
  "Username": ["युजरनेम", "यूज़रनेम"],
  "Password": ["पासवर्ड", "पासवर्ड"],
  "Sign in": ["लॉगिन करा", "लॉगिन करें"],
  "Please wait…": ["कृपया थांबा…", "कृपया रुकें…"],
  "Verify code": ["कोड तपासा", "कोड जाँचें"],
  "Start again": ["पुन्हा सुरू करा", "फिर से शुरू करें"],
  "Enter your username and password.": ["तुमचे युजरनेम आणि पासवर्ड टाका.", "अपना यूज़रनेम और पासवर्ड डालें।"],
  "Enter the 6-digit code from your authenticator app.": ["ऑथेंटिकेटर ॲपमधील 6 अंकी कोड टाका.", "ऑथेंटिकेटर ऐप से 6 अंकों का कोड डालें।"],
  "6-digit code from your authenticator app": ["ऑथेंटिकेटर ॲपमधील 6 अंकी कोड", "ऑथेंटिकेटर ऐप से 6 अंकों का कोड"],
  "First sign-in: set up 2-step login.": ["पहिले लॉगिन: 2-स्तरीय लॉगिन सुरू करा.", "पहला लॉगिन: 2-चरण लॉगिन चालू करें।"],
  "Add this key to your authenticator app:": ["ही की तुमच्या ऑथेंटिकेटर ॲपमध्ये जोडा:", "यह की अपने ऑथेंटिकेटर ऐप में जोड़ें:"],
  "Serve the people of Nanded district.": ["नांदेड जिल्ह्यातील जनतेची सेवा.", "नांदेड ज़िले की जनता की सेवा।"],
  "Work for the whole district.": ["संपूर्ण जिल्ह्यासाठी काम.", "पूरे ज़िले के लिए काम।"],
  "Rules of service": ["सेवेचे नियम", "सेवा के नियम"],
  "Inspired by the orders and the rule of Chhatrapati Shivaji Maharaj. Summarised in our own words.": [
    "छत्रपती शिवाजी महाराजांच्या आज्ञा आणि राज्यकारभारातून प्रेरित. आमच्या शब्दांत सारांश.",
    "छत्रपति शिवाजी महाराज के आदेशों और शासन से प्रेरित। हमारे शब्दों में सार।"],
  "The farmer and the citizen come first": ["शेतकरी आणि नागरिक प्रथम", "किसान और नागरिक सबसे पहले"],
  "Do not take even a blade of grass from the people without paying. Their work and their property are protected.": [
    "जनतेच्या गवताच्या काडीलाही मोबदल्याशिवाय हात लावू नका. त्यांचे श्रम आणि मालमत्ता सुरक्षित ठेवा.",
    "जनता से बिना कीमत दिए घास का एक तिनका भी न लें। उनकी मेहनत और संपत्ति सुरक्षित रखें।"],
  "Every woman is respected and protected": ["प्रत्येक स्त्रीचा सन्मान आणि रक्षण", "हर महिला का सम्मान और सुरक्षा"],
  "A complaint about a woman's safety is handled first, in confidence, whoever the accused is.": [
    "स्त्रीच्या सुरक्षेची तक्रार आरोपी कोणीही असो, गोपनीयपणे सर्वप्रथम हाताळली जाते.",
    "महिला की सुरक्षा की शिकायत, आरोपी कोई भी हो, गोपनीय रूप से सबसे पहले देखी जाती है।"],
  "The same justice for the powerful and the poor": ["बलवान आणि गरीब यांना एकच न्याय", "ताकतवर और गरीब के लिए एक ही न्याय"],
  "Rank, money or influence never changes how a complaint is decided.": [
    "पद, पैसा किंवा वशिला तक्रारीचा निर्णय बदलत नाही.",
    "पद, पैसा या पहुँच से शिकायत का फ़ैसला नहीं बदलता।"],
  "Public money is a trust": ["सार्वजनिक पैसा ही ठेव आहे", "सरकारी पैसा एक अमानत है"],
  "No bribe, no favour, no waste. Officers serve for their salary, not for gifts.": [
    "लाच नाही, मर्जी नाही, उधळपट्टी नाही. अधिकारी पगारासाठी सेवा करतात, भेटींसाठी नाही.",
    "न रिश्वत, न पक्षपात, न बर्बादी। अधिकारी वेतन के लिए सेवा करते हैं, उपहारों के लिए नहीं।"],
  "Act in time, keep the record true": ["वेळेत कृती, खरी नोंद", "समय पर काम, सच्चा रिकॉर्ड"],
  "Answer within the time limit and write down every step honestly.": [
    "मुदतीत उत्तर द्या आणि प्रत्येक पाऊल प्रामाणिकपणे नोंदवा.",
    "समय-सीमा में जवाब दें और हर कदम ईमानदारी से लिखें।"],
  "Pictures": ["छायाचित्रे", "चित्र"],
  "Not available for your role, or not found.": ["तुमच्या भूमिकेसाठी उपलब्ध नाही, किंवा सापडले नाही.", "आपकी भूमिका के लिए उपलब्ध नहीं, या नहीं मिला।"],
  "The server decides what each role may see (OPA policy).": ["प्रत्येक भूमिकेला काय दिसावे हे सर्व्हर ठरवतो (OPA धोरण).", "हर भूमिका क्या देख सकती है, यह सर्वर तय करता है (OPA नीति)।"],
  "Try again": ["पुन्हा प्रयत्न करा", "फिर से कोशिश करें"],
};

const DICT: Record<string, [string, string]> = { ...SHELL, ...PAGES };

function read(): StaffLang {
  try {
    const v = window.localStorage.getItem(KEY);
    if (v === "en" || v === "mr" || v === "hi") return v;
  } catch {
    /* storage blocked */
  }
  return "en";
}

function subscribe(l: () => void) {
  listeners.add(l);
  const onStorage = (e: StorageEvent) => { if (e.key === KEY) l(); };
  window.addEventListener("storage", onStorage);
  return () => { listeners.delete(l); window.removeEventListener("storage", onStorage); };
}

export function setStaffLang(lang: StaffLang) {
  try {
    window.localStorage.setItem(KEY, lang);
  } catch {
    /* storage blocked: still switch for this page */
  }
  listeners.forEach((l) => l());
}

/** Translate one English staff text (falls back to English). {n}-style holes are filled from `vars`. */
export function staffText(lang: StaffLang, en: string, vars?: Record<string, string | number>): string {
  let out = lang === "en" ? en : DICT[en]?.[lang === "mr" ? 0 : 1] ?? en;
  if (vars) for (const [k, v] of Object.entries(vars)) out = out.split(`{${k}}`).join(String(v));
  return out;
}

export type X = (en: string, vars?: Record<string, string | number>) => string;

export function useStaffText(): { lang: StaffLang; setLang: (l: StaffLang) => void; x: X } {
  const lang = useSyncExternalStore(subscribe, read, () => "en" as StaffLang);
  useEffect(() => { document.documentElement.lang = lang; }, [lang]);
  const setLang = useCallback((l: StaffLang) => setStaffLang(l), []);
  const x = useCallback<X>((en, vars) => staffText(lang, en, vars), [lang]);
  return { lang, setLang, x };
}
