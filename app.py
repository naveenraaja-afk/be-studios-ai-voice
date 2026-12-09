import os
import requests
import firebase_admin
from firebase_admin import credentials, auth, firestore
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from flask import Flask, request, jsonify, Response, send_from_directory

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
API_BASE = "https://api.sonexlabs.com/v1"
app = Flask(__name__, static_folder=None)
session = requests.Session()

# Firebase Admin uses the Render Secret File. Never put this JSON in GitHub.
FIREBASE_CREDENTIALS_PATH = "/etc/secrets/firebase-service-account.json"
if not firebase_admin._apps:
    if not os.path.exists(FIREBASE_CREDENTIALS_PATH):
        raise RuntimeError("Firebase Secret File à²¸à²¿à²—à²²à²¿à²²à³à²². Render Secret Files à²ªà²°à²¿à²¶à³€à²²à²¿à²¸à²¿.")
    cred = credentials.Certificate(FIREBASE_CREDENTIALS_PATH)
    firebase_admin.initialize_app(cred)
db = firestore.client()

INDIA_TZ = ZoneInfo("Asia/Kolkata")
FREE_DAILY_LIMIT = 2
PREMIUM_MONTHLY_LIMIT = 500


def api_headers():
    key = os.environ.get("SONEX_API_KEY", "").strip()
    if not key:
        raise RuntimeError("SONEX_API_KEY à²…à²¨à³à²¨à³ Render Environment à²¨à²²à³à²²à²¿ à²¸à³‡à²°à²¿à²¸à²¿à²²à³à²².")
    return {"Authorization": "Bearer " + key}


def get_voice_list():
    response = session.get(API_BASE + "/voices", headers=api_headers(), timeout=30)
    response.raise_for_status()
    payload = response.json()
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for field in ("data", "voices", "items"):
            if isinstance(payload.get(field), list):
                return payload[field]
    raise ValueError("Sonex API à²¯à²¿à²‚à²¦ voice list à²¸à²°à²¿à²¯à²¾à²¦ à²°à³‚à²ªà²¦à²²à³à²²à²¿ à²¬à²‚à²¦à²¿à²²à³à²².")


def get_user_from_request():
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return None
    token = header.split(" ", 1)[1].strip()
    if not token:
        return None
    try:
        decoded = auth.verify_id_token(token, check_revoked=True)
        return decoded
    except Exception:
        return None


def current_period():
    now = datetime.now(INDIA_TZ)
    return now.strftime("%Y-%m-%d")


def quota_doc(uid):
    return db.collection("voice_usage").document(uid)


def reserve_voice(uid):
    """Atomically reserve one generation in Firestore before calling Sonex."""
    ref = quota_doc(uid)
    today = current_period()
    transaction = db.transaction()

    @firestore.transactional
    def _reserve(txn):
        snap = ref.get(transaction=txn)
        data = snap.to_dict() or {}
        plan = data.get("plan", "free")
        if plan == "premium":
            period = now_month_key()
            if data.get("period") != period:
                used = 0
            else:
                used = int(data.get("used", 0))
            if used >= PREMIUM_MONTHLY_LIMIT:
                return False, "à²ˆ à²¤à²¿à²‚à²—à²³ 500 Premium Voice à²®à²¿à²¤à²¿ à²®à³à²—à²¿à²¦à²¿à²¦à³†."
            txn.set(ref, {"plan": "premium", "period": period, "used": used + 1}, merge=True)
            return True, None

        used = int(data.get("used", 0)) if data.get("period") == today else 0
        if used >= FREE_DAILY_LIMIT:
            return False, "à²‡à²‚à²¦à²¿à²¨ 2 à²‰à²šà²¿à²¤ Voice à²¬à²³à²•à³† à²®à³à²—à²¿à²¦à²¿à²¦à³†. Premium à²¯à³‹à²œà²¨à³† à²†à²¯à³à²•à³†à²®à²¾à²¡à²¿."
        txn.set(ref, {"plan": "free", "period": today, "used": used + 1}, merge=True)
        return True, None

    return _reserve(transaction)


def now_month_key():
    return datetime.now(INDIA_TZ).strftime("%Y-%m")


def rollback_voice(uid):
    ref = quota_doc(uid)
    transaction = db.transaction()
    today = current_period()

    @firestore.transactional
    def _rollback(txn):
        snap = ref.get(transaction=txn)
        if not snap.exists:
            return
        data = snap.to_dict() or {}
        if data.get("plan") == "premium":
            if data.get("period") == now_month_key():
                txn.update(ref, {"used": max(0, int(data.get("used", 0)) - 1)})
        elif data.get("period") == today:
            txn.update(ref, {"used": max(0, int(data.get("used", 0)) - 1)})

    _rollback(transaction)


def quota_status(uid):
    data = quota_doc(uid).get().to_dict() or {}
    plan = data.get("plan", "free")
    if plan == "premium":
        period = now_month_key()
        used = int(data.get("used", 0)) if data.get("period") == period else 0
        return {"plan": "premium", "used": used, "limit": PREMIUM_MONTHLY_LIMIT,
                "remaining": max(0, PREMIUM_MONTHLY_LIMIT - used), "period": period}
    today = current_period()
    used = int(data.get("used", 0)) if data.get("period") == today else 0
    return {"plan": "free", "used": used, "limit": FREE_DAILY_LIMIT,
            "remaining": max(0, FREE_DAILY_LIMIT - used), "period": today}


@app.get("/")
def home():
    return send_from_directory(BASE_DIR, "index.html")

@app.get("/terms.html")
def terms():
    return send_from_directory(BASE_DIR, "terms.html")


@app.get("/privacy.html")
def privacy():
    return send_from_directory(BASE_DIR, "privacy.html")


@app.get("/refund.html")
def refund():
    return send_from_directory(BASE_DIR, "refund.html")
@app.get("/api/health")
def health():
    return jsonify({
        "ok": True,
        "api_key_configured": bool(os.environ.get("SONEX_API_KEY", "").strip()),
        "firebase_configured": True
    })


@app.get("/api/me")
def me():
    user = get_user_from_request()
    if not user:
        return jsonify({"error": "à²¦à²¯à²µà²¿à²Ÿà³à²Ÿà³ Login à²®à²¾à²¡à²¿."}), 401
    try:
        return jsonify({"uid": user["uid"], "email": user.get("email", ""),
                        "quota": quota_status(user["uid"])})
    except Exception:
        app.logger.exception("Quota status failed")
        return jsonify({"error": "à²¬à²³à²•à³† à²®à²¿à²¤à²¿ à²ªà²¡à³†à²¯à²²à³ à²¸à²¾à²§à³à²¯à²µà²¾à²—à²²à²¿à²²à³à²²."}), 500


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
    user = get_user_from_request()
    if not user:
        return jsonify({"error": "Voice à²°à²šà²¿à²¸à²²à³ à²®à³Šà²¦à²²à³ Login à²®à²¾à²¡à²¿."}), 401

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

    uid = user["uid"]
    reserved = False
    try:
        allowed, message = reserve_voice(uid)
        if not allowed:
            return jsonify({"error": message, "quota": quota_status(uid)}), 429
        reserved = True

        available = get_voice_list()
        matches = [voice for voice in available
                   if isinstance(voice, dict)
                   and str(voice.get("gender", "")).lower() == gender
                   and voice.get("id")]
        if not matches:
            rollback_voice(uid)
            reserved = False
            gender_label = "à²®à²¹à²¿à²³à²¾" if gender == "female" else "à²ªà³à²°à³à²·"
            return jsonify({"error": "à²¨à²¿à²®à³à²® Sonex workspace à²¨à²²à³à²²à²¿ " + gender_label + " à²§à³à²µà²¨à²¿ à²²à²­à³à²¯à²µà²¿à²²à³à²². Sonex Dashboard à²ªà²°à²¿à²¶à³€à²²à²¿à²¸à²¿."}), 400

        voice_id = str(matches[0]["id"])
        try:
            speed = float(data.get("speed", 1.0))
        except (TypeError, ValueError):
            speed = 1.0
        speed = max(0.5, min(2.0, speed))

        payload = {"text": text, "voice_id": voice_id, "language": "auto",
                   "speed": speed, "output_format": "mp3"}
        audio = session.post(
            API_BASE + "/speech",
            headers={**api_headers(), "Content-Type": "application/json"},
            json=payload,
            timeout=120
        )
        if audio.status_code >= 400:
            rollback_voice(uid)
            reserved = False
            detail = "Sonex TTS à²¦à³‹à²· (HTTP " + str(audio.status_code) + ")."
            if audio.status_code == 402:
                detail += " Sonex balance à²ªà²°à²¿à²¶à³€à²²à²¿à²¸à²¿."
            elif audio.status_code == 401:
                detail += " API key à²ªà²°à²¿à²¶à³€à²²à²¿à²¸à²¿."
            return jsonify({"error": detail}), audio.status_code

        if audio.headers.get("X-Voice-Fallback", "false").lower() == "true":
            rollback_voice(uid)
            reserved = False
            return jsonify({"error": "à²†à²¯à³à²•à³† à²®à²¾à²¡à²¿à²¦ à²§à³à²µà²¨à²¿ à²²à²­à³à²¯à²µà²¿à²²à³à²². Sonex Voices à²ªà²°à²¿à²¶à³€à²²à²¿à²¸à²¿."}), 502

        reserved = False  # successful generation consumes the reserved quota
        return Response(audio.content, mimetype="audio/mpeg", headers={
            "Content-Disposition": "inline; filename=BE-Studios-Voice.mp3",
            "Cache-Control": "no-store"
        })
    except RuntimeError as error:
        if reserved:
            rollback_voice(uid)
        return jsonify({"error": str(error)}), 503
    except requests.RequestException:
        if reserved:
            rollback_voice(uid)
        return jsonify({"error": "Sonex API à²¸à²‚à²ªà²°à³à²• à²¦à³‹à²·. à²‡à²‚à²Ÿà²°à³à²¨à³†à²Ÿà³ à²…à²¥à²µà²¾ API à²¸à³‡à²µà³† à²ªà²°à²¿à²¶à³€à²²à²¿à²¸à²¿."}), 502
    except ValueError:
        if reserved:
            rollback_voice(uid)
        return jsonify({"error": "Sonex API à²¯à²¿à²‚à²¦ à²¸à²°à²¿à²¯à²¾à²¦ voice à²®à²¾à²¹à²¿à²¤à²¿ à²¸à²¿à²—à²²à²¿à²²à³à²²."}), 502
    except Exception:
        if reserved:
            rollback_voice(uid)
        app.logger.exception("Speech generation failed")
        return jsonify({"error": "Voice à²°à²šà²¿à²¸à³à²µà²¾à²— à²¤à²¾à²‚à²¤à³à²°à²¿à²• à²¦à³‹à²· à²‰à²‚à²Ÿà²¾à²—à²¿à²¦à³†."}), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False)
