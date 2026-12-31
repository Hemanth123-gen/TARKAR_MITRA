import type { Lang } from "@/lib/i18n";

// Text from docs/privacy_notice.md (kept identical; update both together).
const NOTICE: Record<Lang, { h: string; p: string }[]> = {
  en: [
    { h: "What we collect", p: "Your name, mobile number and your complaint (text or voice). An e-mail only if you add it and confirm it with a code. We do not ask for Aadhaar or your home address." },
    { h: "Why", p: "To register your complaint, send it to the right department, and tell you about progress." },
    { h: "How we protect it", p: "Your mobile number is stored encrypted and shown masked; AI tools never see your number; sensitive complaints are seen only by the authorised officer, and your identity is hidden where the rules require." },
    { h: "How long", p: "Complaint records as required by the department's rules; voice recordings are deleted after 30 days." },
    { h: "Your rights", p: "See or correct your complaint with your tracking link or with a mobile OTP; ask for help at the grievance office. No automatic rejection: an officer reviews every uncertain or sensitive case." },
  ],
  mr: [
    { h: "आम्ही काय घेतो", p: "तुमचे नाव, मोबाईल नंबर आणि तक्रार (लिहून किंवा बोलून). ई-मेल फक्त तुम्ही दिल्यास आणि कोडने खात्री केल्यास. आधार किंवा घराचा पत्ता विचारत नाही." },
    { h: "का", p: "तक्रार नोंदवण्यासाठी, योग्य विभागाकडे पाठवण्यासाठी आणि प्रगती कळवण्यासाठी." },
    { h: "सुरक्षा", p: "मोबाईल नंबर एन्क्रिप्ट करून ठेवला जातो; AI ला तुमचा नंबर दिसत नाही; संवेदनशील तक्रारी फक्त अधिकृत अधिकारी पाहतात." },
    { h: "किती काळ", p: "विभागाच्या नियमांनुसार; आवाजाची रेकॉर्डिंग 30 दिवसांनी हटवली जाते." },
    { h: "तुमचे हक्क", p: "ट्रॅकिंग लिंक किंवा मोबाईल OTP ने तक्रार पाहा किंवा दुरुस्त करा. कोणतीही तक्रार आपोआप नाकारली जात नाही." },
  ],
  hi: [
    { h: "हम क्या लेते हैं", p: "आपका नाम, मोबाइल नंबर और शिकायत (लिखकर या बोलकर)। ई-मेल केवल तभी, जब आप दें और कोड से पुष्टि करें। आधार या घर का पता नहीं माँगा जाता।" },
    { h: "क्यों", p: "शिकायत दर्ज करने, सही विभाग को भेजने और प्रगति बताने के लिए।" },
    { h: "सुरक्षा", p: "मोबाइल नंबर एन्क्रिप्ट करके रखा जाता है; AI को आपका नंबर नहीं दिखता; संवेदनशील शिकायतें केवल अधिकृत अधिकारी देखते हैं।" },
    { h: "कितने समय तक", p: "विभाग के नियमों के अनुसार; आवाज़ की रिकॉर्डिंग 30 दिनों बाद हटा दी जाती है।" },
    { h: "आपके अधिकार", p: "ट्रैकिंग लिंक या मोबाइल OTP से शिकायत देखें या सुधारें। कोई शिकायत अपने-आप अस्वीकार नहीं होती।" },
  ],
};

export default function PrivacyNotice({ lang }: { lang: Lang }) {
  return (
    <dl lang={lang} className="space-y-3">
      {NOTICE[lang].map((s) => (
        <div key={s.h}>
          <dt className="font-bold">{s.h}</dt>
          <dd>{s.p}</dd>
        </div>
      ))}
    </dl>
  );
}
