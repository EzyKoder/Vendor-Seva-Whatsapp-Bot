import os
import firebase_admin
from firebase_admin import credentials, firestore
from datetime import datetime

# Get the path of the JSON file in the same folder
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
FIREBASE_KEY_PATH = os.path.join(CURRENT_DIR, 'hackathon-f32dd-firebase-adminsdk-fbsvc-1da258bd66.json')

# Initialize Firebase App only once
if not firebase_admin._apps:
    cred = credentials.Certificate(FIREBASE_KEY_PATH)
    firebase_admin.initialize_app(cred)

# Firestore client
db = firestore.client()

# ------------------ FIREBASE FUNCTIONS ------------------

def save_order(user_id, order_data):
    print("Data received in firebase function:", order_data)

    # Generate timestamp
    # timestamp = datetime.utcnow().isoformat()
    timestamp = datetime.now(ZoneInfo("Asia/Kolkata"))

    # Create unique document ID: userID_timestamp
    doc_id = f"{user_id}_{timestamp.replace(':', '').replace('.', '')}"

    # Add timestamp field to the order data
    order_data['timestamp'] = timestamp
    order_data['vendor_id'] = user_id

    # Save to Firestore
    db.collection("orders").document(doc_id).set(order_data)

def log_session(user_id, session_data):
    db.collection("sessions").document(user_id).set(session_data, merge=True)

def get_session(user_id):
    doc = db.collection("sessions").document(user_id).get()
    return doc.to_dict() if doc.exists else {}

def reset_session(user_id):
    db.collection("sessions").document(user_id).delete()

def log_message(user_id, data):
    db.collection("logs").add({
        "user": user_id,
        "data": data
    })

    # def get_all_items(uid):
    # try:
    #     # Step 1: Fetch vendor info
    #     vendor_doc = db.collection("vendors_list").document(uid).get()
    #     if not vendor_doc.exists:
    #         print(f"⚠️ Vendor {uid} not found.")
    #         return []

    #     vendor_data = vendor_doc.to_dict()
    #     looking_for = vendor_data.get("lookingFor", [])
    #     user_district = vendor_data.get("district", "").lower()
    #     print(f"📦 Vendor {uid} in district '{user_district}' is looking for: {looking_for}")

    #     result_items = []

    #     for item_id in looking_for:
    #         # Step 2: Get item details
    #         item_doc = db.collection("Items").document(item_id).get()
    #         if not item_doc.exists:
    #             continue

    #         item_data = item_doc.to_dict()
    #         item_name = item_data.get("name", item_id)
    #         suppliers = item_data.get("supp", [])

    #         best_supplier = None
    #         highest_stock = -1

    #         for supplier_id in suppliers:
    #             # Step 3: Check supplier profile for district match
    #             supplier_doc = db.collection("suppliers").document(supplier_id).get()
    #             if not supplier_doc.exists:
    #                 continue

    #             supplier_data = supplier_doc.to_dict()
    #             supplier_district = supplier_data.get("district", "").lower()

    #             if supplier_district != user_district:
    #                 continue  # skip different districts

    #             # Step 4: Get supplier inventory for this item
    #             inv_doc_ref = db.collection("suppliers").document(supplier_id).collection("Inventory").document(item_id)
    #             inv_doc = inv_doc_ref.get()
    #             if not inv_doc.exists:
    #                 continue

    #             inv_data = inv_doc.to_dict()
    #             stock = inv_data.get("stock", 0)

    #             if stock > highest_stock:
    #                 highest_stock = stock
    #                 best_supplier = {
    #                     "id": item_id,
    #                     "name": inv_data.get("name", item_name),
    #                     "price": inv_data.get("price", 0),
    #                     "stock": stock,
    #                     "supplier": supplier_id
    #                 }

    #         if best_supplier:
    #             result_items.append(best_supplier)

    #     return result_items

    # except Exception as e:
    #     print(f"🔥 Error in get_all_items: {e}")
    #     return []

def get_all_items(uid):
    try:
        # Step 1: Fetch what vendor is looking for
        vendor_doc = db.collection("vendors_list").document(uid).get()
        if not vendor_doc.exists:
            print(f"⚠️ Vendor {uid} not found.")
            return []

        looking_for = vendor_doc.to_dict().get("lookingFor", [])
        print(f"📦 Vendor {uid} is looking for: {looking_for}")

        result_items = []

        for item_id in looking_for:
            # Step 2: Fetch item-level details and its suppliers
            item_doc = db.collection("Items").document(item_id).get()
            if not item_doc.exists:
                continue

            item_data = item_doc.to_dict()
            item_name = item_data.get("name", item_id)
            suppliers = item_data.get("supp", [])

            for supplier_id in suppliers:
                # Step 3: Check supplier's inventory for this item
                inv_doc_ref = db.collection("suppliers").document(supplier_id).collection("Inventory").document(item_id)
                inv_doc = inv_doc_ref.get()
                if not inv_doc.exists:
                    continue

                inv_data = inv_doc.to_dict()
                result_items.append({
                    "id": item_id,
                    "name": inv_data.get("name", item_name),
                    "price": inv_data.get("price", 0),
                    "stock": inv_data.get("stock", 0),
                    "supplier": supplier_id
                })

        return result_items

    except Exception as e:
        print(f"❌ Error in get_vendor_items: {e}")
        return []