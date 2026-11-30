"""Localized emergency escalation and safe fallback messages."""

from __future__ import annotations

SIGN_LABELS: dict[str, dict[str, str]] = {
    "en-IN": {
        "chest_pain": "chest pain or chest pressure",
        "breathing_difficulty": "difficulty breathing",
        "possible_stroke": "possible stroke warning signs (such as one-sided weakness, facial drooping, or trouble speaking)",
        "loss_of_consciousness": "fainting or loss of consciousness",
        "sudden_severe_headache": "a sudden severe headache reaching peak intensity within seconds or minutes",
        "confusion": "new confusion or altered alertness",
        "weakness_or_numbness": "weakness or numbness",
        "fever_and_stiff_neck": "fever combined with a stiff neck",
    },
    "hi-IN": {
        "chest_pain": "सीने में दर्द या दबाव",
        "breathing_difficulty": "साँस लेने में कठिनाई",
        "possible_stroke": "संभावित स्ट्रोक के लक्षण (जैसे एक तरफ कमजोरी, चेहरा टेढ़ा होना, या बोलने में दिक्कत)",
        "loss_of_consciousness": "बेहोशी या चेतना खोना",
        "sudden_severe_headache": "अचानक शुरू हुआ बहुत तेज सिरदर्द जो कुछ सेकंड या मिनटों में चरम पर पहुँच गया",
        "confusion": "भ्रम या होश की स्थिति में बदलाव",
        "weakness_or_numbness": "कमजोरी या सुन्नपन",
        "fever_and_stiff_neck": "बुखार के साथ गर्दन में अकड़न",
    },
    "bn-IN": {
        "chest_pain": "বুকে ব্যথা বা চাপ",
        "breathing_difficulty": "শ্বাস নিতে কষ্ট",
        "possible_stroke": "সম্ভাব্য স্ট্রোকের সতর্ক সংকেত (যেমন একপাশে দুর্বলতা, মুখ বেঁকে যাওয়া, বা কথা বলতে সমস্যা)",
        "loss_of_consciousness": "অজ্ঞান হয়ে যাওয়া বা চেতনা হারানো",
        "sudden_severe_headache": "হঠাৎ তীব্র মাথাব্যথা যা কয়েক সেকেন্ড বা মিনিটের মধ্যে চরমে পৌঁছেছে",
        "confusion": "বিভ্রান্তি বা সচেতনতার পরিবর্তন",
        "weakness_or_numbness": "দুর্বলতা বা অসাড়ভাব",
        "fever_and_stiff_neck": "জ্বরের সঙ্গে ঘাড় শক্ত হয়ে যাওয়া",
    },
}

FALLBACK_MESSAGES: dict[str, str] = {
    "en-IN": (
        "I could not complete your health assessment right now because the assistant "
        "service is temporarily unavailable. This is not a determination that your "
        "symptoms are safe. Please consult a healthcare professional for evaluation, "
        "and if you have severe, sudden, or worsening symptoms—such as chest pain, "
        "trouble breathing, fainting, or sudden weakness—call 112 or go to the "
        "nearest emergency department immediately."
    ),
    "hi-IN": (
        "सहायक सेवा अस्थायी रूप से उपलब्ध न होने के कारण मैं अभी आपका स्वास्थ्य "
        "आकलन पूरा नहीं कर सका। इसका अर्थ यह नहीं है कि आपके लक्षण सुरक्षित हैं। "
        "कृपया मूल्यांकन के लिए किसी डॉक्टर से संपर्क करें, और यदि लक्षण गंभीर, "
        "अचानक या बढ़ते हुए हों—जैसे सीने में दर्द, साँस लेने में दिक्कत, बेहोशी, "
        "या अचानक कमजोरी—तो तुरंत 112 पर कॉल करें या नज़दीकी इमरजेंसी विभाग में जाएँ।"
    ),
    "bn-IN": (
        "সহায়ক পরিষেবা সাময়িকভাবে অনুপলব্ধ থাকায় আমি এখন আপনার স্বাস্থ্য মূল্যায়ন "
        "সম্পূর্ণ করতে পারিনি। এর অর্থ এই নয় যে আপনার লক্ষণগুলো নিরাপদ। অনুগ্রহ করে "
        "মূল্যায়নের জন্য একজন চিকিৎসকের পরামর্শ নিন, এবং যদি লক্ষণ গুরুতর, হঠাৎ "
        "শুরু হওয়া বা বাড়তে থাকে—যেমন বুকে ব্যথা, শ্বাসকষ্ট, অজ্ঞান হয়ে যাওয়া, "
        "বা হঠাৎ দুর্বলতা—তাহলে অবিলম্বে ১১২ নম্বরে ফোন করুন অথবা নিকটস্থ জরুরি "
        "বিভাগে যান।"
    ),
}

AMBER_EVALUATION_ADDENDUM: dict[str, str] = {
    "en-IN": (
        "Because some details indicate a potentially concerning symptom, please "
        "arrange prompt medical evaluation with a healthcare professional today, "
        "and seek urgent care (112) if symptoms worsen or new warning signs appear."
    ),
    "hi-IN": (
        "चूंकि बताए गए कुछ लक्षण चिंताजनक हो सकते हैं, कृपया आज ही किसी डॉक्टर से "
        "तुरंत जांच कराएं, और यदि लक्षण बढ़ें या नए चेतावनी संकेत दिखें तो 112 पर "
        "आपातकालीन सहायता लें।"
    ),
    "bn-IN": (
        "কিছু লক্ষণ উদ্বেগজনক হতে পারে বলে অনুগ্রহ করে আজই একজন চিকিৎসকের কাছে "
        "দ্রুত মূল্যায়ন করান, এবং লক্ষণ বাড়লে বা নতুন সতর্ক সংকেত দেখা দিলে "
        "অবিলম্বে ১১২ নম্বরে জরুরি সাহায্য নিন।"
    ),
}


def _join_labels(labels: list[str], language_code: str) -> str:
    if not labels:
        return ""
    if len(labels) == 1:
        return labels[0]
    if language_code == "hi-IN":
        return " और ".join([", ".join(labels[:-1]), labels[-1]]) if len(labels) > 2 else " और ".join(labels)
    if language_code == "bn-IN":
        return " এবং ".join([", ".join(labels[:-1]), labels[-1]]) if len(labels) > 2 else " এবং ".join(labels)
    if len(labels) == 2:
        return f"{labels[0]} and {labels[1]}"
    return ", ".join(labels[:-1]) + f", and {labels[-1]}"


def build_emergency_explanation(detected_signs: list[str], language_code: str = "en-IN") -> str:
    """Build a concise explanation naming the triggered emergency findings."""
    lang = language_code if language_code in SIGN_LABELS else "en-IN"
    labels = [SIGN_LABELS[lang].get(sign, sign.replace("_", " ")) for sign in detected_signs]
    joined = _join_labels(labels, lang)
    if not joined:
        if lang == "hi-IN":
            return "आपातकालीन चेतावनी संकेत पहचाने गए हैं जिनके लिए तुरंत चिकित्सा मूल्यांकन आवश्यक है।"
        if lang == "bn-IN":
            return "জরুরি সতর্ক সংকেত শনাক্ত হয়েছে যার জন্য অবিলম্বে চিকিৎসা মূল্যায়ন প্রয়োজন।"
        return "An emergency warning sign was identified requiring immediate medical assessment."

    if lang == "hi-IN":
        return f"आपके बताए लक्षणों में {joined} शामिल हैं, जो गंभीर आपातकालीन स्थिति का संकेत हो सकते हैं।"
    if lang == "bn-IN":
        return f"আপনার বলা লক্ষণগুলোর মধ্যে {joined} রয়েছে, যা একটি গুরুতর জরুরি অবস্থার সংকেত হতে পারে।"
    return f"You reported {joined}, which can be a serious medical warning sign."


def build_emergency_message(detected_signs: list[str], language_code: str = "en-IN") -> str:
    """Build a decisive, actionable emergency escalation message (never just 'Call 112')."""
    lang = language_code if language_code in SIGN_LABELS else "en-IN"
    explanation = build_emergency_explanation(detected_signs, lang)

    if lang == "hi-IN":
        return (
            f"{explanation} "
            "कृपया तुरंत आपातकालीन चिकित्सा सहायता लें: भारत में 112 पर कॉल करें या "
            "नज़दीकी अस्पताल के इमरजेंसी विभाग में जाएँ। "
            "खुद गाड़ी चलाकर न जाएँ; यदि संभव हो तो किसी को अपने साथ रहने या मदद "
            "करने के लिए कहें और आने तक आराम से बैठें या लेटें।"
        )
    if lang == "bn-IN":
        return (
            f"{explanation} "
            "অনুগ্রহ করে অবিলম্বে জরুরি চিকিৎসা সহায়তা নিন: ভারতে ১১২ নম্বরে ফোন "
            "করুন অথবা নিকটস্থ হাসপাতালের জরুরি বিভাগে যান। "
            "নিজে গাড়ি চালিয়ে যাবেন না; সম্ভব হলে কাউকে সঙ্গে থাকতে বা সাহায্য "
            "করতে বলুন এবং সাহায্য না আসা পর্যন্ত শান্ত হয়ে বসুন বা শুয়ে থাকুন।"
        )
    return (
        f"{explanation} "
        "You need immediate emergency medical assessment. Please call India's "
        "emergency number 112 or have someone take you to the nearest emergency "
        "department right now. Do not drive yourself, avoid physical exertion, "
        "and have someone stay with you if possible."
    )


def build_fallback_message(language_code: str = "en-IN") -> str:
    """Return a safe fallback message when Sarvam AI is unavailable."""
    lang = language_code if language_code in FALLBACK_MESSAGES else "en-IN"
    return FALLBACK_MESSAGES[lang]
