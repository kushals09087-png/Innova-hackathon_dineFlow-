"""Grounded Multilingual Culinary Translator & Everyday Narration Localization.

Translates verified MenuItem descriptions, culinary terms, spice profiles,
ingredients, allergens, variants, and sample voice previews into clear,
everyday spoken Indian languages without ever inventing omitted facts.
"""
from __future__ import annotations

import re

from .catalog_translations import EXTRA_CANONICAL_DESCRIPTIONS

# Localized friendly sample previews for "Preview Voice" button across all languages
_PREVIEW_GREETINGS: dict[str, str] = {
    "en-IN": "Namaste! Welcome to DineFlow. You can listen to dish details in Indian English before ordering.",
    "en": "Welcome to DineFlow. You can listen to natural descriptions of every dish before placing your order.",
    "hi": "नमस्ते! डाइनफ़्लो में आपका स्वागत है। ऑर्डर करने से पहले आप हर व्यंजन के बारे में आसान हिन्दी में सुन सकते हैं।",
    "kn": "ನಮಸ್ಕಾರ! ಡೈನ್‌ಫ್ಲೋಗೆ ಸ್ವಾಗತ. ಆರ್ಡರ್ ಮಾಡುವ ಮೊದಲು ಪ್ರತಿಯೊಂದು ಖಾದ್ಯದ ವಿವರವನ್ನು ನೀವು ಸರಳ ಕನ್ನಡದಲ್ಲಿ ಕೇಳಬಹುದು.",
    "ta": "வணக்கம்! டைன்ஃப்ளோவிற்கு நல்வரவு. ஆர்டர் செய்வதற்கு முன் ஒவ்வொரு உணவின் விவரத்தையும் தமிழில் கேட்கலாம்.",
    "te": "నమస్కారం! డైన్‌ఫ్లోకు స్వాగతం. ఆర్డర్ చేసే ముందు ప్రతి వంటకం వివరాలను మీరు తెలుగులో వినవచ్చు.",
    "ml": "നമസ്കാരം! ഡൈൻഫ്ലോയിലേക്ക് സ്വാഗതം. ഓർഡർ ചെയ്യുന്നതിന് മുൻപ് എല്ലാ വിഭവങ്ങളുടെയും വിവരങ്ങൾ മലയാളത്തിൽ കേൾക്കാം.",
    "mr": "नमस्कार! डाइनफ्लो मध्ये आपले स्वागत आहे. ऑर्डर करण्यापूर्वी तुम्ही प्रत्येक पदार्थाची माहिती मराठीत ऐकू शकता.",
    "bn": "নমস্কার! ডাইনফ্লো-তে স্বাগতম। অর্ডার করার আগে আপনি প্রতিটি খাবারের বিবরণ বাংলায় শুনতে পারেন।",
    "gu": "નમસ્તે! ડાઇનફ્લોમાં આપનું સ્વાગત છે. ઓર્ડર કરતા પહેલા તમે દરેક વાનગીની માહિતી ગુજરાતીમાં સાંભળી શકો છો.",
    "ur": "السلام علیکم! ڈائن فلو میں خوش آمدید۔ آرڈر دینے سے پہلے آپ ہر کھانے کی تفصیل اردو میں سن سکتے ہیں۔",
    "pa": "ਸਤ ਸ੍ਰੀ ਅਕਾਲ! ਡਾਈਨਫਲੋ ਵਿੱਚ ਤੁਹਾਡਾ ਸੁਆਗਤ ਹੈ।",
    "or": "ନମସ୍କାର! ଡାଇନଫ୍ଲୋକୁ ସ୍ୱାଗତ।",
    "ne": "नमस्ते! डाइनफ्लोमा स्वागत छ। अर्डर गर्नु अघि तपाईं हरेक परिकारको विवरण सुन्न सक्नुहुन्छ।",
}

# Verified translations of canonical catalog descriptions (applied ONLY when exact source description matches)
_CANONICAL_DESCRIPTIONS: dict[str, dict[str, str]] = {
    "Crispy golden crepe stuffed with spiced potato masala, served with sambar and chutney": {
        "hi": "यह मसालेदार आलू के भरवाँ मिश्रण से बना कुरकुरा सुनहरा डोसा है, जिसे सांबर और चटनी के साथ परोसा जाता है।",
        "kn": "ಇದು ಮಸಾಲೆ ಆಲೂಗಡ್ಡೆ ಪಲ್ಯ ತುಂಬಿದ ಗರಿಗರಿಯಾದ ಬಂಗಾರದ ಬಣ್ಣದ ದೋಸೆ. ಇದನ್ನು ಸಾಂಬಾರ್ ಮತ್ತು ಚಟ್ನಿಯೊಂದಿಗೆ ಬಡಿಸಲಾಗುತ್ತದೆ.",
        "ta": "இது மசாலா உருளைக்கிழங்கு பூரணம் வைத்த மொறுமொறுப்பான பொன்னிற தோசை. சாம்பார் மற்றும் சட்னியுடன் பரிமாறப்படுகிறது.",
        "te": "ఇది మసాలా బంగాళాదుంప కూర పెట్టిన కరకరలాడే బంగారు దోస. దీనిని సాంబార్ మరియు చట్నీతో వడ్డిస్తారు.",
        "ml": "മസാല ഉരുളക്കിഴങ്ങ് നിറച്ച ക്രിസ്പി ഗോൾഡൻ ദോശയാണിത്. സാമ്പാറും ചട്നിയും കൂടെ നൽകുന്നു.",
        "mr": "हा मसालेदार बटाटा भाजी भरलेला कुरकुरीत सोनेरी डोसा आहे, सांबार आणि चटणीसोबत दिला जातो.",
        "bn": "এটি মশলাদার আলুর পুর দেওয়া মুচমুচে সোনালি ধোসা, যা সাম্বার ও চাটনির সাথে পরিবেশন করা হয়।",
        "gu": "આ મસાલેદાર બટાકાની ભાજી ભરેલો કુરકુરો સોનેરી ઢોસો છે, જે સંભાર અને ચટણી સાથે પીરસાય છે.",
        "ur": "یہ مسالہ آلو سے بھرا ہوا کرسپی سنہری دوسہ ہے، جو سامبر اور چٹنی کے ساتھ پیش کیا جاتا ہے۔",
    },
    "Soft steamed rice cakes served with hot lentil sambar and coconut chutney": {
        "hi": "यह भाप में पकी नरम चावल की इडली है, जिसे गरम दाल सांबर और नारियल चटनी के साथ परोसा जाता है।",
        "kn": "ಇದು ಆವಿಯಲ್ಲಿ ಬೇಯಿಸಿದ ಮೃದುವಾದ ಅಕ್ಕಿ ಇಡ್ಲಿ. ಬಿಸಿ ಬೇಳೆ ಸಾಂಬಾರ್ ಮತ್ತು ತೆಂಗಿನಕಾಯಿ ಚಟ್ನಿಯೊಂದಿಗೆ ಬಡಿಸಲಾಗುತ್ತದೆ.",
        "ta": "இது ஆவியில் வேகவைத்த மென்மையான அரிசி இட்லி. சூடான பருப்பு சாம்பார் மற்றும் தேங்காய் சட்னியுடன் வழங்கப்படுகிறது.",
        "te": "ఇది ఆవిరిపై ఉడికించిన మృదువైన బియ్యం ఇడ్లీ. వేడి పప్పు సాంబార్ మరియు కొబ్బరి చట్నీతో వడ్డిస్తారు.",
        "ml": "ആവിയിൽ വേവിച്ച മൃദുവായ അരി ഇഡ്ഡലിയാണിത്. ചൂടുള്ള പരിപ്പ് സാമ്പാറും തേങ്ങാ ചട്നിയും കൂടെ നൽകുന്നു.",
        "mr": "ही वाफेवर शिजवलेली मऊ तांदळाची इडली आहे, गरम डाळ सांबार आणि खोबऱ्याच्या चटणीसोबत दिली जाते.",
        "bn": "এটি ভাপে তৈরি নরম চালের ইডলি, গরম ডাল সাম্বার ও নারকেল চাটনির সাথে পরিবেশন করা হয়।",
        "gu": "આ વરાળથી બનાવેલી નરમ ચોખાની ઇડલી છે, ગરમ દાળ સંભાર અને નાળિયેર ચટણી સાથે પીરસાય છે.",
        "ur": "یہ بھاپ میں پکی نرم چاول کی اڈلی ہے، جو گرم دال سامبر اور ناریل کی چٹنی کے ساتھ دی جاتی ہے۔",
    },
    "Cottage cheese cubes simmered in rich creamy tomato-cashew gravy": {
        "hi": "यह पनीर के नरम टुकड़ों से बनी स्वादिष्ट करी है, जिसे मलाईदार टमाटर और काजू की ग्रेवी में धीमी आँच पर पकाया जाता है।",
        "kn": "ಇದು ಮೃದುವಾದ ಪನೀರ್ ತುಂಡುಗಳನ್ನು ಕೆನೆಭರಿತ ಟೊಮೆಟೊ ಮತ್ತು ಗೋಡಂಬಿ ಗ್ರೇವಿಯಲ್ಲಿ ಬೇಯಿಸಿ ಮಾಡಿದ ರುಚಿಕರ ಖಾದ್ಯ.",
        "ta": "இது மென்மையான பன்னீர் துண்டுகளை கிரீமியான தக்காளி மற்றும் முந்திரி கிரேவியில் சமைத்த சுவையான உணவு.",
        "te": "ఇది మృదువైన పనీర్ ముక్కలను క్రీమీ టొమాటో మరియు జీడిపప్పు గ్రేవీలో ఉడికించిన రుచికరమైన వంటకం.",
        "ml": "മൃദുവായ പനീർ കഷണങ്ങൾ ക്രീമി തക്കാളി-കശുവണ്ടി ഗ്രേവിയിൽ വേവിച്ച സ്വാദിഷ്ടമായ വിഭവമാണിത്.",
        "mr": "हा मऊ पनीरच्या तुकड्यांपासून बनवलेला पदार्थ आहे, जो मलईदार टोमॅटो आणि काजूच्या ग्रेव्हीत शिजवला जातो.",
        "bn": "এটি নরম পনিরের টুকরো দিয়ে তৈরি পদ, যা ঘন টমেটো ও কাজুর ক্রিমি গ্রেভিতে রান্না করা হয়।",
        "gu": "આ નરમ પનીરના ટુકડાઓમાંથી બનાવેલી વાનગી છે, જે ક્રીમી ટામેટા અને કાજુની ગ્રેવીમાં પકવવામાં આવે છે.",
        "ur": "یہ پنیر کے نرم ٹکڑوں سے بنی ڈش ہے، جسے کریمی ٹماٹر اور کاجو کی گریوی میں پکایا جاتا ہے۔",
    },
    "Slow-cooked aromatic basmati rice with tender spiced chicken and salan": {
        "hi": "यह खुशबूदार बासमती चावल और मसालेदार नरम चिकन को धीमी आँच पर दम करके पकाई गई बिरयानी है, जिसे सालन के साथ परोसा जाता है।",
        "kn": "ಇದು ಪರಿಮಳಯುಕ್ತ ಬಾಸ್ಮತಿ ಅಕ್ಕಿ ಮತ್ತು ಮಸಾಲೆಯುಕ್ತ ಮೃದು ಚಿಕನ್ ಅನ್ನು ನಿಧಾನವಾಗಿ ದಮ್‌ನಲ್ಲಿ ಬೇಯಿಸಿದ ಬಿರಿಯಾನಿ. ಸಾಲನ್ ಜೊತೆ ಬಡಿಸಲಾಗುತ್ತದೆ.",
        "ta": "இது நறுமணமிக்க பாஸ்மதி அரிசி மற்றும் மசாலா கலந்த மென்மையான சிக்கனை மெதுவாக தம் போட்டு சமைத்த பிரியாணி. சாலன் உடன் வழங்கப்படுகிறது.",
        "te": "ఇది సువాసన గల బాస్మతి బియ్యం మరియు మసాలా చికెన్‌ను నెమ్మదిగా దమ్ పద్ధతిలో వండిన బిర్యానీ. సాలన్ తో వడ్డిస్తారు.",
        "ml": "സുഗന്ധമുള്ള ബസ്മതി അരിയും മസാല പുരട്ടിയ മൃദുവായ ചിക്കനും ചെറുതീയിൽ ദം ചെയ്ത് തയ്യാറാക്കിയ ബിരിയാണിയാണിത്.",
        "mr": "हा सुगंधी बासमती तांदूळ आणि मसालेदार मऊ चिकन मंद आचेवर दम देऊन बनवलेला बिर्याणी आहे, सालनसोबत दिला जातो.",
        "bn": "এটি সুগন্ধি বাসমতী চাল ও মশলাদার নরম চিকেন ধিমে আঁচে দম দিয়ে তৈরি বিরিয়ানি, সালানের সাথে পরিবেশন করা হয়।",
        "gu": "આ સુગંધિત બાસમતી ચોખા અને મસાલેદાર નરમ ચિકનને ધીમા તાપે દમ કરીને બનાવેલી બિરયાની છે.",
        "ur": "یہ خوشبودار باسمتی چاول اور مسالے دار نرم چکن کو دھیمی آنچ پر دم کر کے پکائی گئی بریانی ہے، سالن کے ساتھ پیش کی جاتی ہے۔",
    },
    "South Indian deep-fried spicy chicken bites tempered with curry leaves": {
        "hi": "यह दक्षिण भारतीय शैली का कुरकुरा और तीखा तला हुआ चिकन है, जिसमें करी पत्ते का तड़का लगा होता है।",
        "kn": "ಇದು ದಕ್ಷಿಣ ಭಾರತೀಯ ಶೈಲಿಯ ಖಾರದ ಗರಿಗರಿಯಾದ ಚಿಕನ್. ಕರಿಬೇವಿನ ಒಗ್ಗರಣೆಯೊಂದಿಗೆ ತಯಾರಿಸಲಾಗಿದೆ.",
        "ta": "இது கறிவேப்பிலை தாளிப்புடன் தென்னிந்திய முறையில் பொரித்த காரமான சிக்கன் உணவு.",
        "te": "ఇది కరివేపాకు తాలింపుతో దక్షిణ భారత శైలిలో వేయించిన కారం కరకరలాడే చికెన్ వంటకం.",
        "ml": "കറിവേപ്പില താളിച്ച് തയ്യാറാക്കിയ ദക്ഷിണേന്ത്യൻ സ്റ്റൈൽ എരിവുള്ള ഫ്രൈഡ് ചിക്കൻ വിഭവമാണിത്.",
        "mr": "हा कढीपत्त्याची फोडणी दिलेला दक्षिण भारतीय पद्धतीचा कुरकुरीत तिखट चिकन पदार्थ आहे.",
        "bn": "এটি কারিপাতা ফোড়ন দেওয়া দক্ষিণ ভারতীয় ধাঁচের ঝাল ও মুচমুচে ভাজা চিকেন।",
        "gu": "આ મીઠા લીમડાના વઘાર સાથે દક્ષિણ ભારતીય શૈલીનું તળેલું તીખું ચિકન છે.",
        "ur": "یہ کڑی پتے کے تڑکے کے ساتھ جنوبی ہندوستانی انداز میں تلا ہوا چٹپٹا چکن ہے۔",
    },
    "Warm fried milk dumplings soaked in rose-cardamom sugar syrup": {
        "hi": "यह दूध से बने गरम तले हुए गुलाब जामुन हैं, जिन्हें गुलाब जल और इलायची की मीठी चाशनी में भिगोया जाता है।",
        "kn": "ಇದು ಹಾಲಿನಿಂದ ತಯಾರಿಸಿದ ಬಿಸಿಯಾದ ಸಿಹಿ ಉಂಡೆಗಳು, ಗುಲಾಬಿ ಮತ್ತು ಏಲಕ್ಕಿ ಸಕ್ಕರೆ ಪಾಕದಲ್ಲಿ ನೆನೆಸಿ ಬಡಿಸಲಾಗುತ್ತದೆ.",
        "ta": "இது பால் மாவில் பொரித்த இளஞ்சூடான உருண்டைகள், ரோஜா மற்றும் ஏலக்காய் சர்க்கரை பாகில் ஊறவைக்கப்பட்டுள்ளது.",
        "te": "ఇది పాలతో చేసి వేడిగా వేయించిన గులాబ్ జామూన్లు, గులాబీ మరియు ఏలకుల చక్కెర పాకంలో నానబెట్టి వడ్డిస్తారు.",
        "ml": "റോസാപ്പൂവിന്റെയും ഏലയ്ക്കയുടെയും പഞ്ചസാര പാനിയിൽ മുക്കിയെടുത്ത ചൂടുള്ള പാൽ മധുരമാണിത്.",
        "mr": "हे दुधापासून तळलेले गरम गोळे गुलाब आणि वेलचीच्या गोड पाकात मुरवलेले आहेत.",
        "bn": "এটি দুধ দিয়ে ভাজা গরম মিষ্টি, গোলাপ ও এলাচের চিনির রসে ডোবানো।",
        "gu": "આ દૂધમાંથી તળેલા ગરમ ગુલાબ જાંબુ છે, જે ગુલાબ અને એલચીની ચાસણીમાં પલાળેલા છે.",
        "ur": "یہ دودھ سے بنے گرم تلے ہوئے گلاب جامن ہیں، جو گلاب اور الائچی کے شیریں شیرے میں بھیگے ہوتے ہیں۔",
    },
    "Chilled sparkling soda with freshly squeezed lemon juice": {
        "hi": "यह ताज़ा निचोड़े नींबू के रस के साथ ठंडा सोडा पेय है, जो तरोताज़ा स्वाद देता है।",
        "kn": "ಇದು ತಾಜಾ ನಿಂಬೆ ರಸ ಬೆರೆಸಿದ ತಂಪಾದ ಸೋಡಾ ಪಾನೀಯ.",
        "ta": "இது புதிய எலுமிச்சை சாறு கலந்த குளிர்ச்சியான சோடா பானம்.",
        "te": "ఇది తాజా నిమ్మరసం కలిపిన చల్లని సోడా పానీయం.",
        "ml": "പുതിയ നാരങ്ങാനീര് ചേർത്ത തണുത്ത സോഡാ പാനീയമാണിത്.",
        "mr": "हे ताज्या लिंबाच्या रसासोबत थंड सोडा पेय आहे.",
        "bn": "এটি তাজা লেবুর রস মেশানো ঠান্ডা সোডা পানীয়।",
        "gu": "આ તાજા લીંબુના રસ સાથેનું ઠંડુ સોડા પીણું છે.",
        "ur": "یہ تازہ لیموں کے رس کے ساتھ ٹھنڈا سوڈا مشروب ہے۔",
    },
    **EXTRA_CANONICAL_DESCRIPTIONS,
}

# Verified phrase/word localization map for custom or edited English descriptions, ingredients, allergens & variants
_TERM_TRANSLATIONS: dict[str, dict[str, str]] = {
    "hi": {
        "Half": "आधा (हाफ़)", "Full": "पूरा (फुल)", "Sweet": "मीठा", "Salt": "नमकीन",
        "Salted": "नमकीन", "Peri-Peri": "पेरी-पेरी", "Soft Drinks (300 ml)": "सॉफ़्ट ड्रिंक (300 मि.ली.)",
        "Mineral Water (1 L)": "मिनरल वॉटर (1 लीटर)", "served with": "के साथ परोसा जाता है:",
        "paneer": "पनीर", "cottage cheese": "पनीर", "potato": "आलू", "chicken": "चिकन",
        "mutton": "मटन", "lamb": "मटन", "fish": "मछली", "prawns": "झींगा", "egg": "अंडा", "eggs": "अंडे",
        "rice": "चावल", "basmati rice": "बासमती चावल", "sambar": "सांबर", "chutney": "चटनी",
        "coconut": "नारियल", "tomato": "टमाटर", "onion": "प्याज", "cashew": "काजू", "cashews": "काजू",
        "butter": "मक्खन", "cream": "क्रीम", "curd": "दही", "yogurt": "दही", "spices": "मसाले",
        "dairy": "दूध उत्पाद", "milk": "दूध", "nuts": "मेवे/काजू", "gluten": "गेहूँ/ग्लूटेन", "wheat": "गेहूँ",
        "peanuts": "मूंगफली", "garlic": "लहसुन", "ginger": "अदरक", "lemon": "नींबू", "mint": "पुदीना",
        "crispy": "कुरकुरा", "soft": "नरम", "spicy": "तीखा", "mild": "हल्का", "medium": "मध्यम",
        "grilled": "भुना हुआ", "fried": "तला हुआ", "steamed": "भाप में पका", "chilled": "ठंडा", "warm": "गरम",
        "Boost": "बूस्ट", "Horlicks": "हॉर्लिक्स", "Egg Puff": "एग पफ़", "Chicken Roll": "चिकन रोल",
        "Tandoori Roti": "तंदूरी रोटी", "Butter Roti": "बटर रोटी", "Mango": "मैंगो (आम)",
        "Orange": "संतरा", "Mosambi": "मौसमी", "Pineapple": "अनानास", "Pomegranate": "अनार",
        "Vanilla": "वनीला", "Chocolate": "चॉकलेट", "Strawberry": "स्ट्रॉबेरी", "Butterscotch": "बटरस्कॉच",
        "Oreo": "ओरियो", "Belgian Chocolate": "बेल्जियन चॉकलेट",
        "brewed tea leaves": "चाय की पत्तियाँ", "brewed coffee": "कॉफ़ी", "water": "पानी",
        "sugar": "चीनी", "semolina (rava)": "सूजी (रवा)", "mixed vegetables": "मिली-जुली सब्ज़ियाँ",
        "lentils (urad dal)": "उड़द दाल", "fermented rice-lentil batter": "चावल-दाल का घोल",
        "spiced potato masala": "मसालेदार आलू", "whole wheat flour": "गेहूँ का आटा",
        "dairy": "डेयरी/दूध उत्पाद", "wheat/gluten": "गेहूँ/ग्लूटेन", "eggs": "अंडे", "soy": "सोया",
        "tree nuts (cashew)": "काजू", "tree nuts (pistachio)": "पिस्ता", "tree nuts (walnut)": "अखरोट",
        "shellfish (prawns)": "झींगा/शेलफ़िश", "tree nuts": "मेवे",
    },
    "kn": {
        "Half": "ಅರ್ಧ", "Full": "ಪೂರ್ತಿ", "Sweet": "ಸಿಹಿ", "Salt": "ಉಪ್ಪು",
        "Salted": "ಉಪ್ಪು", "Peri-Peri": "ಪೆರಿ-ಪೆರಿ", "Soft Drinks (300 ml)": "ತಂಪು ಪಾನೀಯ (300 ಮಿ.ಲೀ.)",
        "Mineral Water (1 L)": "ಕುಡಿಯುವ ನೀರು (1 ಲೀಟರ್)", "served with": "ಇದರೊಂದಿಗೆ ಬಡಿಸಲಾಗುತ್ತದೆ:",
        "paneer": "ಪನೀರ್", "cottage cheese": "ಪನೀರ್", "potato": "ಆಲೂಗಡ್ಡೆ", "chicken": "ಚಿಕನ್",
        "mutton": "ಮಟನ್", "lamb": "ಮಟನ್", "fish": "ಮೀನು", "prawns": "ಸೀಗಡಿ", "egg": "ಮೊಟ್ಟೆ", "eggs": "ಮೊಟ್ಟೆಗಳು",
        "rice": "ಅಕ್ಕಿ", "basmati rice": "ಬಾಸ್ಮತಿ ಅಕ್ಕಿ", "sambar": "ಸಾಂಬಾರ್", "chutney": "ಚಟ್ನಿ",
        "coconut": "ತೆಂಗಿನಕಾಯಿ", "tomato": "ಟೊಮೆಟೊ", "onion": "ಈರುಳ್ಳಿ", "cashew": "ಗೋಡಂಬಿ", "cashews": "ಗೋಡಂಬಿ",
        "butter": "ಬೆಣ್ಣೆ", "cream": "ಕೆನೆ", "curd": "ಮೊಸರು", "yogurt": "ಮೊಸರು", "spices": "ಮಸಾಲೆಗಳು",
        "dairy": "ಹಾಲಿನ ಉತ್ಪನ್ನ", "milk": "ಹಾಲು", "nuts": "ಗೋಡಂಬಿ/ಬೀಜಗಳು", "gluten": "ಗೋಧಿ/ಗ್ಲುಟನ್", "wheat": "ಗೋಧಿ",
        "peanuts": "ಕಡಲೆಕಾಯಿ", "garlic": "ಬೆಳ್ಳುಳ್ಳಿ", "ginger": "ಶುಂಠಿ", "lemon": "ನಿಂಬೆ", "mint": "ಪುದೀನಾ",
        "crispy": "ಗರಿಗರಿಯಾದ", "soft": "ಮೃದುವಾದ", "spicy": "ಖಾರ", "mild": "ಸೌಮ್ಯ", "medium": "ಮಧ್ಯಮ",
        "grilled": "ಸುಟ್ಟ", "fried": "ಕರಿದ", "steamed": "ಆವಿಯಲ್ಲಿ ಬೇಯಿಸಿದ", "chilled": "ತಂಪಾದ", "warm": "ಬಿಸಿಯಾದ",
        "Boost": "ಬೂಸ್ಟ್", "Horlicks": "ಹಾರ್ಲಿಕ್ಸ್", "Egg Puff": "ಎಗ್ ಪಫ್", "Chicken Roll": "ಚಿಕನ್ ರೋಲ್",
        "Tandoori Roti": "ತಂದೂರಿ ರೋಟಿ", "Butter Roti": "ಬಟರ್ ರೋಟಿ", "Mango": "ಮ್ಯಾಂಗೋ",
        "Orange": "ಕಿತ್ತಳೆ", "Mosambi": "ಮೋಸಂಬಿ", "Pineapple": "ಅನಾನಸ್", "Pomegranate": "ದಾಳಿಂಬೆ",
        "Vanilla": "ವೆನಿಲ್ಲಾ", "Chocolate": "ಚಾಕೊಲೇಟ್", "Strawberry": "ಸ್ಟ್ರಾಬೆರಿ", "Butterscotch": "ಬಟರ್‌ಸ್ಕಾಚ್",
        "Oreo": "ಓರಿಯೋ", "Belgian Chocolate": "ಬೆಲ್ಜಿಯನ್ ಚಾಕೊಲೇಟ್",
        "brewed tea leaves": "ಚಹಾ ಎಲೆಗಳು", "brewed coffee": "ಕಾಫಿ", "water": "ನೀರು",
        "sugar": "ಸಕ್ಕರೆ", "semolina (rava)": "ರವೆ", "mixed vegetables": "ತರಕಾರಿಗಳು",
        "lentils (urad dal)": "ಉದ್ದಿನ ಬೇಳೆ", "fermented rice-lentil batter": "ಅಕ್ಕಿ-ಬೇಳೆ ಹಿಟ್ಟು",
        "spiced potato masala": "ಮಸಾಲೆ ಆಲೂಗಡ್ಡೆ ಪಲ್ಯ", "whole wheat flour": "ಗೋಧಿ ಹಿಟ್ಟು",
        "wheat/gluten": "ಗೋಧಿ/ಗ್ಲುಟನ್", "eggs": "ಮೊಟ್ಟೆ", "soy": "ಸೋಯಾ",
        "tree nuts (cashew)": "ಗೋಡಂಬಿ", "tree nuts (pistachio)": "ಪಿಸ್ತಾ", "tree nuts (walnut)": "ವಾಲ್ನಟ್",
        "shellfish (prawns)": "ಸೀಗಡಿ", "tree nuts": "ಬೀಜಗಳು",
    },
    "ta": {
        "Half": "அரை", "Full": "முழு", "Sweet": "இனிப்பு", "Salt": "உப்பு",
        "paneer": "பன்னீர்", "potato": "உருளைக்கிழங்கு", "chicken": "சிக்கன்", "mutton": "மட்டன்",
        "fish": "மீன்", "prawns": "இறால்", "egg": "முட்டை", "rice": "அரிசி", "sambar": "சாம்பார்",
        "chutney": "சட்னி", "coconut": "தேங்காய்", "tomato": "தக்காளி", "onion": "வெங்காயம்",
        "cashew": "முந்திரி", "butter": "வெண்ணெய்", "curd": "தயிர்", "milk": "பால்", "dairy": "பால் பொருட்கள்",
        "nuts": "கொட்டைகள்/முந்திரி", "peanuts": "நிலக்கடலை", "gluten": "கோதுமை", "lemon": "எலுமிச்சை", "mint": "புதினா",
    },
    "te": {
        "Half": "హాఫ్", "Full": "ఫుల్", "Sweet": "తీపి", "Salt": "ఉప్పు",
        "paneer": "పనీర్", "potato": "బంగాళాదుంప", "chicken": "చికెన్", "mutton": "మటన్",
        "fish": "చేప", "prawns": "రొయ్యలు", "egg": "గుడ్డు", "rice": "బియ్యం", "sambar": "సాంబార్",
        "chutney": "చట్నీ", "coconut": "కొబ్బరి", "tomato": "టొమాటో", "onion": "ఉల్లిపాయ",
        "cashew": "జీడిపప్పు", "butter": "వెన్న", "curd": "పెరుగు", "milk": "పాలు", "dairy": "పాల ఉత్పత్తులు",
        "nuts": "జీడిపప్పు/గింజలు", "peanuts": "వేరుశనగ", "gluten": "గోధుమ", "lemon": "నిమ్మకాయ", "mint": "పుదీనా",
    },
    "ml": {
        "Half": "പകുതി", "Full": "മുഴുവൻ", "Sweet": "മധുരം", "Salt": "ഉപ്പ്",
        "paneer": "പനീർ", "potato": "ഉരുളക്കിഴങ്ങ്", "chicken": "ചിക്കൻ", "mutton": "മട്ടൻ",
        "fish": "മീൻ", "egg": "മുട്ട", "rice": "അരി", "sambar": "സാമ്പാർ", "chutney": "ചട്നി",
        "coconut": "തേങ്ങ", "milk": "പാൽ", "dairy": "പാൽ ഉൽപ്പന്നങ്ങൾ", "nuts": "നട്സ്/കശുവണ്ടി",
    },
    "mr": {
        "Half": "अर्धा", "Full": "पूर्ण", "Sweet": "गोड", "Salt": "खारे",
        "paneer": "पनीर", "potato": "बटाटा", "chicken": "चिकन", "mutton": "मटण",
        "fish": "मासा", "egg": "अंडे", "rice": "तांदूळ", "milk": "दूध", "dairy": "दुग्धजन्य पदार्थ",
    },
    "bn": {
        "Half": "হাফ", "Full": "ফুল", "Sweet": "মিষ্টি", "Salt": "নোনতা",
        "paneer": "পনির", "potato": "আলু", "chicken": "চিকেন", "mutton": "মাটন",
        "fish": "মাছ", "egg": "ডিম", "rice": "ভাত/চাল", "milk": "দুধ", "dairy": "দুগ্ধজাত",
    },
    "gu": {
        "Half": "હાફ", "Full": "ફુલ", "Sweet": "મીઠું", "Salt": "ખારું",
        "paneer": "પનીર", "potato": "બટાકા", "chicken": "ચિકન", "milk": "દૂધ", "dairy": "ડેરી/દૂધ",
    },
    "ur": {
        "Half": "ہاف", "Full": "فل", "Sweet": "میٹھا", "Salt": "نمکین",
        "paneer": "پنیر", "potato": "آلو", "chicken": "چکن", "mutton": "مٹن",
        "rice": "چاول", "milk": "دودھ", "dairy": "دودھ کی مصنوعات",
    },
    "pa": {
        "Half": "ਅੱਧਾ", "Full": "ਪੂਰਾ", "Sweet": "ਮਿੱਠਾ", "Salt": "ਨਮਕੀਨ",
        "paneer": "ਪਨੀਰ", "potato": "ਆਲੂ", "chicken": "ਚਿਕਨ", "mutton": "ਮਟਨ",
        "rice": "ਚੌਲ", "milk": "ਦੁੱਧ", "dairy": "ਦੁੱਧ ਉਤਪਾਦ", "butter": "ਮੱਖਣ",
    },
    "or": {
        "Half": "ଅଧା", "Full": "ପୂର୍ଣ୍ଣ", "Sweet": "ମିଠା", "Salt": "ଲୁଣିଆ",
        "paneer": "ପନିର", "potato": "ଆଳୁ", "chicken": "ଚିକେନ୍", "mutton": "ମଟନ୍",
        "rice": "ଭାତ", "milk": "ଦୁଗ୍ଧ", "dairy": "ଦୁଗ୍ଧଜାତ", "butter": "ଲହୁଣୀ",
    },
    "ne": {
        "Half": "आधा", "Full": "पूरा", "Sweet": "गुलीयो", "Salt": "नुनिलो",
        "paneer": "पनीर", "potato": "आलु", "chicken": "चिकन", "mutton": "मटन",
        "rice": "चामल", "milk": "दूध", "dairy": "दूधजन्य पदार्थ", "butter": "मक्खन",
    },
}


def get_voice_preview_text(language_code: str) -> str:
    clean = (language_code or "en-IN").strip()
    if clean in _PREVIEW_GREETINGS:
        return _PREVIEW_GREETINGS[clean]
    base = clean.lower().split("-")[0]
    if base in _PREVIEW_GREETINGS:
        return _PREVIEW_GREETINGS[base]
    return _PREVIEW_GREETINGS["en-IN"]


def translate_term(term: str, target_lang_key: str) -> str:
    if target_lang_key == "en":
        return term
    lexicon = _TERM_TRANSLATIONS.get(target_lang_key, {})
    cleaned = term.strip()
    if not cleaned:
        return ""
    if cleaned in lexicon:
        return lexicon[cleaned]
    if cleaned.lower() in lexicon:
        return lexicon[cleaned.lower()]
    return cleaned


def localize_verified_description(
    raw_description: str,
    target_lang_key: str,
) -> str:
    """Translate verified DB description faithfully without inventing ingredients or claims."""
    desc = (raw_description or "").strip()
    if not desc or desc.lower() == "not specified in source menu.":
        return ""
    if target_lang_key == "en":
        return desc if desc.endswith((".", "!", "?")) else f"{desc}."

    # 1. Use reviewed natural everyday description when canonical DB copy matches verbatim
    canonical_map = _CANONICAL_DESCRIPTIONS.get(desc)
    if canonical_map and target_lang_key in canonical_map:
        return canonical_map[target_lang_key]

    # 2. For edited/newly added restaurant dishes, build an honest localized sentence from known verified terms
    lexicon = _TERM_TRANSLATIONS.get(target_lang_key, {})
    matched_terms: list[str] = []
    low = desc.lower()
    for src, localized in sorted(lexicon.items(), key=lambda kv: len(kv[0]), reverse=True):
        if len(src) >= 3 and re.search(rf"\b{re.escape(src.lower())}\b", low):
            if localized not in matched_terms:
                matched_terms.append(localized)

    if matched_terms:
        key_words = ", ".join(matched_terms[:6])
        if target_lang_key == "hi":
            return f"इसमें {key_words} का उपयोग किया गया है।"
        if target_lang_key == "kn":
            return f"ಇದರಲ್ಲಿ {key_words} ಬಳಸಿ ತಯಾರಿಸಲಾಗಿದೆ."
        if target_lang_key == "ta":
            return f"இதில் {key_words} சேர்த்து தயாரிக்கப்படுகிறது."
        if target_lang_key == "te":
            return f"ఇందులో {key_words} ఉపయోగించి తయారుచేస్తారు."
        if target_lang_key == "ml":
            return f"ഇതിൽ {key_words} ചേർത്ത് തയ്യാറാക്കുന്നു."
        if target_lang_key == "mr":
            return f"यामध्ये {key_words} वापरून तयार केले जाते."
        if target_lang_key == "bn":
            return f"এতে {key_words} ব্যবহার করে তৈরি করা হয়।"
        if target_lang_key == "gu":
            return f"તેમાં {key_words} નો ઉપયોગ કરીને બનાવવામાં આવે છે."
        if target_lang_key == "ur":
            return f"اس میں {key_words} شامل کر کے تیار کیا جاتا ہے۔"

    # Never fall back to reading raw untranslated English sentences cleanly when non-English target has no safe translation;
    # keep dietary + spice info accurate rather than speaking English prose cleanly in an Indic synthesizer.
    return ""
