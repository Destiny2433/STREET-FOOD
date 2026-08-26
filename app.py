import json
import logging
import os
import secrets
import base64
import mimetypes
from functools import wraps

import firebase_admin
from firebase_admin import credentials, firestore
from flask import Flask, abort, flash, redirect, render_template, request, send_from_directory, session, url_for
from dotenv import load_dotenv
from urllib.parse import quote
try:
    from twilio.rest import Client
except ImportError:  # SMS is optional until Twilio is configured/deployed.
    Client = None

load_dotenv()

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("FLASK_SECRET_KEY", secrets.token_hex(32))

WHATSAPP_NUMBER = "2348170604067"
logger = logging.getLogger(__name__)

DEFAULT_MENU_ITEMS = [
    {"name": "Smoky Party Jollof", "category": "Jollof", "description": "Rich, smoky, party-style Jollof rice.", "price": "₦500", "price_note": "per scoop", "imageUrl": "https://images.unsplash.com/photo-1601050690597-df0568f70950?auto=format&fit=crop&w=800&q=85"},
    {"name": "Asun Jollof", "category": "Jollof", "description": "Jollof packed with spicy, smoky asun flavour.", "price": "₦800", "price_note": "per scoop", "imageUrl": "https://images.unsplash.com/photo-1515003197210-e0cd71810b5f?auto=format&fit=crop&w=800&q=85"},
    {"name": "Damillo Jambalaya", "category": "Jollof", "description": "A bold, savoury Jollof fusion with a kick.", "price": "₦800", "price_note": "per scoop", "imageUrl": "https://images.unsplash.com/photo-1552611052-33e04de081de?auto=format&fit=crop&w=800&q=85"},
    {"name": "Spaghetti Jollof", "category": "Jollof", "description": "Saucy spaghetti tossed in our signature sauce.", "price": "₦500", "price_note": "per scoop", "imageUrl": "https://images.unsplash.com/photo-1621996346565-e3dbc646d9a9?auto=format&fit=crop&w=800&q=85"},
    {"name": "Sweet Plantain", "category": "Side", "description": "Golden fried plantain—soft, sweet and moreish.", "price": "₦500", "price_note": "per scoop", "imageUrl": "https://images.unsplash.com/photo-1601050690117-94f5f6fa8bd7?auto=format&fit=crop&w=800&q=85"},
    {"name": "Chicken", "category": "Protein", "description": "Juicy, well-seasoned grilled chicken.", "price": "₦2,000", "price_note": "half · ₦2,500 full", "imageUrl": "https://images.unsplash.com/photo-1603905179139-db12ab535ca6?auto=format&fit=crop&w=800&q=85"},
]


def get_firestore_client():
    """Return Firestore only when Render has a protected credential configured."""
    service_account = os.environ.get("FIREBASE_SERVICE_ACCOUNT")
    service_account_file = os.environ.get("FIREBASE_SERVICE_ACCOUNT_FILE")
    if not service_account and not service_account_file:
        return None

    if not firebase_admin._apps:
        credential = (
            credentials.Certificate(json.loads(service_account))
            if service_account
            else credentials.Certificate(service_account_file)
        )
        firebase_admin.initialize_app(credential)
    return firestore.client()


def save_order(name, phone, details):
    saved = False
    try:
        database = get_firestore_client()
        if database:
            database.collection("whatsapp_orders").add(
                {
                    "customerName": name,
                    "phone": phone,
                    "orderDetails": details,
                    "status": "pending",
                    "source": "website",
                    "createdAt": firestore.SERVER_TIMESTAMP,
                }
            )
            saved = True
    except Exception:
        logger.exception("Unable to save order to Firestore")
    return saved


def notify_admin_new_order(name, phone, details):
    """Send an SMS independently of the admin dashboard being open."""
    account_sid = os.environ.get("TWILIO_ACCOUNT_SID")
    auth_token = os.environ.get("TWILIO_AUTH_TOKEN")
    sender = os.environ.get("TWILIO_FROM_NUMBER")
    recipient = os.environ.get("ADMIN_PHONE_NUMBER")
    if not Client or not all((account_sid, auth_token, sender, recipient)):
        logger.warning("SMS notification skipped: Twilio settings are incomplete")
        return False
    try:
        Client(account_sid, auth_token).messages.create(
            body=f"New Chef Damillo order from {name} ({phone}): {details[:240]}",
            from_=sender,
            to=recipient,
        )
        return True
    except Exception:
        logger.exception("Unable to send new-order SMS notification")
        return False


def get_active_ads():
    try:
        database = get_firestore_client()
        if not database:
            return []
        ads = []
        for document in database.collection("ads").stream():
            ad = document.to_dict()
            if ad.get("isActive"):
                ads.append(ad)
        return ads[:3]
    except Exception:
        logger.exception("Unable to retrieve active ads")
        return []


def get_menu_items():
    try:
        database = get_firestore_client()
        if database:
            items = []
            for document in database.collection("menu_items").stream():
                item = document.to_dict()
                item["id"] = document.id
                if item.get("isActive", True):
                    items.append(item)
            if items:
                return items
    except Exception:
        logger.exception("Unable to retrieve menu items")
    return [dict(item) for item in DEFAULT_MENU_ITEMS]


def save_customer_message(name, email, message):
    try:
        database = get_firestore_client()
        if database:
            database.collection("customer_messages").add(
                {
                    "name": name,
                    "email": email,
                    "message": message,
                    "isRead": False,
                    "createdAt": firestore.SERVER_TIMESTAMP,
                }
            )
    except Exception:
        logger.exception("Unable to save customer message to Firestore")


def save_catering_enquiry(name, phone, event_type, guest_count, details):
    try:
        database = get_firestore_client()
        if database:
            database.collection("catering_enquiries").add(
                {
                    "name": name,
                    "phone": phone,
                    "eventType": event_type,
                    "guestCount": guest_count,
                    "details": details,
                    "status": "new",
                    "createdAt": firestore.SERVER_TIMESTAMP,
                }
            )
    except Exception:
        logger.exception("Unable to save catering enquiry to Firestore")


def admin_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if not session.get("is_admin"):
            return redirect(url_for("admin_login"))
        return view(*args, **kwargs)

    return wrapped_view


@app.route("/")
def index():
    return render_template("index.html", ads=get_active_ads(), menu_items=get_menu_items())


@app.route("/sitemap.xml")
def sitemap():
    return render_template("sitemap.xml", host=request.url_root.rstrip("/")), 200, {"Content-Type": "application/xml"}


@app.route("/robots.txt")
def robots():
    return f"User-agent: *\nAllow: /\nDisallow: /admin\nSitemap: {request.url_root.rstrip('/')}/sitemap.xml\n", 200, {"Content-Type": "text/plain"}


@app.errorhandler(404)
def not_found(error):
    return render_template("error.html", code=404, message="Page not found."), 404


@app.errorhandler(500)
def server_error(error):
    return render_template("error.html", code=500, message="Something went wrong. Please try again."), 500


@app.route("/image.png")
def site_logo():
    return send_from_directory(app.root_path, "image.png")


@app.route("/order", methods=["POST"])
def order():
    customer_name = request.form.get("name", "Customer").strip()
    phone = request.form.get("phone", "Not provided").strip()
    order_details = request.form.get("order_details", "No order details provided").strip()
    save_order(customer_name, phone, order_details)
    notify_admin_new_order(customer_name, phone, order_details)

    message = (
        "Hello Chef Damillo! I would like to place an order.%0A%0A"
        f"Name: {customer_name}%0A"
        f"Phone: {phone}%0A"
        f"Order: {order_details}"
    )
    return redirect(f"https://wa.me/{WHATSAPP_NUMBER}?text={quote(message, safe='%')}")


@app.route("/subscribe", methods=["POST"])
def subscribe():
    return redirect("/#contact")


@app.route("/contact", methods=["POST"])
def contact():
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip()
    message = request.form.get("message", "").strip()
    if name and email and message:
        save_customer_message(name, email, message)
        flash("Thanks! Chef Damillo will get back to you soon.", "success")
    else:
        flash("Please fill in every message field.", "error")
    return redirect("/#contact")


@app.route("/catering", methods=["POST"])
def catering():
    name = request.form.get("name", "").strip()
    phone = request.form.get("phone", "").strip()
    event_type = request.form.get("event_type", "").strip()
    guest_count = request.form.get("guest_count", "").strip()
    details = request.form.get("details", "").strip()
    if name and phone and event_type and guest_count:
        save_catering_enquiry(name, phone, event_type, guest_count, details)
        flash("Your catering request has been received. We will contact you shortly!", "success")
    else:
        flash("Please complete the required catering details.", "error")
    return redirect("/#catering")


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if session.get("is_admin"):
        return redirect(url_for("admin_dashboard"))

    if request.method == "POST":
        configured_password = os.environ.get("ADMIN_PASSWORD")
        submitted_password = request.form.get("password", "")
        if configured_password and secrets.compare_digest(submitted_password, configured_password):
            session.clear()
            session["is_admin"] = True
            return redirect(url_for("admin_dashboard"))
        flash("Invalid password. Please try again.", "error")
    return render_template("admin_login.html")


@app.route("/admin/logout", methods=["POST"])
@admin_required
def admin_logout():
    session.clear()
    return redirect(url_for("admin_login"))


@app.route("/admin")
@admin_required
def admin_dashboard():
    orders = []
    ads = []
    customer_messages = []
    catering_enquiries = []
    menu_items = []
    firestore_available = True
    try:
        database = get_firestore_client()
        if not database:
            firestore_available = False
        else:
            documents = database.collection("whatsapp_orders").order_by(
                "createdAt", direction=firestore.Query.DESCENDING
            ).stream()
            for document in documents:
                order = document.to_dict()
                order["id"] = document.id
                orders.append(order)
            for document in database.collection("ads").stream():
                ad = document.to_dict()
                ad["id"] = document.id
                ads.append(ad)
            for document in database.collection("customer_messages").stream():
                message = document.to_dict()
                message["id"] = document.id
                customer_messages.append(message)
            for document in database.collection("catering_enquiries").stream():
                enquiry = document.to_dict()
                enquiry["id"] = document.id
                catering_enquiries.append(enquiry)
            for document in database.collection("menu_items").stream():
                item = document.to_dict()
                item["id"] = document.id
                menu_items.append(item)
    except Exception:
        logger.exception("Unable to retrieve Firestore orders")
        firestore_available = False
    return render_template(
        "admin_dashboard.html",
        orders=orders,
        ads=ads,
        customer_messages=customer_messages,
        catering_enquiries=catering_enquiries,
        menu_items=menu_items,
        firestore_available=firestore_available,
    )


@app.route("/admin/orders/<order_id>/status", methods=["POST"])
@admin_required
def update_order_status(order_id):
    status = request.form.get("status", "pending")
    allowed_statuses = {"pending", "confirmed", "preparing", "ready", "delivered", "cancelled"}
    if status not in allowed_statuses:
        abort(400)
    try:
        database = get_firestore_client()
        if not database:
            abort(503)
        database.collection("whatsapp_orders").document(order_id).update({"status": status})
        flash("Order status updated.", "success")
    except Exception:
        logger.exception("Unable to update Firestore order")
        flash("Order status could not be updated.", "error")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/ads", methods=["POST"])
@admin_required
def create_ad():
    title = request.form.get("title", "").strip()
    content = request.form.get("content", "").strip()
    image_url = request.form.get("image_url", "").strip()
    if not title or not content:
        flash("An ad needs both a title and message.", "error")
        return redirect(url_for("admin_dashboard"))
    try:
        database = get_firestore_client()
        if not database:
            abort(503)
        database.collection("ads").add(
            {
                "title": title,
                "content": content,
                "imageUrl": image_url,
                "isActive": True,
                "createdAt": firestore.SERVER_TIMESTAMP,
            }
        )
        flash("Your new ad is live.", "success")
    except Exception:
        logger.exception("Unable to create Firestore ad")
        flash("The ad could not be published.", "error")
    return redirect(url_for("admin_dashboard"))


def menu_item_payload():
    image_url = request.form.get("image_url", "").strip()
    image = request.files.get("image")
    if image and image.filename:
        content = image.read()
        if len(content) > 700 * 1024:
            raise ValueError("Uploaded image must be 700 KB or smaller.")
        mime = image.mimetype or mimetypes.guess_type(image.filename)[0] or "image/jpeg"
        if not mime.startswith("image/"):
            raise ValueError("Please upload an image file.")
        image_url = f"data:{mime};base64,{base64.b64encode(content).decode('ascii')}"
    return {
        "name": request.form.get("name", "").strip(),
        "category": request.form.get("category", "").strip(),
        "description": request.form.get("description", "").strip(),
        "price": request.form.get("price", "").strip(),
        "price_note": request.form.get("price_note", "").strip(),
        "imageUrl": image_url,
        "isActive": True,
    }


@app.route("/admin/menu-items", methods=["POST"])
@admin_required
def create_menu_item():
    try:
        item = menu_item_payload()
        if not all(item[field] for field in ("name", "category", "description", "price")):
            raise ValueError("Name, category, description and price are required.")
        database = get_firestore_client()
        if not database:
            abort(503)
        database.collection("menu_items").add({**item, "createdAt": firestore.SERVER_TIMESTAMP})
        flash("Menu item added.", "success")
    except ValueError as error:
        flash(str(error), "error")
    except Exception:
        logger.exception("Unable to create menu item")
        flash("The menu item could not be added.", "error")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/menu-items/<item_id>/delete", methods=["POST"])
@admin_required
def delete_menu_item(item_id):
    try:
        database = get_firestore_client()
        if not database:
            abort(503)
        database.collection("menu_items").document(item_id).delete()
        flash("Menu item deleted.", "success")
    except Exception:
        logger.exception("Unable to delete menu item")
        flash("The menu item could not be deleted.", "error")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/menu-items/<item_id>", methods=["POST"])
@admin_required
def update_menu_item(item_id):
    try:
        item = menu_item_payload()
        if not all(item[field] for field in ("name", "category", "description", "price")):
            raise ValueError("Name, category, description and price are required.")
        database = get_firestore_client()
        if not database:
            abort(503)
        if not item["imageUrl"]:
            item.pop("imageUrl")
        database.collection("menu_items").document(item_id).update(item)
        flash("Menu item updated.", "success")
    except ValueError as error:
        flash(str(error), "error")
    except Exception:
        logger.exception("Unable to update menu item")
        flash("The menu item could not be updated.", "error")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/messages/<message_id>/read", methods=["POST"])
@admin_required
def mark_message_read(message_id):
    try:
        database = get_firestore_client()
        if not database:
            abort(503)
        database.collection("customer_messages").document(message_id).update({"isRead": True})
        flash("Message marked as read.", "success")
    except Exception:
        logger.exception("Unable to update customer message")
        flash("The message could not be updated.", "error")
    return redirect(url_for("admin_dashboard"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
