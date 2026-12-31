from flask import Flask, request, jsonify
import os, json, urllib.request, urllib.parse
from datetime import datetime

app = Flask(__name__)

# ========================================
# 🔴 কনফিগারেশন
# ========================================
API_KEY    = os.environ.get("API_KEY", "mySecretKey_12345")
BOT_TOKEN  = os.environ.get("BOT_TOKEN", "9124100640:AAHNUkUNtbnXWrghO_esQBCXT2dfPfXh4u4")

# CHAT_ID একাধিক হতে পারে — comma দিয়ে আলাদা করুন
CHAT_ID_RAW = os.environ.get("CHAT_ID", "6818001710,9253866842")
CHAT_IDS    = [c.strip() for c in CHAT_ID_RAW.split(",") if c.strip()]

# Owner = হার্ডকোড করা CHAT_ID গুলো
OWNER_CHAT_IDS = set(CHAT_IDS)

# Access user দের chat id সংরক্ষণ করার ফাইল
ACCESS_FILE = "access_users.json"

LOG_FILE   = "sms_log.json"

# ========================================
# 🔄 Force Update Check Endpoint
# ========================================
@app.route("/version", methods=["GET"])
def app_version():
    return jsonify({
        "latest_version": 2,
        "update_url": "https://github.com/x10payapps-ai/app/raw/refs/heads/main/X10_PAY_1.1.apk",
        "force": True
    })

# ========================================
# 📁 Access user helper
# ========================================
def load_access_users():
    if os.path.exists(ACCESS_FILE):
        try:
            with open(ACCESS_FILE, "r") as f:
                return json.load(f)
        except Exception:
            return []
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
            "added_at": datetime.utcnow().isoformat()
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
    """Owner + Access user সবাই মিলিয়ে recipient list"""
    recipients = list(OWNER_CHAT_IDS)
    for u in load_access_users():
        cid = str(u.get("chat_id", "")).strip()
        if cid and cid not in recipients:
            recipients.append(cid)
    return recipients

# ========================================
# 🔔 Telegram এ message পাঠানোর helper (multi-chat)
# ========================================
def send_telegram(message, chat_id_list=None, reply_markup=None):
    if not BOT_TOKEN:
        print("❌ BOT_TOKEN সেট করা নেই")
        return False

    targets = chat_id_list if chat_id_list else get_all_recipients()
    if not targets:
        print("❌ কোনো CHAT_ID সেট করা নেই")
        return False

    url = "https://api.telegram.org/bot" + BOT_TOKEN + "/sendMessage"
    any_success = False

    for chat_id in targets:
        try:
            payload = {
                "chat_id": chat_id,
                "text": message,
                "parse_mode": "HTML",
                "disable_web_page_preview": "true"
            }
            if reply_markup:
                payload["reply_markup"] = json.dumps(reply_markup)

            data = urllib.parse.urlencode(payload).encode("utf-8")

            req = urllib.request.Request(url, data=data, method="POST")
            with urllib.request.urlopen(req, timeout=15) as resp:
                print(f"✅ Telegram sent to {chat_id}: {resp.status}")
                any_success = True

        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="ignore")
            print(f"❌ Telegram HTTP error for {chat_id}: {e.code} {body}")
        except Exception as e:
            print(f"❌ Telegram error for {chat_id}: {e}")

    return any_success

# ========================================
# 🏠 Home
# ========================================
@app.route("/", methods=["GET"])
def home():
    return "SMS Receiver Server is Running ✅"

# ========================================
# 📩 SMS Receive Endpoint
# ========================================
@app.route("/sms", methods=["POST"])
def receive_sms():
    try:
        key = request.headers.get("X-API-KEY", "")
        if key != API_KEY:
            return jsonify({"status": "error", "msg": "Unauthorized"}), 401

        data = request.get_json(force=True, silent=True) or {}
        data["_received_at"] = datetime.utcnow().isoformat()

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

        print("📩 SMS RECEIVED:", data)

        sms_type   = data.get("type", "unknown")
        sender     = data.get("sender", "")
        user_phone = data.get("user_phone", "") or "Not Set"
        raw        = data.get("raw", "")
        time_str   = datetime.now().strftime("%d-%m-%Y %I:%M:%S %p")

        if sms_type == "bKash":
            emoji, title = "💗", "bKash"
        elif sms_type == "Nagad":
            emoji, title = "🟠", "Nagad"
        elif sms_type == "Rocket":
            emoji, title = "🚀", "Rocket"
        else:
            emoji, title = "📨", "Unknown"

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
        print("Error:", e)
        return jsonify({"status": "error", "msg": str(e)}), 500

# ========================================
# 📜 Logs দেখার endpoint
# ========================================
@app.route("/logs", methods=["GET"])
def get_logs():
    if not os.path.exists(LOG_FILE):
        return jsonify([])
    with open(LOG_FILE) as f:
        return jsonify(json.load(f))

# ========================================
# 🤖 Telegram Test endpoint (manual trigger)
# ========================================
@app.route("/test-telegram", methods=["GET"])
def test_telegram():
    ok = send_telegram("✅ Test message from SMS Receiver Server!")
    return jsonify({
        "status": "ok" if ok else "error",
        "chat_ids": get_all_recipients()
    })

# ========================================
# 🔘 Telegram Webhook — Button & Access Handle
# ========================================
@app.route("/telegram-webhook", methods=["POST"])
def telegram_webhook():
    update = request.get_json(force=True, silent=True) or {}

    # Button click (callback_query) handle
    if "callback_query" in update:
        cq = update["callback_query"]
        chat_id = str(cq.get("from", {}).get("id", ""))
        username = cq.get("from", {}).get("username", "") or cq.get("from", {}).get("first_name", "")
        callback_id = cq.get("id")
        callback_data = cq.get("data", "")

        # শুধু Owner রা button ব্যবহার করতে পারবে
        if chat_id not in OWNER_CHAT_IDS:
            answer_url = f"https://api.telegram.org/bot{BOT_TOKEN}/answerCallbackQuery"
            data = urllib.parse.urlencode({
                "callback_query_id": callback_id,
                "text": "❌ শুধু Owner এই বাটন ব্যবহার করতে পারবে।"
            }).encode("utf-8")
            try:
                urllib.request.urlopen(urllib.request.Request(answer_url, data=data, method="POST"), timeout=10)
            except Exception as e:
                print("answerCallbackQuery error:", e)
            return jsonify({"ok": True})

        # ➕ Add Access User বাটন
        if callback_data == "add_access":
            send_telegram(
                "🔑 <b>Add Access User</b>\n\n"
                "নিচের ফরম্যাটে মেসেজ পাঠান:\n"
                "<code>/addaccess &lt;chat_id&gt; &lt;username&gt;</code>\n\n"
                "উদাহরণ:\n"
                "<code>/addaccess 123456789 john_doe</code>",
                chat_id_list=[chat_id]
            )

        # 📋 List Access Users বাটন
        elif callback_data == "list_access":
            users = load_access_users()
            if not users:
                text = "📋 <b>Access User List</b>\n\nকোনো Access User যোগ করা নেই।"
            else:
                lines = ["📋 <b>Access User List</b>\n"]
                for i, u in enumerate(users, 1):
                    lines.append(
                        f"{i}. 👤 <code>{u.get('username', 'N/A')}</code>\n"
                        f"   🆔 <code>{u.get('chat_id')}</code>"
                    )
                text = "\n".join(lines)
            send_telegram(text, chat_id_list=[chat_id])

        # 🗑 Remove Access User বাটন
        elif callback_data == "remove_access":
            send_telegram(
                "🗑 <b>Remove Access User</b>\n\n"
                "নিচের ফরম্যাটে মেসেজ পাঠান:\n"
                "<code>/removeaccess &lt;chat_id&gt;</code>\n\n"
                "উদাহরণ:\n"
                "<code>/removeaccess 123456789</code>",
                chat_id_list=[chat_id]
            )

        # Answer callback query
        answer_url = f"https://api.telegram.org/bot{BOT_TOKEN}/answerCallbackQuery"
        data = urllib.parse.urlencode({
            "callback_query_id": callback_id,
            "text": "✅ নির্দেশনা পাঠানো হয়েছে"
        }).encode("utf-8")
        try:
            urllib.request.urlopen(urllib.request.Request(answer_url, data=data, method="POST"), timeout=10)
        except Exception as e:
            print("answerCallbackQuery error:", e)

        return jsonify({"ok": True})

    # Text message handle
    message = update.get("message")
    if message:
        chat_id = str(message.get("chat", {}).get("id", ""))
        text = (message.get("text") or "").strip()

        # Owner দের কাছেই শুধু বাটন দেখাবে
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
                "SMS দেখতে ও অ্যাক্সেস ইউজার ম্যানেজ করতে নিচের বাটন ব্যবহার করুন।",
                chat_id_list=[chat_id],
                reply_markup=reply_markup
            )
            return jsonify({"ok": True})

        # Access user যোগ করার কমান্ড (শুধু Owner)
        if chat_id in OWNER_CHAT_IDS and text.startswith("/addaccess"):
            parts = text.split()
            if len(parts) < 3:
                send_telegram(
                    "⚠️ ফরম্যাট ভুল।\n<code>/addaccess &lt;chat_id&gt; &lt;username&gt;</code>",
                    chat_id_list=[chat_id]
                )
                return jsonify({"ok": True})

            target_chat_id = parts[1]
            target_username = " ".join(parts[2:])
            added = add_access_user(target_chat_id, target_username)

            if added:
                send_telegram(
                    f"✅ <b>Access Granted</b>\n"
                    f"👤 Username: <code>{target_username}</code>\n"
                    f"🆔 Chat ID: <code>{target_chat_id}</code>\n"
                    f"এখন থেকে এই ইউজার SMS দেখতে পাবে।",
                    chat_id_list=[chat_id]
                )
            else:
                send_telegram(
                    f"ℹ️ এই Chat ID (<code>{target_chat_id}</code>) আগেই যোগ করা আছে।",
                    chat_id_list=[chat_id]
                )
            return jsonify({"ok": True})

        # Access user remove করার কমান্ড (শুধু Owner)
        if chat_id in OWNER_CHAT_IDS and text.startswith("/removeaccess"):
            parts = text.split()
            if len(parts) < 2:
                send_telegram(
                    "⚠️ ফরম্যাট ভুল।\n<code>/removeaccess &lt;chat_id&gt;</code>",
                    chat_id_list=[chat_id]
                )
                return jsonify({"ok": True})

            target_chat_id = parts[1]
            removed = remove_access_user(target_chat_id)

            if removed:
                send_telegram(
                    f"✅ <b>Access Removed</b>\n"
                    f"🆔 Chat ID: <code>{target_chat_id}</code>\n"
                    f"এই ইউজার আর SMS দেখতে পারবে না।",
                    chat_id_list=[chat_id]
                )
            else:
                send_telegram(
                    f"ℹ️ এই Chat ID (<code>{target_chat_id}</code>) খুঁজে পাওয়া যায়নি।",
                    chat_id_list=[chat_id]
                )
            return jsonify({"ok": True})

        # Access user রা /start দিলে — শুধু welcome, বাটন নেই
        if text.startswith("/start"):
            send_telegram(
                "👋 <b>Welcome!</b>\nআপনি SMS দেখতে পারবেন।",
                chat_id_list=[chat_id]
            )
            return jsonify({"ok": True})

    return jsonify({"ok": True})

# ========================================
# 🚀 Run
# ========================================
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
