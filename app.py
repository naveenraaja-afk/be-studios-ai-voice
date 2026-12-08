import os
import requests
from flask import Flask, request, jsonify, Response, send_from_directory

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
API_BASE = "https://api.sonexlabs.com/v1"
app = Flask(__name__, static_folder=None)
session = requests.Session()


def api_headers():
    key = os.environ.get("SONEX_API_KEY", "").strip()
    if not key:
        raise RuntimeError("SONEX_API_KEY ಇನ್ನೂ Render ನಲ್ಲಿ ಸೇರಿಸಿಲ್ಲ.")
    return {"Authorization": "Bearer " + key}


def extract_voices(payload):
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("data", "voices", "items"):
            if isinstance(payload.get(key), list):
                return payload[key]
    return []


@app.get("/")
def home():
    return send_from_directory(BASE_DIR, "index.html")


@app.get("/api/health")
def health():
    return jsonify({"ok": True, "api_key_configured": bool(os.environ.get("SONEX_API_KEY", "").strip())})


@app.get("/api/voices")
def voices():
    try:
        r = session.get(API_BASE + "/voices", headers=api_headers(), timeout=30)
        if r.status_code >= 400:
            return jsonify({"error": "Voice ಪಟ್ಟಿಯನ್ನು ಪಡೆಯಲು API ವಿಫಲವಾಗಿದೆ. Dashboard/API key ಪರಿಶೀಲಿಸಿ."}), r.status_code
        items = extract_voices(r.json())
        # Only send safe public metadata to the browser; never expose the API key.
        safe = []
        for v in items:
            if not isinstance(v, dict):
                continue
            safe.append({
                "id": str(v.get("id", "")),
                "name": str(v.get("name", "")),
                "gender": str(v.get("gender", "")).lower(),
                "language": str(v.get("language", "")),
                "languages": v.get("languages", []) if isinstance(v.get("languages", []), list) else []
            })
        return jsonify({"voices": safe})
    except RuntimeError as e:
        return jsonify({"error": str(e)}), 503
    except (requests.RequestException, ValueError):
        return jsonify({"error": "Sonex API ಸಂಪರ್ಕಿಸಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ. ಸ್ವಲ್ಪ ಸಮಯದ ನಂತರ ಪ್ರಯತ್ನಿಸಿ."}), 502


def voice_matches_language(v, language):
    values = [str(v.get("language", ""))] + [str(x) for x in (v.get("languages") or [])]
    joined = " ".join(values).lower()
    if language == "kn-IN":
        return "kannada" in joined
    return "english" in joined


@app.post("/api/speech")
def speech():
    data = request.get_json(silent=True) or {}
    text = str(data.get("text", "")).strip()
    language = str(data.get("language", "kn-IN"))
    gender = str(data.get("gender", "female")).lower()
    if not text:
        return jsonify({"error": "ದಯವಿಟ್ಟು ಪಠ್ಯ ನಮೂದಿಸಿ."}), 400
    if len(text) > 5000:
        return jsonify({"error": "ಒಂದು ವಿನಂತಿಗೆ ಗರಿಷ್ಠ 5,000 ಅಕ್ಷರಗಳು ಮಾತ್ರ."}), 400
    if language not in ("kn-IN", "en-IN", "en-US"):
        return jsonify({"error": "ಆಯ್ಕೆ ಮಾಡಿದ ಭಾಷೆ ಬೆಂಬಲಿತವಲ್ಲ."}), 400
    if gender not in ("female", "male"):
        return jsonify({"error": "Female ಅಥವಾ Male ಆಯ್ಕೆಮಾಡಿ."}), 400
    try:
        r = session.get(API_BASE + "/voices", headers=api_headers(), timeout=30)
        r.raise_for_status()
        available = extract_voices(r.json())
        matches = [v for v in available if isinstance(v, dict)
                   and str(v.get("gender", "")).lower() == gender
                   and voice_matches_language(v, language)
                   and v.get("id")]
        if not matches:
            lang_name = "ಕನ್ನಡ" if language == "kn-IN" else "ಇಂಗ್ಲಿಷ್"
            gender_name = "ಮಹಿಳಾ" if gender == "female" else "ಪುರುಷ"
            return jsonify({"error": f"ನಿಮ್ಮ Sonex workspace ನಲ್ಲಿ {lang_name} {gender_name} ಧ್ವನಿ ಲಭ್ಯವಿಲ್ಲ. Dashboard ನ Voices ಪಟ್ಟಿಯಲ್ಲಿ ಲಭ್ಯವಿರುವ ಧ್ವನಿಗಳನ್ನು ಪರಿಶೀಲಿಸಿ."}), 400
        voice_id = str(matches[0]["id"])
        try:
            speed = float(data.get("speed", 1.0))
        except (TypeError, ValueError):
            speed = 1.0
        speed = max(0.5, min(2.0, speed))
        payload = {"text": text, "voice_id": voice_id, "language": "auto", "speed": speed, "output_format": "mp3"}
        audio = session.post(API_BASE + "/speech", headers={**api_headers(), "Content-Type": "application/json"}, json=payload, timeout=120)
        if audio.status_code >= 400:
            return jsonify({"error": "Sonex TTS ದೋಷ (HTTP " + str(audio.status_code) + "). API balance ಮತ್ತು key ಪರಿಶೀಲಿಸಿ."}), audio.status_code
        if audio.headers.get("X-Voice-Fallback", "false").lower() == "true":
            return jsonify({"error": "ಆಯ್ಕೆ ಮಾಡಿದ voice ಗುರುತಿಸಲಾಗಲಿಲ್ಲ. Voice ಪಟ್ಟಿಯನ್ನು ಪರಿಶೀಲಿಸಿ."}), 502
        return Response(audio.content, mimetype="audio/mpeg", headers={
            "Content-Disposition": "inline; filename=BE-Studios-Voice.mp3",
            "Cache-Control": "no-store"
        })
    except RuntimeError as e:
        return jsonify({"error": str(e)}), 503
    except requests.RequestException:
        return jsonify({"error": "Sonex API ಸಂಪರ್ಕ ದೋಷ. ಇಂಟರ್ನೆಟ್ ಅಥವಾ API ಸೇವೆ ಪರಿಶೀಲಿಸಿ."}), 502
    except ValueError:
        return jsonify({"error": "Sonex API ಯಿಂದ ಸರಿಯಾದ voice ಮಾಹಿತಿ ಸಿಗಲಿಲ್ಲ."}), 502


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False)
