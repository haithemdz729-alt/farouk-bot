import os
import telebot
from telebot import types
from fastapi import FastAPI, Request, Response
import datetime
import random
import time
import json
import threading
import firebase_admin
from firebase_admin import credentials, firestore

# ================== الإعدادات الأساسية ==================
BOT_TOKEN = "9047637349:AAFyXy3d3Jj0O4XMWNlOdh6r6EeNB4m9Mys"
OWNER_ID = 9162090295
OWNER_ID_2 = 8478099489
DEFAULT_SUPPORT_LINK = "https://t.me/YourSupportUsername"
# ========================================================

bot = telebot.TeleBot(BOT_TOKEN, parse_mode=None)
app = FastAPI()

# ================== Firebase ==================
firebase_creds_str = os.environ.get("FIREBASE_CREDENTIALS", "")
if firebase_creds_str:
    try:
        cred_dict = json.loads(firebase_creds_str)
        cred = credentials.Certificate(cred_dict)
        if not firebase_admin._apps:
            firebase_admin.initialize_app(cred)
        db = firestore.client()
    except Exception as e:
        print(f"Firebase Init Error: {e}")
        db = None
else:
    db = None

# ================== دوال الحفظ في Firebase ==================
def set_user_state(user_id, state, data=None):
    if not db: return
    doc_ref = db.collection("user_states").document(str(user_id))
    doc_ref.set({"state": state, "data": data or {}}, merge=True)

def get_user_state(user_id):
    if not db: return None, {}
    doc = db.collection("user_states").document(str(user_id)).get()
    if doc.exists:
        d = doc.to_dict()
        return d.get("state"), d.get("data", {})
    return None, {}

def clear_user_state(user_id):
    if not db: return
    db.collection("user_states").document(str(user_id)).delete()

# ================== دوال مساعدة ==================
def ensure_user_exists(user_id, username=""):
    if not db: return False
    doc_ref = db.collection("users").document(str(user_id))
    doc = doc_ref.get()
    if doc.exists: return False
    doc_ref.set({"user_id": user_id, "username": username, "points": 0, "is_banned": 0, "last_gift": 0, "referred_by": None})
    return True

def is_admin(user_id):
    if user_id == OWNER_ID or (OWNER_ID_2 and user_id == OWNER_ID_2): return True
    if not db: return False
    return db.collection("admins").document(str(user_id)).get().exists

def is_owner(user_id):
    return user_id == OWNER_ID or (OWNER_ID_2 and user_id == OWNER_ID_2)

def is_banned(user_id):
    if not db: return False
    doc = db.collection("users").document(str(user_id)).get()
    return doc.exists and doc.to_dict().get("is_banned") == 1

def get_user_points(user_id):
    if not db: return 0
    doc = db.collection("users").document(str(user_id)).get()
    return doc.to_dict().get("points", 0) if doc.exists else 0

def update_points(user_id, amount):
    if not db: return
    db.collection("users").document(str(user_id)).set({"points": firestore.Increment(amount)}, merge=True)

def get_setting(key, default=""):
    if not db: return default
    doc = db.collection("settings").document("config").get()
    return doc.to_dict().get(key, default) if doc.exists else default

def set_setting(key, value):
    if not db: return
    db.collection("settings").document("config").set({key: value}, merge=True)

def check_subscription(user_id):
    if not db: return True
    channels = list(db.collection("force_channels").stream())
    if not channels: return True
    for ch in channels:
        name = ch.to_dict().get("channel_username", "")
        if "t.me/" in name: name = name.split("t.me/")[-1].replace("/", "")
        else: name = name.replace("@", "")
        if not name: continue
        try:
            member = bot.get_chat_member(f"@{name}", user_id)
            if member.status in ['left', 'kicked']: return False
        except: continue
    return True

def guard(call, require_admin=False, require_owner=False):
    user_id = call.from_user.id
    if is_banned(user_id): return False
    if require_owner and not is_owner(user_id): return False
    if require_admin and not is_admin(user_id): return False
    return True

# ================== الأزرار ==================
def main_menu(user_id):
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton(get_setting("btn_shop", "🛍️ المتجر"), callback_data="menu_shop", style="primary"),
        types.InlineKeyboardButton(get_setting("btn_points", "⭐ نقاطي"), callback_data="menu_points", style="success"),
        types.InlineKeyboardButton(get_setting("btn_gift", "🎁 الهدية"), callback_data="menu_gift", style="success"),
        types.InlineKeyboardButton(get_setting("btn_ref", "🔗 رابط الإحالة"), callback_data="menu_ref", style="primary"),
        types.InlineKeyboardButton(get_setting("btn_transfer", "💸 تحويل نقاط"), callback_data="menu_transfer", style="success"),
        types.InlineKeyboardButton(get_setting("btn_invites", "🏆 دعواتي"), callback_data="menu_invites", style="primary"),
        types.InlineKeyboardButton(get_setting("btn_support", "📞 الدعم"), url=get_setting("support_link", DEFAULT_SUPPORT_LINK), style="primary")
    )
    if is_admin(user_id):
        markup.add(types.InlineKeyboardButton("⚙️ لوحة التحكم", callback_data="admin_panel", style="danger"))
    return markup

def admin_panel_markup():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("📦 السلع", callback_data="admin_products", style="primary"),
        types.InlineKeyboardButton("📢 القنوات", callback_data="admin_channels", style="primary"),
        types.InlineKeyboardButton("👑 الآدمنز", callback_data="admin_admins", style="primary"),
        types.InlineKeyboardButton("🚫 الحظر", callback_data="admin_ban", style="danger"),
        types.InlineKeyboardButton("💰 النقاط", callback_data="admin_points_menu", style="primary"),
        types.InlineKeyboardButton("✏️ الأزرار", callback_data="admin_buttons", style="primary"),
        types.InlineKeyboardButton("📋 الطلبات", callback_data="admin_orders", style="primary"),
        types.InlineKeyboardButton("✅ المنفذة", callback_data="admin_done_orders", style="success"),
        types.InlineKeyboardButton("📝 رسالة الترحيب", callback_data="admin_welcome", style="primary"),
        types.InlineKeyboardButton("📞 الدعم", callback_data="admin_support", style="primary"),
        types.InlineKeyboardButton("⚙️ الإحالة", callback_data="admin_ref_settings", style="primary"),
        types.InlineKeyboardButton("💸 التحويل", callback_data="admin_transfer_settings", style="primary"),
        types.InlineKeyboardButton("📊 الإحصائيات", callback_data="admin_stats", style="primary"),
        types.InlineKeyboardButton("📢 إذاعة", callback_data="admin_broadcast", style="primary"),
        types.InlineKeyboardButton("⬅️ رجوع", callback_data="back_main", style="danger")
    )
    return markup

# ================== /start ==================
@bot.message_handler(commands=['start'])
def start(message):
    user_id = message.from_user.id
    username = message.from_user.username or "بدون يوزر"
    full_name = message.from_user.first_name or "صاحبنا"

    is_new_user = ensure_user_exists(user_id, username)
    if is_banned(user_id):
        bot.send_message(user_id, "🚫 أنت محظور."); return

    if not check_subscription(user_id):
        markup = types.InlineKeyboardMarkup()
        if db:
            channels = list(db.collection("force_channels").stream())
            for ch in channels:
                chd = ch.to_dict()
                markup.add(types.InlineKeyboardButton(f"📢 {chd.get('channel_username')}", url=chd.get('channel_link'), style="primary"))
        markup.add(types.InlineKeyboardButton("✅ تحققت", callback_data="check_sub", style="success"))
        bot.send_message(user_id, "⚠️ اشترك في القنوات باش تقدر تخدم البوت.", reply_markup=markup)
        return

    if is_new_user:
        try: bot.send_message(OWNER_ID, f"🆕 مستخدم جديد: {full_name} (@{username})\nID: {user_id}")
        except: pass

    args = message.text.split()
    if len(args) > 1:
        try:
            referred_by = int(args[1])
            if referred_by != user_id and db:
                user_doc = db.collection("users").document(str(user_id)).get()
                if user_doc.exists and not user_doc.to_dict().get("referred_by"):
                    db.collection("users").document(str(user_id)).update({"referred_by": referred_by})
                    ref_points = int(get_setting("referral_points", "1"))
                    update_points(referred_by, ref_points)
                    try: bot.send_message(referred_by, f"🎉 انضم شخص جديد عبر رابطك! +{ref_points} نقطة")
                    except: pass
        except: pass

    default_welcome = (
        '<tg-emoji emoji-id="5368324170671202286">👋</tg-emoji> مرحبًا بك {name} ✅\n\n'
        '𝗦𝗧𝗢𝗥𝗘 𝗚𝗔𝗠𝗜𝗡𝗚   🇩🇿\n\n'
        '👛 رصـيدك ☚ {points}\n'
        '✍️ معرفك ☚ {id}\n\n'
        'اجمع نقاط واستبدلها بجوائز الآن 🎉'
    )
    welcome_text = get_setting("welcome_text", default_welcome)
    user_points = get_user_points(user_id)
    welcome_text = welcome_text.replace("{name}", full_name).replace("{points}", str(user_points)).replace("{id}", str(user_id))

    bot.send_message(user_id, welcome_text, parse_mode='HTML', reply_markup=main_menu(user_id))

@bot.callback_query_handler(func=lambda call: call.data == "check_sub")
def check_sub_callback(call):
    if check_subscription(call.from_user.id):
        bot.answer_callback_query(call.id, "✅ تم التحقق!")
        start(call.message)
    else:
        bot.answer_callback_query(call.id, "❌ لم تشترك!", show_alert=True)

@bot.callback_query_handler(func=lambda call: call.data == "back_main")
def back_main(call):
    if not guard(call): return
    bot.edit_message_text("اختر من القائمة:", call.message.chat.id, call.message.message_id, reply_markup=main_menu(call.from_user.id))

# ================== أزرار المستخدم ==================
@bot.callback_query_handler(func=lambda call: call.data == "menu_points")
def menu_points(call):
    bot.answer_callback_query(call.id, f"⭐ رصيدك: {get_user_points(call.from_user.id)} نقطة", show_alert=True)

@bot.callback_query_handler(func=lambda call: call.data == "menu_ref")
def menu_ref(call):
    bot_username = bot.get_me().username
    link = f"https://t.me/{bot_username}?start={call.from_user.id}"
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("🚀 شارك", url=f"https://t.me/share/url?url={link}", style="success"))
    markup.add(types.InlineKeyboardButton("⬅️ رجوع", callback_data="back_main", style="danger"))
    bot.edit_message_text(f"🔗 رابطك:\n`{link}`\n\nكل شخص = {get_setting('referral_points', '1')} نقطة", call.message.chat.id, call.message.message_id, reply_markup=markup, parse_mode='Markdown')

@bot.callback_query_handler(func=lambda call: call.data == "menu_invites")
def menu_invites(call):
    invites = 0
    if db:
        docs = db.collection("users").where("referred_by", "==", call.from_user.id).stream()
        invites = len(list(docs))
    bot.answer_callback_query(call.id, f"🏆 عدد الدعوات: {invites}", show_alert=True)

@bot.callback_query_handler(func=lambda call: call.data == "menu_gift")
def menu_gift(call):
    if not db: return
    user_id = call.from_user.id
    doc = db.collection("users").document(str(user_id)).get()
    data = doc.to_dict() if doc.exists else {}
    last = data.get("last_gift", 0)
    now = int(time.time())
    if now - last < 604800:
        bot.answer_callback_query(call.id, "⏳ راك خديت هديتك هذا الأسبوع!", show_alert=True); return
    gift = random.randint(1, 8)
    update_points(user_id, gift)
    db.collection("users").document(str(user_id)).update({"last_gift": now})
    bot.answer_callback_query(call.id, f"🎉 مبروك! ربحت {gift} نقطة.", show_alert=True)

@bot.callback_query_handler(func=lambda call: call.data == "menu_transfer")
def menu_transfer(call):
    set_user_state(call.from_user.id, "transfer_amount")
    bot.send_message(call.message.chat.id, "أرسل: `الآيدي | المبلغ`", parse_mode='Markdown')

# ================== استقبال الرسائل بناءً على الحالة ==================
@bot.message_handler(content_types=['text'])
def handle_messages(message):
    user_id = message.from_user.id
    state, data = get_user_state(user_id)

    if state == "transfer_amount":
        try:
            to_id, amount = map(int, message.text.split("|"))
            if get_user_points(user_id) < amount:
                bot.send_message(message.chat.id, "❌ نقاطك غير كافية."); clear_user_state(user_id); return
            update_points(user_id, -amount)
            update_points(to_id, amount)
            bot.send_message(message.chat.id, f"✅ حولت {amount} نقطة!")
            clear_user_state(user_id)
        except: 
            bot.send_message(message.chat.id, "❌ صيغة غالطة.")
            clear_user_state(user_id)

    elif state == "add_product_name":
        set_user_state(user_id, "add_product_price", {"name": message.text})
        bot.send_message(message.chat.id, "السعر:")

    elif state == "add_product_price":
        try:
            price = int(message.text)
            db.collection("products").add({"name": data.get("name"), "price": price, "quantity": 100})
            bot.send_message(message.chat.id, "✅ أضفت!")
            clear_user_state(user_id)
        except: bot.send_message(message.chat.id, "❌ خطأ.")

    elif state == "add_channel_username":
        text = message.text.strip()
        username = text.split("t.me/")[-1].replace("/", "") if "t.me/" in text else text.replace("@", "")
        set_user_state(user_id, "add_channel_link", {"username": username})
        bot.send_message(message.chat.id, "أرسل رابط القناة:")

    elif state == "add_channel_link":
        db.collection("force_channels").add({"channel_username": data.get("username"), "channel_link": message.text})
        bot.send_message(message.chat.id, f"✅ أضيفت @{data.get('username')}!")
        clear_user_state(user_id)

    elif state == "add_admin_id":
        try:
            uid = int(message.text)
            if uid == OWNER_ID or (OWNER_ID_2 and uid == OWNER_ID_2):
                bot.send_message(message.chat.id, "❌ هذا المالك أصلاً."); clear_user_state(user_id); return
            db.collection("admins").document(str(uid)).set({"user_id": uid})
            bot.send_message(message.chat.id, f"✅ تم رفع {uid}.")
            clear_user_state(user_id)
        except: bot.send_message(message.chat.id, "❌ أرسل آيدي صحيح.")

    elif state == "ban_user":
        try:
            uid = int(message.text)
            db.collection("users").document(str(uid)).update({"is_banned": 1})
            bot.send_message(message.chat.id, f"🚫 حظر {uid}.")
            clear_user_state(user_id)
        except: bot.send_message(message.chat.id, "❌ آيدي خاطئ.")

    elif state == "unban_user":
        try:
            uid = int(message.text)
            db.collection("users").document(str(uid)).update({"is_banned": 0})
            bot.send_message(message.chat.id, f"✅ رُفع الحظر عن {uid}.")
            clear_user_state(user_id)
        except: bot.send_message(message.chat.id, "❌ آيدي خاطئ.")

    elif state == "points_add":
        try:
            parts = message.text.split()
            uid, val = int(parts[0]), int(parts[1])
            ensure_user_exists(uid)
            update_points(uid, val)
            bot.send_message(message.chat.id, "✅ تمت الإضافة.")
            clear_user_state(user_id)
        except: bot.send_message(message.chat.id, "❌ صيغة خاطئة.")

    elif state == "points_remove":
        try:
            parts = message.text.split()
            uid, val = int(parts[0]), int(parts[1])
            update_points(uid, -val)
            bot.send_message(message.chat.id, "✅ تم الخصم.")
            clear_user_state(user_id)
        except: bot.send_message(message.chat.id, "❌ صيغة خاطئة.")

    elif state == "edit_btn_name":
        btn_key = data.get("key")
        set_setting(btn_key, message.text)
        bot.send_message(message.chat.id, "✅ تم التحديث.")
        clear_user_state(user_id)

    elif state == "admin_welcome_text":
        set_setting("welcome_text", message.text)
        bot.send_message(message.chat.id, "✅ تم الحفظ!")
        clear_user_state(user_id)

    elif state == "admin_support_link":
        set_setting("support_link", message.text)
        bot.send_message(message.chat.id, "✅ تم الحفظ!")
        clear_user_state(user_id)

    elif state == "admin_ref_points":
        try:
            set_setting("referral_points", str(int(message.text)))
            bot.send_message(message.chat.id, "✅ تم تحديث نقاط الإحالة.")
            clear_user_state(user_id)
        except: bot.send_message(message.chat.id, "❌ أرسل رقم صحيح.")

    elif state == "admin_transfer_fee":
        try:
            set_setting("transfer_fee", str(int(message.text)))
            set_user_state(user_id, "admin_transfer_min")
            bot.send_message(message.chat.id, "✅\nأرسل الحد الأدنى للتحويل:")
        except: bot.send_message(message.chat.id, "❌ أرسل رقم.")

    elif state == "admin_transfer_min":
        try:
            set_setting("transfer_min", str(int(message.text)))
            set_user_state(user_id, "admin_transfer_max")
            bot.send_message(message.chat.id, "✅\nأرسل الحد الأقصى للتحويل:")
        except: bot.send_message(message.chat.id, "❌ أرسل رقم.")

    elif state == "admin_transfer_max":
        try:
            set_setting("transfer_max", str(int(message.text)))
            bot.send_message(message.chat.id, "✅ تم حفظ إعدادات التحويل.")
            clear_user_state(user_id)
        except: bot.send_message(message.chat.id, "❌ أرسل رقم.")

    elif state == "admin_broadcast_msg":
        do_broadcast(message)
        clear_user_state(user_id)

# ================== المتجر ==================
@bot.callback_query_handler(func=lambda call: call.data == "menu_shop")
def menu_shop(call):
    prods = []
    if db:
        prods = list(db.collection("products").where("quantity", ">", 0).stream())
    markup = types.InlineKeyboardMarkup(row_width=1)
    for p in prods:
        pd = p.to_dict()
        markup.add(types.InlineKeyboardButton(f"🎁 {pd.get('name')} | ⭐ {pd.get('price')}", callback_data=f"buy_{p.id}", style="primary"))
    markup.add(types.InlineKeyboardButton("⬅️ رجوع", callback_data="back_main", style="danger"))
    bot.edit_message_text("🛍️ اختر الجائزة:", call.message.chat.id, call.message.message_id, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("buy_"))
def buy_product(call):
    if not db: return
    pid = call.data.split("_")[1]
    p = db.collection("products").document(pid).get()
    if not p.exists: return
    pd = p.to_dict()
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(types.InlineKeyboardButton("✅ أكد", callback_data=f"confirm_buy_{pid}", style="success"), 
               types.InlineKeyboardButton("❌ إلغاء", callback_data="menu_shop", style="danger"))
    bot.edit_message_text(f"❓ شراء: {pd.get('name')} بـ {pd.get('price')} نقطة؟", call.message.chat.id, call.message.message_id, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("confirm_buy_"))
def confirm_buy(call):
    if not db: return
    pid = call.data.split("_")[2]
    user_id = call.from_user.id
    p_ref = db.collection("products").document(pid)
    p = p_ref.get()
    if not p.exists: return
    pd = p.to_dict()
    price = pd.get("price", 0)
    if get_user_points(user_id) < price:
        bot.answer_callback_query(call.id, "❌ نقاطك غير كافية!", show_alert=True); return
    update_points(user_id, -price)
    p_ref.update({"quantity": firestore.Increment(-1)})
    db.collection("orders").add({"user_id": user_id, "product_name": pd.get("name"), "price": price, "status": "pending", "created_at": datetime.datetime.now()})
    bot.edit_message_text(f"✅ شريت {pd.get('name')}!", call.message.chat.id, call.message.message_id)
    try: bot.send_message(OWNER_ID, f"🛒 طلب جديد: {user_id} شرا {pd.get('name')}")
    except: pass

# ================== لوحة التحكم ==================
@bot.callback_query_handler(func=lambda call: call.data == "admin_panel")
def admin_panel_cb(call):
    if not guard(call, require_admin=True): return
    bot.edit_message_text("⚙️ لوحة التحكم:", call.message.chat.id, call.message.message_id, reply_markup=admin_panel_markup())

@bot.callback_query_handler(func=lambda call: call.data == "admin_welcome")
def admin_welcome(call):
    if not guard(call, require_admin=True): return
    set_user_state(call.from_user.id, "admin_welcome_text")
    bot.send_message(call.message.chat.id, "أرسل رسالة الترحيب (HTML):\nالمتغيرات: {name}، {points}، {id}")

@bot.callback_query_handler(func=lambda call: call.data == "admin_stats")
def admin_stats(call):
    if not guard(call, require_admin=True) or not db: return
    users = len(list(db.collection("users").stream()))
    bot.answer_callback_query(call.id, f"👥 المستخدمون: {users}", show_alert=True)

@bot.callback_query_handler(func=lambda call: call.data == "admin_products")
def admin_products(call):
    if not guard(call, require_admin=True) or not db: return
    prods = list(db.collection("products").stream())
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("➕ إضافة", callback_data="add_product", style="success"))
    for p in prods:
        pd = p.to_dict()
        markup.add(types.InlineKeyboardButton(f"🗑️ حذف {pd.get('name')}", callback_data=f"del_prod_{p.id}", style="danger"))
    markup.add(types.InlineKeyboardButton("⬅️ رجوع", callback_data="admin_panel", style="primary"))
    bot.edit_message_text("📦 السلع:", call.message.chat.id, call.message.message_id, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data == "add_product")
def add_product(call):
    if not guard(call, require_admin=True): return
    set_user_state(call.from_user.id, "add_product_name")
    bot.send_message(call.message.chat.id, "اسم السلعة:")

@bot.callback_query_handler(func=lambda call: call.data.startswith("del_prod_"))
def del_product(call):
    if not db: return
    pid = call.data.split("_")[2]
    db.collection("products").document(pid).delete()
    bot.answer_callback_query(call.id, "✅")
    admin_products(call)

@bot.callback_query_handler(func=lambda call: call.data == "admin_back")
def admin_back(call):
    bot.edit_message_text("⚙️ لوحة التحكم:", call.message.chat.id, call.message.message_id, reply_markup=admin_panel_markup())

@bot.callback_query_handler(func=lambda call: call.data == "admin_channels")
def admin_channels(call):
    if not guard(call, require_admin=True) or not db: return
    channels = list(db.collection("force_channels").stream())
    text = "📢 القنوات:\n\n"
    markup = types.InlineKeyboardMarkup(row_width=1)
    if not channels: text += "⚠️ لا توجد قنوات."
    for ch in channels:
        chd = ch.to_dict()
        text += f"🔹 @{chd.get('channel_username')}\n"
        markup.add(types.InlineKeyboardButton(f"🗑️ حذف @{chd.get('channel_username')}", callback_data=f"del_ch_{ch.id}", style="danger"))
    markup.add(types.InlineKeyboardButton("➕ إضافة قناة", callback_data="add_channel", style="success"))
    markup.add(types.InlineKeyboardButton("⬅️ رجوع", callback_data="admin_panel", style="primary"))
    bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data == "add_channel")
def add_channel(call):
    if not guard(call, require_admin=True): return
    set_user_state(call.from_user.id, "add_channel_username")
    bot.send_message(call.message.chat.id, "أرسل معرف القناة (@MyChannel):")

@bot.callback_query_handler(func=lambda call: call.data.startswith("del_ch_"))
def del_channel(call):
    if not guard(call, require_admin=True) or not db: return
    ch_id = call.data.split("_")[2]
    db.collection("force_channels").document(ch_id).delete()
    bot.answer_callback_query(call.id, "✅ تم الحذف!")
    admin_channels(call)

@bot.callback_query_handler(func=lambda call: call.data == "admin_admins")
def admin_admins(call):
    if not guard(call, require_owner=True) or not db: return
    admins = list(db.collection("admins").stream())
    text = "👑 الإداريون:\n\n"
    markup = types.InlineKeyboardMarkup(row_width=1)
    for a in admins:
        text += f"🔹 {a.id}\n"
        markup.add(types.InlineKeyboardButton(f"🗑️ تنحية {a.id}", callback_data=f"del_admin_{a.id}", style="danger"))
    markup.add(types.InlineKeyboardButton("➕ رفع آدمن", callback_data="add_admin", style="success"))
    markup.add(types.InlineKeyboardButton("⬅️ رجوع", callback_data="admin_panel", style="primary"))
    bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data == "add_admin")
def add_admin(call):
    if not guard(call, require_owner=True): return
    set_user_state(call.from_user.id, "add_admin_id")
    bot.send_message(call.message.chat.id, "أرسل آيدي المستخدم:")

@bot.callback_query_handler(func=lambda call: call.data.startswith("del_admin_"))
def del_admin(call):
    if not guard(call, require_owner=True) or not db: return
    uid = call.data.split("_")[2]
    db.collection("admins").document(uid).delete()
    bot.answer_callback_query(call.id, "✅ تم!")
    admin_admins(call)

@bot.callback_query_handler(func=lambda call: call.data == "admin_ban")
def admin_ban_menu(call):
    if not guard(call, require_owner=True): return
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton("🚫 حظر", callback_data="ban_user", style="danger"),
        types.InlineKeyboardButton("✅ رفع الحظر", callback_data="unban_user", style="success"),
        types.InlineKeyboardButton("⬅️ رجوع", callback_data="admin_panel", style="primary")
    )
    bot.edit_message_text("🚫 الحظر:", call.message.chat.id, call.message.message_id, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data == "ban_user")
def ban_user_prompt(call):
    if not guard(call, require_owner=True): return
    set_user_state(call.from_user.id, "ban_user")
    bot.send_message(call.message.chat.id, "أرسل آيدي المستخدم:")

@bot.callback_query_handler(func=lambda call: call.data == "unban_user")
def unban_user_prompt(call):
    if not guard(call, require_owner=True): return
    set_user_state(call.from_user.id, "unban_user")
    bot.send_message(call.message.chat.id, "أرسل آيدي المستخدم:")

@bot.callback_query_handler(func=lambda call: call.data == "admin_points_menu")
def admin_points_menu(call):
    if not guard(call, require_admin=True): return
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton("➕ إضافة نقاط", callback_data="points_add_user", style="success"),
        types.InlineKeyboardButton("➖ خصم نقاط", callback_data="points_remove_user", style="danger"),
        types.InlineKeyboardButton("🔄 تصفير الجميع", callback_data="points_reset_all", style="danger"),
        types.InlineKeyboardButton("⬅️ رجوع", callback_data="admin_panel", style="primary")
    )
    bot.edit_message_text("💰 إدارة النقاط:", call.message.chat.id, call.message.message_id, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data == "points_add_user")
def points_add_user(call):
    if not guard(call, require_admin=True): return
    set_user_state(call.from_user.id, "points_add")
    bot.send_message(call.message.chat.id, "أرسل: الآيدي النقاط\nمثال: 123 50")

@bot.callback_query_handler(func=lambda call: call.data == "points_remove_user")
def points_remove_user(call):
    if not guard(call, require_admin=True): return
    set_user_state(call.from_user.id, "points_remove")
    bot.send_message(call.message.chat.id, "أرسل: الآيدي النقاط\nمثال: 123 50")

@bot.callback_query_handler(func=lambda call: call.data == "points_reset_all")
def points_reset_all(call):
    if not guard(call, require_owner=True): return
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("✅ نعم، صفّر", callback_data="confirm_reset_all", style="danger"),
               types.InlineKeyboardButton("❌ إلغاء", callback_data="admin_panel", style="primary"))
    bot.edit_message_text("⚠️ هل أنت متأكد من تصفير نقاط الجميع؟", call.message.chat.id, call.message.message_id, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data == "confirm_reset_all")
def confirm_reset_all(call):
    if not guard(call, require_owner=True) or not db: return
    users = db.collection("users").stream()
    for u in users:
        db.collection("users").document(u.id).update({"points": 0})
    bot.answer_callback_query(call.id, "✅ تم التصفير!")
    admin_panel_cb(call)

@bot.callback_query_handler(func=lambda call: call.data == "admin_buttons")
def admin_buttons(call):
    if not guard(call, require_admin=True): return
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton("✏️ المتجر", callback_data="edit_btn_shop", style="primary"),
        types.InlineKeyboardButton("✏️ نقاطي", callback_data="edit_btn_points", style="primary"),
        types.InlineKeyboardButton("✏️ الهدية", callback_data="edit_btn_gift", style="primary"),
        types.InlineKeyboardButton("✏️ رابط الإحالة", callback_data="edit_btn_ref", style="primary"),
        types.InlineKeyboardButton("✏️ التحويل", callback_data="edit_btn_transfer", style="primary"),
        types.InlineKeyboardButton("✏️ الدعم", callback_data="edit_btn_support", style="primary"),
        types.InlineKeyboardButton("⬅️ رجوع", callback_data="admin_panel", style="danger")
    )
    bot.edit_message_text("✏️ اختر الزر:", call.message.chat.id, call.message.message_id, reply_markup=markup)

def edit_button_flow(call, btn_key, default_btn):
    if not guard(call, require_admin=True): return
    set_user_state(call.from_user.id, "edit_btn_name", {"key": btn_key})
    msg = bot.send_message(call.message.chat.id, f"أرسل الاسم الجديد:\nالحالي: {get_setting(btn_key, default_btn)}")

@bot.callback_query_handler(func=lambda call: call.data == "edit_btn_shop")
def edit_btn_shop(call): edit_button_flow(call, "btn_shop", "🛍️ المتجر")
@bot.callback_query_handler(func=lambda call: call.data == "edit_btn_points")
def edit_btn_points(call): edit_button_flow(call, "btn_points", "⭐ نقاطي")
@bot.callback_query_handler(func=lambda call: call.data == "edit_btn_gift")
def edit_btn_gift(call): edit_button_flow(call, "btn_gift", "🎁 الهدية")
@bot.callback_query_handler(func=lambda call: call.data == "edit_btn_ref")
def edit_btn_ref(call): edit_button_flow(call, "btn_ref", "🔗 رابط الإحالة")
@bot.callback_query_handler(func=lambda call: call.data == "edit_btn_transfer")
def edit_btn_transfer(call): edit_button_flow(call, "btn_transfer", "💸 تحويل نقاط")
@bot.callback_query_handler(func=lambda call: call.data == "edit_btn_support")
def edit_btn_support(call): edit_button_flow(call, "btn_support", "📞 الدعم")

@bot.callback_query_handler(func=lambda call: call.data == "admin_broadcast")
def admin_broadcast(call):
    if not guard(call, require_admin=True): return
    set_user_state(call.from_user.id, "admin_broadcast_msg")
    bot.send_message(call.message.chat.id, "أرسل الرسالة (نص/صورة/فيديو):")

def do_broadcast(message):
    if not db: return
    users = list(db.collection("users").stream())
    sent, failed = 0, 0
    status_msg = bot.send_message(message.chat.id, "⏳ جاري الإرسال...")
    for u in users:
        try:
            bot.copy_message(int(u.id), message.chat.id, message.message_id)
            sent += 1
        except: failed += 1
        time.sleep(0.05)
    try: bot.edit_message_text(f"✅ أُرسلت: {sent}\n❌ فشلت: {failed}", message.chat.id, status_msg.message_id)
    except: pass

@bot.callback_query_handler(func=lambda call: call.data == "admin_support")
def admin_support(call):
    if not guard(call, require_admin=True): return
    set_user_state(call.from_user.id, "admin_support_link")
    bot.send_message(call.message.chat.id, "أرسل رابط الدعم الجديد:")

@bot.callback_query_handler(func=lambda call: call.data == "admin_ref_settings")
def admin_ref_settings(call):
    if not guard(call, require_admin=True): return
    set_user_state(call.from_user.id, "admin_ref_points")
    current = get_setting("referral_points", "1")
    bot.send_message(call.message.chat.id, f"⚙️ النقاط للإحالة الحالية: {current}\nأرسل العدد الجديد:")

@bot.callback_query_handler(func=lambda call: call.data == "admin_transfer_settings")
def admin_transfer_settings(call):
    if not guard(call, require_owner=True): return
    set_user_state(call.from_user.id, "admin_transfer_fee")
    fee = get_setting("transfer_fee", "5")
    min_a = get_setting("transfer_min", "5")
    max_a = get_setting("transfer_max", "10")
    bot.send_message(call.message.chat.id, f"💸 الحالي:\nرسوم: {fee} | أدنى: {min_a} | أقصى: {max_a}\n\nأرسل رسوم التحويل الجديدة:")

@bot.callback_query_handler(func=lambda call: call.data == "admin_orders")
def admin_orders(call):
    if not guard(call, require_admin=True) or not db: return
    orders = list(db.collection("orders").where("status", "==", "pending").stream())
    markup = types.InlineKeyboardMarkup(row_width=2)
    text = "📋 الطلبات المعلقة:\n\n"
    if not orders: text += "لا يوجد طلبات معلقة."
    for o in orders:
        od = o.to_dict()
        text += f"🔢 #{o.id[:6]} | 👤 {od.get('user_id')} | 📦 {od.get('product_name')} | 💰 {od.get('price')}\n"
        markup.add(
            types.InlineKeyboardButton(f"✅ تنفيذ #{o.id[:6]}", callback_data=f"admin_complete_{o.id}", style="success"),
            types.InlineKeyboardButton(f"❌ رفض #{o.id[:6]}", callback_data=f"admin_reject_{o.id}", style="danger")
        )
    markup.add(types.InlineKeyboardButton("⬅️ رجوع", callback_data="admin_panel", style="primary"))
    bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data == "admin_done_orders")
def admin_done_orders(call):
    if not guard(call, require_admin=True) or not db: return
    orders = list(db.collection("orders").where("status", "==", "completed").stream())
    text = "✅ الطلبات المنفذة:\n\n"
    if not orders: text += "لا يوجد طلبات منفذة."
    for o in orders:
        od = o.to_dict()
        text += f"🔢 #{o.id[:6]} | 👤 {od.get('user_id')} | 📦 {od.get('product_name')} | 💰 {od.get('price')}\n"
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("⬅️ رجوع", callback_data="admin_panel", style="primary"))
    bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("admin_complete_"))
def complete_order(call):
    if not guard(call, require_admin=True) or not db: return
    order_id = call.data.split("_")[2]
    order_ref = db.collection("orders").document(order_id)
    order = order_ref.get()
    if not order.exists: return
    od = order.to_dict()
    if od.get("status") != "pending": return
    order_ref.update({"status": "completed"})
    try: bot.send_message(od.get("user_id"), f"✅ تم تنفيذ طلبك #{order_id[:6]}!")
    except: pass
    bot.answer_callback_query(call.id, "✅ تم التنفيذ!")
    admin_orders(call)

@bot.callback_query_handler(func=lambda call: call.data.startswith("admin_reject_"))
def reject_order(call):
    if not guard(call, require_admin=True) or not db: return
    order_id = call.data.split("_")[2]
    order_ref = db.collection("orders").document(order_id)
    order = order_ref.get()
    if not order.exists: return
    od = order.to_dict()
    if od.get("status") != "pending": return
    order_ref.update({"status": "rejected"})
    update_points(od.get("user_id"), od.get("price", 0)) 
    try: bot.send_message(od.get("user_id"), f"❌ تم رفض طلبك #{order_id[:6]}، ورجعتلك نقاطك.")
    except: pass
    bot.answer_callback_query(call.id, "❌ تم الرفض.")
    admin_orders(call)

# ================== Webhook ==================
@app.post("/webhook")
async def webhook(request: Request):
    if request.headers.get("content-type") == "application/json":
        json_string = await request.json()
        update = telebot.types.Update.de_json(json_string)
        bot.process_new_updates([update])
        return Response(status_code=200)
    return Response(status_code=403)

@app.get("/")
def index():
    return {"status": "ok"}
