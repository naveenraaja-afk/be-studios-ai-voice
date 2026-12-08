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
        raise RuntimeError("SONEX_API_KEY à²…à²¨à³à²¨à³ Render Environment à²¨à²²à³à²²à²¿ à²¸à³‡à²°à²¿à²¸à²¿à²²à³à²².")
    return {"Authorization": "Bearer " + key}


def get_voice_list():
    response = session.get(API_BASE + "/voices", headers=api_headers(), timeout=30)
    response.raise_for_status()
    payload = response.json()
    # Sonex currently documents a direct JSON array; accept common wrappers too.
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for field in ("data", "voices", "items"):
            if isinstance(payload.get(field), list):
                return payload[field]
    raise ValueError("Sonex API à²¯à²¿à²‚à²¦ voice list à²¸à²°à²¿à²¯à²¾à²¦ à²°à³‚à²ªà²¦à²²à³à²²à²¿ à²¬à²‚à²¦à²¿à²²à³à²².")


@app.get("/")
def home():
    return send_from_directory(BASE_DIR, "index.html")


@app.get("/api/health")
def health():
    return jsonify({
        "ok": True,
        "api_key_configured": bool(os.environ.get("SONEX_API_KEY", "").strip())
    })


@app.get("/api/voices")
def voices():
    try:
        available = get_voice_list()
        safe = []
        for voice in available:
            if not isinstance(voice, dict):
                continue
            safe.append({
                "id": str(voice.get("id", "")),
                "name": str(voice.get("name", "")),
                "gender": str(voice.get("gender", "unknown")).lower(),
                "language": str(voice.get("language", "")),
                "languages": voice.get("languages", []) if isinstance(voice.get("languages", []), list) else []
            })
        return jsonify({"voices": safe})
    except RuntimeError as error:
        return jsonify({"error": str(error)}), 503
    except requests.HTTPError as error:
        status = error.response.status_code if error.response is not None else 502
        return jsonify({"error": "Sonex voice list à²ªà²¡à³†à²¯à²²à³ à²¸à²¾à²§à³à²¯à²µà²¾à²—à²²à²¿à²²à³à²² (HTTP " + str(status) + "). API key à²ªà²°à²¿à²¶à³€à²²à²¿à²¸à²¿."}), status
    except (requests.RequestException, ValueError):
        return jsonify({"error": "Sonex API à²¸à²‚à²ªà²°à³à²•à²¿à²¸à²²à³ à²…à²¥à²µà²¾ voice list à²“à²¦à²²à³ à²¸à²¾à²§à³à²¯à²µà²¾à²—à²²à²¿à²²à³à²²."}), 502


@app.post("/api/speech")
def speech():
    data = request.get_json(silent=True) or {}
    text = str(data.get("text", "")).strip()
    language = str(data.get("language", "kn-IN"))
    gender = str(data.get("gender", "female")).lower()

    if not text:
        return jsonify({"error": "à²¦à²¯à²µà²¿à²Ÿà³à²Ÿà³ à²ªà² à³à²¯ à²¨à²®à³‚à²¦à²¿à²¸à²¿."}), 400
    if len(text) > 5000:
        return jsonify({"error": "à²’à²‚à²¦à³ à²µà²¿à²¨à²‚à²¤à²¿à²—à³† à²—à²°à²¿à²·à³à²  5,000 à²…à²•à³à²·à²°à²—à²³à³ à²®à²¾à²¤à³à²°."}), 400
    if language not in ("kn-IN", "en-IN", "en-US"):
        return jsonify({"error": "à²†à²¯à³à²•à³† à²®à²¾à²¡à²¿à²¦ à²­à²¾à²·à³† à²¬à³†à²‚à²¬à²²à²¿à²¤à²µà²²à³à²²."}), 400
    if gender not in ("female", "male"):
        return jsonify({"error": "Female à²…à²¥à²µà²¾ Male à²†à²¯à³à²•à³†à²®à²¾à²¡à²¿."}), 400

    try:
        available = get_voice_list()
        # PÄá¹‡ini detects the language from the text. Do NOT filter voices by
        # language: a voice can speak supported languages beyond its recorded accent.
        matches = [voice for voice in available
                   if isinstance(voice, dict)
                   and str(voice.get("gender", "")).lower() == gender
                   and voice.get("id")]
        if not matches:
            gender_label = "à²®à²¹à²¿à²³à²¾" if gender == "female" else "à²ªà³à²°à³à²·"
            return jsonify({
                "error": "à²¨à²¿à²®à³à²® Sonex workspace à²¨à²²à³à²²à²¿ " + gender_label + " à²§à³à²µà²¨à²¿ à²²à²­à³à²¯à²µà²¿à²²à³à²². Sonex Dashboard à²¨ Voices à²ªà²Ÿà³à²Ÿà²¿à²¯à²¨à³à²¨à³ à²ªà²°à²¿à²¶à³€à²²à²¿à²¸à²¿."
            }), 400

        voice_id = str(matches[0]["id"])
        try:
            speed = float(data.get("speed", 1.0))
        except (TypeError, ValueError):
            speed = 1.0
        speed = max(0.5, min(2.0, speed))

        # Sonex documentation: language is auto-detected; output_format mp3
        # returns raw MP3 bytes. The language selector remains in the UI to
        # guide users, but the API detects it from the actual text.
        payload = {
            "text": text,
            "voice_id": voice_id,
            "language": "auto",
            "speed": speed,
            "output_format": "mp3"
        }
        audio = session.post(
            API_BASE + "/speech",
            headers={**api_headers(), "Content-Type": "application/json"},
            json=payload,
            timeout=120
        )
        if audio.status_code >= 400:
            detail = "Sonex TTS à²¦à³‹à²· (HTTP " + str(audio.status_code) + ")."
            if audio.status_code == 402:
                detail += " à²‰à²šà²¿à²¤ à²•à³à²°à³†à²¡à²¿à²Ÿà³ à²…à²¥à²µà²¾ balance à²ªà²°à²¿à²¶à³€à²²à²¿à²¸à²¿."
            elif audio.status_code == 401:
                detail += " API key à²¸à²°à²¿à²¯à²¿à²¦à³†à²¯à³‡ à²ªà²°à²¿à²¶à³€à²²à²¿à²¸à²¿."
            return jsonify({"error": detail}), audio.status_code

        if audio.headers.get("X-Voice-Fallback", "false").lower() == "true":
            return jsonify({"error": "à²†à²¯à³à²•à³† à²®à²¾à²¡à²¿à²¦ à²§à³à²µà²¨à²¿ à²—à³à²°à³à²¤à²¿à²¸à²²à³à²ªà²Ÿà³à²Ÿà²¿à²²à³à²². Sonex Voices à²ªà²Ÿà³à²Ÿà²¿à²¯à²¨à³à²¨à³ à²ªà²°à²¿à²¶à³€à²²à²¿à²¸à²¿."}), 502

        return Response(audio.content, mimetype="audio/mpeg", headers={
            "Content-Disposition": "inline; filename=BE-Studios-Voice.mp3",
            "Cache-Control": "no-store"
        })
    except RuntimeError as error:
        return jsonify({"error": str(error)}), 503
    except requests.HTTPError as error:
        status = error.response.status_code if error.response is not None else 502
        return jsonify({"error": "Sonex API à²¦à³‹à²· (HTTP " + str(status) + ")."}), status
    except requests.RequestException:
        return jsonify({"error": "Sonex API à²¸à²‚à²ªà²°à³à²• à²¦à³‹à²·. à²‡à²‚à²Ÿà²°à³à²¨à³†à²Ÿà³ à²…à²¥à²µà²¾ API à²¸à³‡à²µà³† à²ªà²°à²¿à²¶à³€à²²à²¿à²¸à²¿."}), 502
    except ValueError:
        return jsonify({"error": "Sonex API à²¯à²¿à²‚à²¦ à²¸à²°à²¿à²¯à²¾à²¦ voice à²®à²¾à²¹à²¿à²¤à²¿ à²¸à²¿à²—à²²à²¿à²²à³à²²."}), 502


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False)
