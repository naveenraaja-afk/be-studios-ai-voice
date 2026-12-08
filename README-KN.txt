BE STUDIOS AI VOICE GENERATOR — RENDER BACKEND

ಈ ಪ್ಯಾಕೇಜ್ ನಿಮ್ಮ ಈಗಿನ ವಿನ್ಯಾಸವನ್ನು ಉಳಿಸಿಕೊಂಡು Sonex Labs Pāṇini TTS API ಮೂಲಕ MP3 ರಚಿಸಲು ಸಿದ್ಧಪಡಿಸಲಾಗಿದೆ.

ಮುಖ್ಯ: API key ಅನ್ನು HTML, GitHub ಅಥವಾ ChatGPT ಚಾಟ್‌ನಲ್ಲಿ ಹಾಕಬೇಡಿ. Render Dashboard → Environment ನಲ್ಲಿ SONEX_API_KEY ಎಂದು server-side secret ಆಗಿ ಸೇರಿಸಬೇಕು.

DEPLOY ಮಾಡುವ ಮೊದಲು ತಿಳಿದುಕೊಳ್ಳಿ:
1. Sonex Labs API key ಅಗತ್ಯ. API ಪ್ರಸ್ತುತ ಉಚಿತ trial credits ನೀಡುತ್ತದೆ; ಬಳಕೆಯ ಬೆಲೆ/ಮಿತಿಗಳನ್ನು dashboard ನಲ್ಲಿ ಖಚಿತಪಡಿಸಿ. ಉಚಿತ ಕ್ರೆಡಿಟ್ ಮುಗಿದ ಮೇಲೆ ಶುಲ್ಕ ಬರಬಹುದು.
2. Kannada/English Male/Female ಧ್ವನಿಗಳು ನಿಮ್ಮ workspace GET /v1/voices ಪಟ್ಟಿಯಲ್ಲಿ ಇದ್ದಾಗ ಮಾತ್ರ ಆ ಆಯ್ಕೆ ಕೆಲಸ ಮಾಡುತ್ತದೆ. ಇಲ್ಲದಿದ್ದರೆ ಸ್ಪಷ್ಟ ದೋಷ ಸಂದೇಶ ಬರುತ್ತದೆ.
3. Render Free web service ನಿದ್ರೆಗೆ ಹೋಗಬಹುದು; ಉಚಿತ ಯೋಜನೆಯ ಮಿತಿಗಳು ಬದಲಾಗಬಹುದು. ಸಾರ್ವಜನಿಕ ಬಳಕೆಗೆ ಮೊದಲು ಪರಿಶೀಲಿಸಿ.
4. ಈ prototype ನ 2/day ಮಿತಿ browser localStorage ಮಾತ್ರ; ಸುರಕ್ಷಿತ ಸಾರ್ವಜನಿಕ ಮಿತಿ ಅಲ್ಲ. ಸಾರ್ವಜನಿಕವಾಗಿ ಬಿಡುಗಡೆ ಮಾಡುವ ಮೊದಲು server-side account/quota/rate limiting ಸೇರಿಸಬೇಕು.

RENDER DEPLOY (ವಯಸ್ಕರ ಸಹಾಯದೊಂದಿಗೆ):
1. ಈ ZIP ಅನ್ನು extract ಮಾಡಿ.
2. GitHub ನಲ್ಲಿ ಖಾಸಗಿ repository ರಚಿಸಿ; ಈ ಫೋಲ್ಡರ್‌ನ ಫೈಲ್‌ಗಳನ್ನು upload ಮಾಡಿ. .env ಅಥವಾ API key upload ಮಾಡಬೇಡಿ.
3. Render ನಲ್ಲಿ New → Blueprint ಆಯ್ಕೆಮಾಡಿ, GitHub repository ಸಂಪರ್ಕಿಸಿ, render.yaml ಓದಲು ಅನುಮತಿಸಿ.
4. Render Environment ನಲ್ಲಿ SONEX_API_KEY secret ಸೇರಿಸಿ.
5. Deploy ಆದ ಮೇಲೆ site URL ತೆರೆಯಿರಿ. ಮೊದಲು /api/health ಪರಿಶೀಲಿಸಿ.

VOICE LOGIC:
Backend GET https://api.sonexlabs.com/v1/voices ಮೂಲಕ voice list ಪಡೆಯುತ್ತದೆ. ನಂತರ ಆಯ್ದ language ಮತ್ತು gender ಗೆ ಹೊಂದುವ voice_id ಅನ್ನು ಆಯ್ದು POST /v1/speech ಗೆ output_format=mp3 ಕಳುಹಿಸುತ್ತದೆ.

ಅಧಿಕೃತ API Quickstart: https://docs.sonexlabs.com/quickstart
