from flask import Flask, request, jsonify
import requests
import sys
from firebase_helper import get_all_items,save_order
from flask_cors import CORS


app = Flask(__name__)
CORS(app)
CORS(app, origins=["http://localhost:3000"])

user_sessions = {}

ACCESS_TOKEN = "EAAX9TZA1odcABPH2gL32YP89RchoxsuZBPZBQ2JyV3CoKGGsjQyhrdvtqixNR4Yk1ASmEN11A5uXva9sT8oHKJ5MyaUum5J09aZCrHUIj1S1f9YvbSCbtzREAQE4QfPV8kYESMo1NdazvslVIMsL7apfe2aQkYWRWQTZB08UIm1ZB7tEqkvZC0GGzsf6iHxsjI1wBVr2PwIphRuNWDRYI7rUKxRUWXz9S1z32AiSqbsVAZDZD"
PHONE_NUMBER_ID = "666542709884646"


# Hardcoded items list (used if ITEMS_API fails or for local testing)
# Example:
# hardcoded_items = [
#     {"id": "mug", "name": "Mug", "price": 50, "stock": 10, "supplier": "9876543210"},
#     {"id": "hoodie", "name": "Hoodie", "price": 500, "stock": 5, "supplier": "9876543210"},
#     {"id": "bottle", "name": "Bottle", "price": 100, "stock": 20, "supplier": "9876543210"}
# ]


@app.route("/sendmessage", methods=["POST"])
def send_message_to_vendor():
    data = request.get_json()
    wa_id = data.get("wa_id")

    if not wa_id:
        wa_id="917400358566"
        # return jsonify({"error": "wa_id is required"}), 400

    hindi_msg = (
        "🙏 स्वागत है!\n\n"
        "आप हमारे व्हाट्सएप बॉट से आसानी से कच्चा माल ऑर्डर कर सकते हैं।\n\n"
        "🛒 बस कोई भी मैसेज भेजें और बॉट आपको उपलब्ध आइटम्स दिखाएगा।\n"
        "📦 आइटम चुनें, मात्रा दर्ज करें, लोकेशन भेजें और ऑर्डर हो जाएगा!\n\n"
        "❌ कभी भी 'Cancel' दबाकर प्रक्रिया को रोक सकते हैं।\n\n"
        "शुभकामनाएँ! 😊"
    )

    send_text(wa_id, hindi_msg)
    return jsonify({"status": "message sent"}), 200

@app.route("/receiveresponse", methods=["POST"])
def webhook():
    data = request.get_json()
    print("📩 Incoming:", data)
    sys.stdout.flush()

    try:

        value = data['entry'][0]['changes'][0]['value']

        if 'messages' in value:
            msg = value['messages'][0]
            wa_id = msg['from']
            msg_type = msg['type']
            session = user_sessions.setdefault(wa_id, {"step": "start", "cart": [],"uid":wa_id})

            if msg_type == "text":
                handle_text(wa_id, msg['text']['body'], session)

            elif msg_type == "interactive":
                handle_button(wa_id, msg['interactive'], session)

            elif msg_type == "location":
                lat = msg["location"]["latitude"]
                lon = msg["location"]["longitude"]
                session["location"] = f"{lat}, {lon}"
                print(f"🧭 Session updated: {session}")
                complete_order(wa_id, session)

    except Exception as e:
        print("🚨 Error:", e)

    return "EVENT_RECEIVED", 200

def handle_text(wa_id, text, session):
    print(f"user sessions {user_sessions}")
    text = text.strip().lower()
    print(f"⚙️ handle_text called: wa_id={wa_id}, step={session.get('step')}, text='{text}'")

    if session.get('step') == 'enter_quantity':
        validate_quantity(wa_id, text, session)
    else:
        # ✅ Reset only if this is a fresh session
        if session.get('step') in ["start", None]:
            session['cart'] = []
            print("🛒 New cart started.")

        session['step'] = 'choose_item'
        session.pop("current_item", None)  # Remove leftover item
        print(f"📝 Session updated: {session}")

        send_item_buttons(wa_id,session)

        if len(session['cart']) >= 1:
            send_proceed_cancel_buttons(wa_id, session)

def handle_button(wa_id, interactive, session):
    # payload = interactive['button_reply']['id']
    if 'button_reply' in interactive:
        payload = interactive['button_reply']['id']
    elif 'list_reply' in interactive:
        payload = interactive['list_reply']['id']
    else:
        payload = None

    if payload == "cancel_order":
        user_sessions[wa_id] = {"step": "start", "cart": [],'uid': wa_id}
        print(f"❌ Session reset: {user_sessions[wa_id]}")
        send_text(wa_id, "❌ Order cancelled. Send any message to start again.")
        return

    if session['step'] == 'choose_item':
        if payload == "proceed_to_checkout":
            send_cart_summary(wa_id, session)
        else:
            session['current_item'] = payload.replace("item_", "")
            session['step'] = 'enter_quantity'
            print(f"🧾 Item selected: {session}")
            send_text_with_cancel(wa_id, f"कृपया मात्रा दर्ज करें:")

    elif session['step'] == 'confirm' and payload == "confirm_order":
        session['step'] = 'location'
        print(f"✅ Confirmed: {session}")
        send_text_with_cancel(wa_id, "📍 Please share your location for delivery.")

def send_text(wa_id, text):
    body = {
        "messaging_product": "whatsapp",
        "to": wa_id,
        "type": "text",
        "text": {"body": text}
    }
    send_whatsapp(body)


def send_text_with_cancel(to, text):
    body = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": text},
            "action": {
                "buttons": [
                    {"type": "reply", "reply": {"id": "cancel_order", "title": "❌ रद्द करें"}}
                ]
            }
        }
    }
    send_whatsapp(body)


def send_item_buttons(wa_id, session):
    items = get_items_from_server(session)
    rows = [{
        "id": f"item_{item['id']}",
        "title": item["name"],
        "description": f"₹{item['price']} | स्टॉक: {item['stock']}"
    } for item in items[:10]]

    list_body = {
        "messaging_product": "whatsapp",
        "to": wa_id,
        "type": "interactive",
        "interactive": {
            "type": "list",
            "body": {"text": "🛒 कृपया कोई आइटम चुनें जिसे आप अपनी कार्ट में जोड़ना चाहते हैं:"},
            "action": {
                "button": "🧾 आइटम देखें",
                "sections": [{"title": "उपलब्ध उत्पाद", "rows": rows}]
            }
        }
    }
    send_whatsapp(list_body)

    if len(session['cart']) >= 1:
        send_proceed_cancel_buttons(wa_id, session)


def send_proceed_cancel_buttons(wa_id, session):
    session = user_sessions.get(wa_id, {})
    step = session.get("step", "start")

    buttons = [
        {"type": "reply", "reply": {"id": "cancel_order", "title": "❌ रद्द करें"}}
    ]

    if step == "choose_item" and len(session.get("cart", [])) >= 1:
        buttons.insert(0, {"type": "reply", "reply": {"id": "proceed_to_checkout", "title": "✅ आगे बढ़ें"}})

    body = {
        "messaging_product": "whatsapp",
        "to": wa_id,
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {
                "text": "क्या आप आगे बढ़ना चाहते हैं या और खरीदारी करना चाहते हैं?" if step == "choose_item"
                else "आप इस चरण को रद्द कर सकते हैं:"
            },
            "action": {
                "buttons": buttons
            }
        }
    }
    send_whatsapp(body)


def validate_quantity(wa_id, qty_text, session):
    try:
        print(f"📨 प्राप्त मात्रा: '{qty_text}'")

        qty = int(qty_text)
        items = get_items_from_server(session)
        item = next((i for i in items if i['id'] == session['current_item']), None)

        if item and qty <= item['stock']:
            session['cart'].append({
                "id": item['id'], "name": item['name'], "quantity": qty,
                "price": item['price'], "supplier": item['supplier']
            })
            session['step'] = 'choose_item'
            print(f"📦 मात्रा पुष्ट: {session}")
            send_item_buttons(wa_id, session)
        else:
            send_text_with_cancel(
                wa_id,
                f"⚠️ केवल {item['stock']} यूनिट उपलब्ध हैं। कृपया फिर से शुरू करें।"
            )
            user_sessions[wa_id] = {"step": "start", "cart": [],'uid': wa_id}
            print(f"⚠️ अमान्य मात्रा। सत्र रीसेट किया गया: {user_sessions[wa_id]}")

    except Exception as e:
        print(f"{e} ❗❗❗❗❗❗❗")
        send_text_with_cancel(wa_id, f"❗ कृपया मान्य संख्या दर्ज करें। त्रुटि: {e}")


def send_cart_summary(wa_id, session):
    cart = session['cart']
    total = sum(int(i['price']) * int(i['quantity']) for i in cart)
    summary = "🛒 आपकी कार्ट:\n" + "\n".join(
        [f"{i['name']} x {i['quantity']} = ₹{int(i['price']) * int(i['quantity'])}" for i in cart]
    )
    summary += f"\n\n💰 कुल = ₹{total}"

    session['total_price'] = total
    session['step'] = 'confirm'
    print(f"🧾 सारांश तैयार: {session}")

    body = {
        "messaging_product": "whatsapp",
        "to": wa_id,
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": summary + "\n\nक्या आप अपना ऑर्डर कन्फर्म करना चाहते हैं?"},
            "action": {
                "buttons": [
                    {"type": "reply", "reply": {"id": "confirm_order", "title": "✅ कन्फर्म करें"}},
                    {"type": "reply", "reply": {"id": "cancel_order", "title": "❌ रद्द करें"}}
                ]
            }
        }
    }
    send_whatsapp(body)


def complete_order(wa_id, session):
    send_text(wa_id, f"✅ आपका ऑर्डर सफलतापूर्वक प्लेस हो गया है!\nसप्लायर से संपर्क करें: {session['cart'][0]['supplier']}")
    save_order(wa_id, {
        'total': session['total_price'],
        'data': session['cart'],
        'location': session["location"],
        'status': 'order_placed'
    })
    user_sessions[wa_id] = {"step": "start", "cart": [], 'uid': wa_id}
    print(f"🎉 ऑर्डर पूर्ण। सत्र रीसेट किया गया: {user_sessions[wa_id]}")


def send_whatsapp(body):
    url = f"https://graph.facebook.com/v19.0/{PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {ACCESS_TOKEN}",
        "Content-Type": "application/json"
    }
    res = requests.post(url, json=body, headers=headers)
    print("✅ WhatsApp Sent:", res.status_code, res.text)


def get_items_from_server(session):

    try:
        res = get_all_items(session["uid"])
        return res

    except Exception as e:
        print(f"{e} is the exception__________________")

        return [
            {"id": "mug ", "name": "Mug", "price": 50, "stock": 10, "supplier": "9876543210"},
            {"id": "hoodie", "name": "Hoodie", "price": 500, "stock": 5, "supplier": "9876543210"},
            {"id": "bottle", "name": "Bottle", "price": 100, "stock": 20, "supplier": "9876543210"}
        ]
@app.route("/", methods=["GET"])
def health():
    return "✅ WhatsApp Bot Running"
