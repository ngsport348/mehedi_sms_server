from flask import Flask, request, jsonify
import os, json, threading, time
import urllib.request, urllib.parse

app = Flask(__name__)

# ========================================
# 🔴 কনফিগারেশন
# ========================================
API_KEY     = os.environ.get("API_KEY", "mySecretKey_12345")
BOT_TOKEN   = os.environ.get("BOT_TOKEN", "9124100640:AAHNUkUNtbnXWrghO_esQBCXT2dfPfXh4u4")
CHAT_ID_RAW = os.environ.get("CHAT_ID", "6818001710,9253866842")
CHAT_IDS    = [c.strip() for c in CHAT_ID_RAW.split(",") if c.strip()]
OWNER_CHAT_IDS = set(CHAT_IDS)

# Render এ APP_URL Environment variable থাকলে সেটা ব্যবহার করবে, না থাকলে আপনার দেওয়া ডোমেইন
APP_URL = os.environ.get("APP_URL", "https://sms-app.onrender.com").rstrip("/")

ACCESS_FILE = "access_users.json"
LOG_FILE    = "sms_log.json"

# ========================================
# 📁 Access User Management
# ========================================
def load_access_users():
    if os.path.exists(ACCESS_FILE):
        try:
            with open(ACCESS_FILE, "r") as f: return json.load(f)
        except Exception: return []
    return []

def save_access_users(users):
    with open(ACCESS_FILE, "w") as f:
        json.dump(users, f, indent=2, ensure_ascii=False)

def add_access_user(chat_id, username=""):
    users = load_access_users()
    if not any(str(u.get("chat_id")) == str(chat_id) for u in users):
        users.append({
            "chat_id": str(chat_id),
            "username": username,
            "added_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        })
        save_access_users(users)
        return True
    return False

def remove_access_user(chat_id):
    users = load_access_users()
    new_users = [u for u in users if str(u.get("chat_id")) != str(chat_id)]
    if len(new_users) != len(users):
        save_access_users(new_users)
        return True
    return False

def get_all_recipients():
    recipients = list(OWNER_CHAT_IDS)
    for u in load_access_users():
        cid = str(u.get("chat_id", "")).strip()
        if cid and cid not in recipients:
            recipients.append(cid)
    return recipients

# ========================================
# 🔔 Telegram Sender (urllib — কোনো external library লাগবে না)
# ========================================
def tg_post(method, payload):
    """Telegram API এ নিরাপদভাবে POST করার হেল্পার"""
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url, data=data,
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, resp.read().decode("utf-8", errors="ignore")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="ignore")
        return e.code, body
    except Exception as e:
        return 0, str(e)

def send_telegram(message, chat_id_list=None, reply_markup=None):
    if not BOT_TOKEN:
        print("❌ BOT_TOKEN নেই")
        return False

    targets = chat_id_list if chat_id_list else get_all_recipients()
    if not targets:
        print("❌ কোনো recipient নেই")
        return False

    any_success = False
    for chat_id in targets:
        payload = {
            "chat_id": chat_id,
            "text": message,
            "parse_mode": "HTML",
            "disable_web_page_preview": True
        }
        if reply_markup:
            payload["reply_markup"] = reply_markup

        status, body = tg_post("sendMessage", payload)
        if status == 200:
            print(f"✅ Telegram sent to {chat_id}")
            any_success = True
        else:
            print(f"❌ Telegram error {chat_id}: {status} {body}")
    return any_success

def answer_callback(callback_id, text):
    tg_post("answerCallbackQuery", {
        "callback_query_id": callback_id,
        "text": text
    })

# ========================================
# 🔄 AUTO WEBHOOK SETUP (সার্ভার চালু হলেই)
# ========================================
def auto_set_webhook():
    webhook_url = f"{APP_URL}/telegram-webhook"
    print(f"🔄 Setting webhook to: {webhook_url}")
    status, body = tg_post("setWebhook", {"url": webhook_url})
    print(f"🔄 setWebhook response: {status} {body}")

def start_auto_webhook():
    # Render পুরোপুরি চালু হওয়ার জন্য ২ সেকেন্ড delay
    time.sleep(2)
    auto_set_webhook()

# ========================================
# 🏠 Routes
# ========================================
@app.route("/", methods=["GET"])
def home():
    return "SMS Receiver Server is Running ✅"

@app.route("/version", methods=["GET"])
def app_version():
    return jsonify({
        "latest_version": 2,
        "update_url": "https://github.com/x10payapps-ai/app/raw/refs/heads/main/X10_PAY_1.1.apk",
        "force": True
    })

@app.route("/sms", methods=["POST"])
def receive_sms():
    try:
        if request.headers.get("X-API-KEY", "") != API_KEY:
            return jsonify({"status": "error", "msg": "Unauthorized"}), 401

        data = request.get_json(force=True, silent=True) or {}
        data["_received_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

        # Log save
        try:
            logs = []
            if os.path.exists(LOG_FILE):
                with open(LOG_FILE, "r") as f:
                    logs = json.load(f)
            logs.append(data)
            with open(LOG_FILE, "w") as f:
                json.dump(logs[-500:], f, indent=2, ensure_ascii=False)
        except Exception as e:
            print("Log error:", e)

        sms_type   = data.get("type", "unknown")
        sender     = data.get("sender", "")
        user_phone = data.get("user_phone", "") or "Not Set"
        raw        = data.get("raw", "")
        time_str   = time.strftime("%d-%m-%Y %I:%M:%S %p")

        if sms_type == "bKash": emoji, title = "💗", "bKash"
        elif sms_type == "Nagad": emoji, title = "🟠", "Nagad"
        elif sms_type == "Rocket": emoji, title = "🚀", "Rocket"
        else: emoji, title = "📨", "Unknown"

        message = (
            f"{emoji} <b>{title} SMS Received</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"👤 <b>Sender ID:</b> <code>{sender}</code>\n"
            f"⏰ <b>Time:</b> {time_str}\n"
            f"📱 <b>User Number:</b> <code>{user_phone}</code>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"📄 <b>Message:</b>\n"
            f"<code>{raw}</code>"
        )
        send_telegram(message)
        return jsonify({"status": "ok", "data": data}), 200
    except Exception as e:
        return jsonify({"status": "error", "msg": str(e)}), 500

@app.route("/logs", methods=["GET"])
def get_logs():
    if not os.path.exists(LOG_FILE):
        return jsonify([])
    with open(LOG_FILE) as f:
        return jsonify(json.load(f))

@app.route("/test-telegram", methods=["GET"])
def test_telegram():
    ok = send_telegram("✅ Test message from SMS Receiver Server!")
    return jsonify({"status": "ok" if ok else "error", "chat_ids": get_all_recipients()})

# ========================================
# 🤖 Telegram Webhook
# ========================================
@app.route("/telegram-webhook", methods=["POST"])
def telegram_webhook():
    update = request.get_json(force=True, silent=True) or {}
    print("📥 UPDATE:", json.dumps(update, ensure_ascii=False)[:500])

    # ১. বাটন ক্লিক (callback_query)
    if "callback_query" in update:
        cq = update["callback_query"]
        chat_id = str(cq.get("from", {}).get("id", ""))
        callback_id = cq.get("id")
        cb_data = cq.get("data", "")

        if chat_id not in OWNER_CHAT_IDS:
            answer_callback(callback_id, "❌ শুধু Owner এই বাটন ব্যবহার করতে পারবে।")
            return jsonify({"ok": True})

        if cb_data == "add_access":
            send_telegram(
                "🔑 <b>Add Access User</b>\n\n"
                "ফরম্যাট:\n<code>/addaccess &lt;chat_id&gt; &lt;username&gt;</code>\n\n"
                "উদাহরণ:\n<code>/addaccess 123456789 john_doe</code>",
                chat_id_list=[chat_id]
            )
            answer_callback(callback_id, "✅ নির্দেশনা পাঠানো হয়েছে")

        elif cb_data == "list_access":
            users = load_access_users()
            if not users:
                text = "📋 <b>Access User List</b>\n\nকোনো Access User যোগ করা নেই।"
            else:
                lines = ["📋 <b>Access User List</b>\n"]
                for i, u in enumerate(users, 1):
                    lines.append(
                        f"{i}. 👤 <code>{u.get('username','N/A')}</code>\n"
                        f"   🆔 <code>{u.get('chat_id')}</code>"
                    )
                text = "\n".join(lines)
            send_telegram(text, chat_id_list=[chat_id])
            answer_callback(callback_id, "✅ লিস্ট পাঠানো হয়েছে")

        elif cb_data == "remove_access":
            send_telegram(
                "🗑 <b>Remove Access User</b>\n\n"
                "ফরম্যাট:\n<code>/removeaccess &lt;chat_id&gt;</code>\n\n"
                "উদাহরণ:\n<code>/removeaccess 123456789</code>",
                chat_id_list=[chat_id]
            )
            answer_callback(callback_id, "✅ নির্দেশনা পাঠানো হয়েছে")

        return jsonify({"ok": True})

    # ২. টেক্সট মেসেজ
    message = update.get("message")
    if message:
        chat_id = str(message.get("chat", {}).get("id", ""))
        text = (message.get("text") or "").strip()
        print(f"💬 MSG from {chat_id}: {text}")

        # Owner হলে /start -> বাটন
        if chat_id in OWNER_CHAT_IDS and text.startswith("/start"):
            reply_markup = {
                "inline_keyboard": [
                    [{"text": "➕ Add Access User", "callback_data": "add_access"}],
                    [{"text": "📋 List Access Users", "callback_data": "list_access"}],
                    [{"text": "🗑 Remove Access User", "callback_data": "remove_access"}]
                ]
            }
            send_telegram(
                "👋 <b>Welcome Owner!</b>\n"
                "নিচের বাটন ব্যবহার করে Access User ম্যানেজ করুন:",
                chat_id_list=[chat_id],
                reply_markup=reply_markup
            )
            return jsonify({"ok": True})

        # Owner হলে /addaccess
        if chat_id in OWNER_CHAT_IDS and text.startswith("/addaccess"):
            parts = text.split()
            if len(parts) < 3:
                send_telegram(
                    "⚠️ ফরম্যাট ভুল।\n<code>/addaccess &lt;chat_id&gt; &lt;username&gt;</code>",
                    chat_id_list=[chat_id]
                )
                return jsonify({"ok": True})

            target_id = parts[1]
            target_name = " ".join(parts[2:])
            if add_access_user(target_id, target_name):
                send_telegram(
                    f"✅ <b>Access Granted</b>\n"
                    f"👤 Username: <code>{target_name}</code>\n"
                    f"🆔 Chat ID: <code>{target_id}</code>",
                    chat_id_list=[chat_id]
                )
            else:
                send_telegram(
                    f"ℹ️ এই Chat ID (<code>{target_id}</code>) আগেই যোগ করা আছে।",
                    chat_id_list=[chat_id]
                )
            return jsonify({"ok": True})

        # Owner হলে /removeaccess
        if chat_id in OWNER_CHAT_IDS and text.startswith("/removeaccess"):
            parts = text.split()
            if len(parts) < 2:
                send_telegram(
                    "⚠️ ফরম্যাট ভুল।\n<code>/removeaccess &lt;chat_id&gt;</code>",
                    chat_id_list=[chat_id]
                )
                return jsonify({"ok": True})

            target_id = parts[1]
            if remove_access_user(target_id):
                send_telegram(
                    f"✅ <b>Access Removed</b>\n🆔 Chat ID: <code>{target_id}</code>",
                    chat_id_list=[chat_id]
                )
            else:
                send_telegram(
                    f"ℹ️ এই Chat ID (<code>{target_id}</code>) খুঁজে পাওয়া যায়নি।",
                    chat_id_list=[chat_id]
                )
            return jsonify({"ok": True})

        # অন্য কেউ /start দিলে
        if text.startswith("/start"):
            send_telegram(
                "👋 <b>Welcome!</b>\nআপনি SMS দেখতে পারবেন।",
                chat_id_list=[chat_id]
            )
            return jsonify({"ok": True})

    return jsonify({"ok": True})

# ========================================
# 🚀 Startup — Webhook অটো সেট
# ========================================
threading.Thread(target=start_auto_webhook, daemon=True).start()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
