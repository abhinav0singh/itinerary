/** Plain-language copy in English and Hindi. Keep Hindi simple and spoken, not formal. */
export type Lang = "en" | "hi";

export const DICT = {
  "transfer.title": { en: "Time to change at {station}", hi: "{station} पर ट्रेन बदलने का समय" },
  "transfer.planned": { en: "planned", hi: "तय समय" },
  "transfer.needed": { en: "needed", hi: "ज़रूरी" },
  "transfer.left": { en: "likely left (both trains)", hi: "संभावित बचा समय (दोनों ट्रेनें)" },
  "transfer.none": { en: "no estimate", hi: "अनुमान नहीं" },
  "unit.min": { en: "min", hi: "मिनट" },
  "nav.replay": { en: "Replay", hi: "रीप्ले" },
  "nav.results": { en: "Results", hi: "नतीजे" },
  "nav.business": { en: "For business", hi: "बिज़नेस के लिए" },
  "nav.myJourneys": { en: "My journeys", hi: "मेरी यात्राएँ" },
  "nav.plan": { en: "Plan", hi: "योजना" },
  "nav.biz": { en: "Business", hi: "बिज़नेस" },
  "nav.journey": { en: "Journey", hi: "यात्रा" },
  "nav.compare": { en: "Compare", hi: "तुलना" },
  "nav.monitor": { en: "Monitor", hi: "निगरानी" },
  "nav.planLong": { en: "Journey Planner", hi: "यात्रा योजना" },
  "nav.journeyLong": { en: "Journey Intelligence", hi: "आपकी यात्रा" },
  "nav.compareLong": { en: "Compare Alternatives", hi: "दूसरी ट्रेनें" },
  "nav.monitorLong": { en: "My Journeys", hi: "मेरी यात्राएँ" },
  "nav.replayLong": { en: "Replay Lab", hi: "रीप्ले लैब" },
  "nav.resultsLong": { en: "Model Intelligence", hi: "मॉडल इंटेलिजेंस" },
  "nav.businessLong": { en: "For Business", hi: "बिज़नेस के लिए" },

  "hero.kicker": { en: "Delhi – Kanpur – Varanasi · winter trains", hi: "दिल्ली – कानपुर – वाराणसी · सर्दियों की ट्रेनें" },
  "hero.title1": { en: "See beyond", hi: "कोहरे के" },
  "hero.title2": { en: "the fog.", hi: "पार देखें।" },
  "hero.sub": { en: "Changing trains on a foggy night? Know if your second train will still be there.", hi: "कोहरे की रात में ट्रेन बदलनी है? पहले से जानिए कि दूसरी ट्रेन मिलेगी या नहीं।" },

  "search.aria": { en: "Check a connection", hi: "कनेक्शन जाँचें" },
  "search.from": { en: "From", hi: "कहाँ से" },
  "search.change": { en: "Change at", hi: "कहाँ बदलेंगे" },
  "search.to": { en: "To", hi: "कहाँ तक" },
  "search.date": { en: "Date", hi: "तारीख" },
  "search.swap": { en: "Swap from and to", hi: "से और तक बदलें" },
  "search.go": { en: "Check my connection", hi: "मेरा कनेक्शन जाँचें" },

  "ben.1h": { en: "Will it hold?", hi: "क्या ट्रेन मिलेगी?" },
  "ben.1t": { en: "A clear answer for your change.", hi: "आपके कनेक्शन का साफ़ जवाब।" },
  "ben.2h": { en: "What instead?", hi: "नहीं तो क्या?" },
  "ben.2t": { en: "The next trains that still work.", hi: "अगली ट्रेनें जो अब भी मिल सकती हैं।" },
  "ben.3h": { en: "Tell me if it changes", hi: "बदले तो बताओ" },
  "ben.3t": { en: "One email, only when it matters.", hi: "सिर्फ़ ज़रूरत पर एक ईमेल।" },
  "ben.4h": { en: "No account", hi: "कोई अकाउंट नहीं" },
  "ben.4t": { en: "Free. Nothing to sign up for.", hi: "मुफ़्त। कोई साइन-अप नहीं।" },

  "how.title1": { en: "Fog eats your", hi: "कोहरा खा जाता है" },
  "how.title2": { en: "time to change.", hi: "ट्रेन बदलने का समय।" },
  "how.sub": { en: "We watch the first train and the fog, and tell you early if the change is slipping away.", hi: "हम पहली ट्रेन और कोहरे पर नज़र रखते हैं, और कनेक्शन छूटने लगे तो पहले ही बता देते हैं।" },

  "demo.timeAt": { en: "Time to change at Kanpur", hi: "कानपुर में ट्रेन बदलने का समय" },
  "demo.onTime": { en: "First train on time", hi: "पहली ट्रेन समय पर" },
  "demo.late": { en: "First train {n} min late in fog", hi: "कोहरे में पहली ट्रेन {n} मिनट लेट" },
  "demo.leg1": { en: "Delhi → Kanpur", hi: "दिल्ली → कानपुर" },
  "demo.leg2": { en: "Kanpur → Varanasi", hi: "कानपुर → वाराणसी" },
  "demo.next": { en: "Next train", hi: "अगली ट्रेन" },
  "demo.caption": { en: "Illustration.", hi: "सिर्फ़ उदाहरण।" },
  "st.holds": { en: "Holds", hi: "मिल जाएगी" },
  "st.risk": { en: "At risk", hi: "ख़तरा है" },
  "st.tight": { en: "Too tight", hi: "बहुत कम समय" },
  "st.missed": { en: "Missed", hi: "छूट गई" },

  "replay.title": { en: "Relive a fog night from last winter.", hi: "पिछली सर्दी की एक कोहरे वाली रात फिर से देखें।" },
  "replay.sub": { en: "Play back a real journey minute by minute and see when Fog Mode would have warned you.", hi: "एक असली यात्रा को मिनट-दर-मिनट चलाइए और देखिए Fog Mode आपको कब चेताता।" },
  "replay.cta": { en: "Open the replay", hi: "रीप्ले खोलें" },

  "aws.built": { en: "Built on AWS", hi: "AWS पर बना" },
  "aws.how": { en: "How well it works →", hi: "यह कितना सही है →" },
  "foot.disclaimer": { en: "Not an Indian Railways service. Always check station announcements.", hi: "यह भारतीय रेल की सेवा नहीं है। स्टेशन की घोषणाएँ ज़रूर सुनें।" },
  "foot.art": { en: "Art inspired by Friedrich and Hokusai.", hi: "चित्र फ्रेडरिक और होकुसाई से प्रेरित।" },

  "line.timeAt": { en: "Time to change at {s}", hi: "{s} में ट्रेन बदलने का समय" },
  "line.need": { en: "you need {n}", hi: "ज़रूरी {n}" },
  "line.min": { en: "min", hi: "मिनट" },
  "line.ok": { en: "Comfortable", hi: "आराम से" },
  "line.warn": { en: "Getting tight", hi: "समय कम हो रहा है" },
  "line.bad": { en: "Too tight", hi: "बहुत कम समय" },
  "line.made": { en: "Made it", hi: "ट्रेन मिल गई" },
  "line.missed": { en: "Missed", hi: "ट्रेन छूट गई" },
  "line.changeHere": { en: "change here", hi: "यहाँ बदलें" },
  "line.noReport": { en: "no report yet", hi: "अभी कोई ख़बर नहीं" },
  "line.late": { en: "{n} min late", hi: "{n} मिनट लेट" },
  "line.onTime": { en: "on time", hi: "समय पर" },
  "line.note": { en: "Positions use the timetable and the latest report the app had at this moment.", hi: "जगह टाइमटेबल और उस समय तक मिली आख़िरी ख़बर से दिखाई गई है।" },

  "ev.missChance": { en: "chance of missing the connection", hi: "कनेक्शन छूटने की संभावना" },
  "ev.low": { en: "Low risk", hi: "कम ख़तरा" },
  "ev.medium": { en: "Medium risk", hi: "मध्यम ख़तरा" },
  "ev.high": { en: "High risk", hi: "ज़्यादा ख़तरा" },
} as const satisfies Record<string, Record<Lang, string>>;

export type Key = keyof typeof DICT;

export function translate(lang: Lang, k: Key, vars?: Record<string, string | number>): string {
  let s: string = DICT[k][lang] ?? DICT[k].en;
  if (vars) for (const [n, v] of Object.entries(vars)) s = s.replace(`{${n}}`, String(v));
  return s;
}
