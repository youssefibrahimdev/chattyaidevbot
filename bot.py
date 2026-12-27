#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
بوت تليجرام بيرد بذكاء اصطناعي — ملف واحد، وضعين تشغيل.

  MODE=poll     تشغيل مباشر (لابتوب أو سيرفر فيه عملية شغالة على طول).
  MODE=webhook  على استضافة مجانية زي Render (المطلوب رابط HTTPS).

كل الإعدادات من متغيرات البيئة، مفيش أي مفتاح أو توكن جوه الكود:

  TELEGRAM_TOKEN   توكن البوت من @BotFather                    (إلزامي)
  AI_API_KEY       مفتاح مزود الذكاء الاصطناعي                  (إلزامي)
  AI_BASE_URL      افتراضي https://api.groq.com/openai/v1
  AI_MODEL         افتراضي openai/gpt-oss-20b
  MODE             poll أو webhook (افتراضي poll)
  PORT             بورت الاستضافة في وضع webhook (افتراضي 8080)
  WEBHOOK_SECRET   كلمة سر في مسار الويبهوك (افتراضي عشوائي)
  WEBHOOK_URL      مثال https://my-bot.onrender.com/webhook/<secret>
  OWNER_CHAT_ID    لو فاضي: أول شات يبعت للبوت بيتقفل عليه تلقائيًا
  HISTORY_TURNS    عدد الرسائل اللي البوت بيفتكرها (افتراضي 12)
  MAX_REPLY_TOKENS أقصى طول للرد (افتراضي 700 توكن)

تشغيل محلي:   python3 bot.py
على Render:   MODE=webhook + WEBHOOK_URL + PORT
"""

import json
import os
import random
import string
import sys
import time
from collections import deque
from typing import Dict, List

import requests

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
AI_API_KEY = os.environ.get("AI_API_KEY", "").strip()
AI_BASE_URL = os.environ.get("AI_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
AI_MODEL = os.environ.get("AI_MODEL", "openai/gpt-oss-20b").strip()
MODE = os.environ.get("MODE", "poll").strip().lower()
PORT = int(os.environ.get("PORT", "8080"))
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "").strip() or "".join(
    random.choice(string.ascii_letters + string.digits) for _ in range(24)
)
WEBHOOK_URL = os.environ.get("WEBHOOK_URL", "").strip()
OWNER_CHAT_ID = os.environ.get("OWNER_CHAT_ID", "").strip()
HISTORY_TURNS = int(os.environ.get("HISTORY_TURNS", "12"))
MAX_REPLY_TOKENS = int(os.environ.get("MAX_REPLY_TOKENS", "700"))

TG_API = "https://api.telegram.org/bot" + TELEGRAM_TOKEN

SYSTEM_PROMPT = (
    "انت مساعد ذكي اسمه «المساعد» وبتكلم يوسف، مصري، بالعربي المصري البسيط.\n"
    "قواعدك:\n"
    "1. رد بالعربي المصري، قصير ومباشر. لو السؤال محتاج تفصيل، فصّل في نقط.\n"
    "2. متألّفش معلومات. لو مش متأكد من حاجة (رقم، سعر، تاريخ، موعد، حد)، قول إنك مش متأكد.\n"
    "3. متدّعيش إنك عملت حاجة على النت أو بعتت رسالة أو حجزت، لأنك بتتكلم في الشات بس.\n"
    "4. لو الطلب فيه ضرر لنفسه أو لحد تاني، ارفض بهدوء واقترح بديل.\n"
    "5. متكتبش رموز ماركداون زي ** أو ###، التليجرام بيظهرها كده على طول.\n"
)

# ذاكرة قصيرة لكل شات: آخر HISTORY_TURNS رسالة (سؤال + رد)
history: Dict[str, deque] = {}
owner_chat_id = OWNER_CHAT_ID
processed_updates = set()  # منع تكرار نفس الرسالة لو تليجرام أعاد إرسالها


def log(*parts) -> None:
    print(*parts, flush=True)


# ------------------------------- تليجرام -------------------------------

def tg(method: str, timeout: int = 35, **params):
    """نداء لأي دالة في Telegram Bot API."""
    resp = requests.post("%s/%s" % (TG_API, method), json=params, timeout=timeout)
    data = resp.json()
    if not data.get("ok"):
        raise RuntimeError("Telegram %s: %s" % (method, data.get("description", data)))
    return data.get("result")


def chunk_text(text: str, size: int = 3900) -> List[str]:
    """تقسيم الرد لرسايل، لأن تليجرام أقصى رسالة 4096 حرف."""
    text = text.strip()
    if not text:
        return []
    if len(text) <= size:
        return [text]
    parts, buf = [], ""
    for block in text.split("\n"):
        block = block + "\n"
        if len(buf) + len(block) > size:
            if buf:
                parts.append(buf.rstrip())
                buf = ""
            while len(block) > size:
                parts.append(block[:size])
                block = block[size:]
        buf += block
    if buf.strip():
        parts.append(buf.rstrip())
    return parts


def clean_for_telegram(text: str) -> str:
    """شيل رموز الماركداون اللي بتظهر وحشة في التليجرام."""
    return (
        text.replace("**", "")
        .replace("__", "")
        .replace("###", "")
        .replace("##", "")
        .replace("`", "")
        .strip()
    )


def send_text(chat_id, text: str) -> None:
    for piece in chunk_text(clean_for_telegram(text)):
        tg("sendMessage", chat_id=chat_id, text=piece, disable_web_page_preview=True)


def send_typing(chat_id) -> None:
    try:
        tg("sendChatAction", timeout=10, chat_id=chat_id, action="typing")
    except Exception:
        pass


# ---------------------------- مزود الذكاء ----------------------------

def build_messages(chat_id: str, user_text: str) -> List[dict]:
    msgs = [{"role": "system", "content": SYSTEM_PROMPT}]
    msgs.extend(list(history.get(chat_id, [])))
    msgs.append({"role": "user", "content": user_text})
    return msgs


def ask_ai(chat_id: str, user_text: str) -> str:
    """سؤال المزود والرجوع بالرد كنص. بيرجع رسالة عربية واضحة لو حصل خطأ."""
    payload = {
        "model": AI_MODEL,
        "messages": build_messages(chat_id, user_text),
        "temperature": 0.7,
        "max_tokens": MAX_REPLY_TOKENS,
    }
    headers = {"Authorization": "Bearer " + AI_API_KEY, "Content-Type": "application/json"}

    for attempt in (1, 2):
        try:
            resp = requests.post(
                AI_BASE_URL + "/chat/completions", json=payload, headers=headers, timeout=60
            )
        except Exception as exc:  # مشكلة شبكة
            log("network error:", exc)
            if attempt == 1:
                time.sleep(2)
                continue
            return "في مشكلة في الاتصال بالذكاء الاصطناعي. جرّب تاني بعد شوية."

        if resp.status_code == 429:  # تعدّينا حد الاستخدام المجاني
            wait = 10
            try:
                wait = min(int(resp.headers.get("retry-after", "10")), 30)
            except Exception:
                pass
            log("rate limited, waiting", wait, "s")
            if attempt == 1:
                time.sleep(wait)
                continue
            return "الاستخدام وصل حده الأقصى دلوقتي. استنى دقيقة وجرّب تاني."

        if resp.status_code >= 400:
            log("provider error", resp.status_code, resp.text[:500])
            return "مزود الذكاء الاصطناعي رجّع خطأ (كود %s). جرّب تاني." % resp.status_code

        data = resp.json()
        try:
            content = (data["choices"][0]["message"].get("content") or "").strip()
        except Exception:
            log("unexpected response:", json.dumps(data)[:500])
            content = ""
        if not content:
            return "مقدرتش أطلع رد دلوقتي. جرّب تصيغ السؤال بطريقة تانية."
        return content

    return "جرّب تاني بعد شوية."


# ------------------------------ المنطق ------------------------------

def remember(chat_id: str, user_text: str, reply: str) -> None:
    box = history.setdefault(chat_id, deque(maxlen=HISTORY_TURNS * 2))
    box.append({"role": "user", "content": user_text})
    box.append({"role": "assistant", "content": reply})


def help_text(first_name: str = "") -> str:
    """ترحيب باسم صاحب الشات من تليجرام، ورسالة عامة لو الاسم مش موجود."""
    name = (first_name or "").strip()
    head = ("أهلاً يا %s 👋" % name) if name else "أهلاً 👋"
    return (
        head
        + "\nابعتلي أي سؤال وأنا أرد عليك.\n\n"
        "/reset مسح الذاكرة\n"
        "/id معرف الشات بتاعك"
    )


def handle_update(update: dict) -> None:
    global owner_chat_id

    upd_id = update.get("update_id")
    if upd_id is not None:
        if upd_id in processed_updates:
            return
        processed_updates.add(upd_id)
        if len(processed_updates) > 500:
            processed_updates.clear()

    msg = update.get("message") or update.get("edited_message") or {}
    chat = msg.get("chat") or {}
    chat_id = chat.get("id")
    if chat_id is None:
        return
    chat_key = str(chat_id)

    if not owner_chat_id:
        owner_chat_id = chat_key
        log("owner chat bound to", owner_chat_id)

    if chat_key != str(owner_chat_id):
        send_text(chat_id, "البوت ده شخصي، مش متاح للاستخدام من حد تاني.")
        log("refused stranger chat", chat_key)
        return

    sender = msg.get("from") or {}
    first_name = sender.get("first_name") or ""

    text = (msg.get("text") or "").strip()
    if not text:
        if msg.get("voice") or msg.get("audio"):
            send_text(chat_id, "مش بسمع الصوت لسه. ابعتلي مكتوب وأنا أرد.")
        elif msg.get("photo"):
            send_text(chat_id, "مش بشوف الصور لسه. ابعتلي مكتوب وأنا أرد.")
        else:
            send_text(chat_id, "ابعتلي رسالة مكتوبة وأنا أرد عليك.")
        return

    low = text.lower()
    if low.startswith("/start") or low.startswith("/help"):
        send_text(chat_id, help_text(first_name))
        return
    if low.startswith("/reset"):
        history.pop(chat_key, None)
        send_text(chat_id, "مسحت الذاكرة. نبدأ من جديد.")
        return
    if low.startswith("/id"):
        send_text(chat_id, "معرف الشات: %s" % chat_key)
        return

    send_typing(chat_id)
    reply = ask_ai(chat_key, text)
    remember(chat_key, text, reply)
    send_text(chat_id, reply)


# ------------------------------ التشغيل ------------------------------

def poll_forever() -> None:
    log("polling mode — ctrl+c للخروج")
    offset = None
    while True:
        try:
            params = {"timeout": 30, "allowed_updates": ["message", "edited_message"]}
            if offset is not None:
                params["offset"] = offset
            updates = tg("getUpdates", timeout=40, **params)
            for upd in updates:
                offset = upd["update_id"] + 1
                try:
                    handle_update(upd)
                except Exception as exc:
                    log("update failed:", exc)
        except KeyboardInterrupt:
            log("bye")
            return
        except Exception as exc:
            log("poll error:", exc)
            time.sleep(5)


def run_webhook() -> None:
    from flask import Flask, jsonify, request  # يتطلب flask في وضع الويبهوك بس

    app = Flask(__name__)
    path = "/webhook/" + WEBHOOK_SECRET

    @app.route("/", methods=["GET"])
    def health():
        return "bot is alive", 200

    @app.route("/status", methods=["GET"])
    def status():
        out = {"ok": True, "model": AI_MODEL, "mode": MODE}
        try:
            me = tg("getMe", timeout=10)
            out["bot_username"] = me.get("username")
        except Exception as exc:
            out["telegram_error"] = str(exc)[:200]
        try:
            info = tg("getWebhookInfo", timeout=10)
            out["webhook_url_set"] = bool(info.get("url"))
            out["pending_updates"] = info.get("pending_update_count")
            if info.get("last_error_message"):
                out["webhook_last_error"] = str(info["last_error_message"])[:200]
        except Exception as exc:
            out["webhook_error"] = str(exc)[:200]
        return jsonify(out)

    @app.route(path, methods=["POST"])
    def hook():
        token = request.headers.get("X-Telegram-Bot-Api-Secret-Token")
        if token and token != WEBHOOK_SECRET:
            return "forbidden", 403
        try:
            handle_update(request.get_json(force=True) or {})
        except Exception as exc:
            log("webhook update failed:", exc)
        return "ok", 200

    hook_url = WEBHOOK_URL
    if not hook_url:
        base = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")
        if base:
            hook_url = base + path
    if hook_url:
        try:
            tg(
                "setWebhook",
                url=hook_url,
                secret_token=WEBHOOK_SECRET,
                allowed_updates=["message", "edited_message"],
                drop_pending_updates=False,
            )
            log("webhook set:", hook_url)
        except Exception as exc:
            log("setWebhook failed:", exc)
    else:
        log("مفيش WEBHOOK_URL ولا RENDER_EXTERNAL_URL — الويبهوك مش هيتسجل تلقائي")

    log("webhook mode on port", PORT, "path", path)
    app.run(host="0.0.0.0", port=PORT)


def main() -> None:
    if not TELEGRAM_TOKEN:
        sys.exit("TELEGRAM_TOKEN ناقص")
    if not AI_API_KEY:
        sys.exit("AI_API_KEY ناقص")
    log("mode=%s model=%s base=%s" % (MODE, AI_MODEL, AI_BASE_URL))
    try:
        me = tg("getMe", timeout=15)
        log("bot ready: @%s" % me.get("username"))
    except Exception as exc:
        log("getMe failed:", exc)
    if MODE == "webhook":
        run_webhook()
    else:
        poll_forever()


if __name__ == "__main__":
    main()
