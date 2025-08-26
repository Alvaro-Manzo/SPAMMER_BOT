# -*- coding: utf-8 -*-

import telebot
import json
import uuid
import logging
import time
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from telebot import types
from threading import Lock
from datetime import datetime

# ======================================================================================
# --- CONFIGURACIÓN INICIAL ---
# ======================================================================================

# Coloca tus credenciales aquí. Para mayor seguridad en un entorno de producción,
# es recomendable usar variables de entorno.
TOKEN = "8054848684:AAGdvM5hy3jtEgTwsY5HNo6v66PT2-tey5
ADMIN_ID = 6401761511 

DATABASE_FILE = "bot_database.json"
LOG_FILE = "bot_activity.log"

# --- Configuración de Logging ---
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE, encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


# ======================================================================================
# --- CONSTANTES DE ESTADO Y DATOS ---
# ======================================================================================

class States:
    """Centraliza todos los estados posibles del bot para evitar errores de tipeo."""
    NORMAL = "normal"
    # Flujo de Usuario
    WAITING_EMAIL = "waiting_email"
    WAITING_PASSWORD = "waiting_password"
    WAITING_REDEEM_KEY = "waiting_redeem_key"
    WAITING_RECIPIENT = "waiting_recipient"
    WAITING_SEND_COUNT = "waiting_send_count"
    WAITING_SUBJECT = "waiting_subject"
    WAITING_BODY_TYPE = "waiting_body_type"
    WAITING_BODY_CONTENT = "waiting_body_content"
    WAITING_SEND_CONFIRMATION = "waiting_send_confirmation"
    # Flujo de Administrador
    ADMIN_KEY_CREDITS = "admin_key_credits"
    ADMIN_BROADCAST = "admin_broadcast"
    ADMIN_MANAGE_USER_SEARCH = "admin_manage_user_search"
    ADMIN_ADD_CREDITS = "admin_add_credits"
    ADMIN_REMOVE_CREDITS = "admin_remove_credits"
    ADMIN_SET_EMAIL = "admin_set_email"
    ADMIN_SET_PASSWORD = "admin_set_password"
    ADMIN_DELETE_USER_CONFIRM = "admin_delete_user_confirm"

class TempData:
    """Claves para los datos temporales almacenados en la DB para cada usuario."""
    TARGET_USER_ID = "target_user_id"
    RECIPIENT = "recipient"
    SEND_COUNT = "send_count"
    SUBJECT = "subject"
    BODY_TYPE = "body_type"
    BODY = "body"


# ======================================================================================
# --- GESTOR DE BASE DE DATOS (JSON-SAFE) ---
# ======================================================================================

class DatabaseManager:
    """Gestiona la base de datos JSON de forma segura contra concurrencia."""
    def __init__(self, db_file):
        self.db_file = db_file
        self.db_lock = Lock()
        self.data = self._load_data()

    def _load_data(self):
        with self.db_lock:
            try:
                with open(self.db_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except (FileNotFoundError, json.JSONDecodeError):
                # Si el archivo no existe o está corrupto, crea una estructura base
                return {"users": {}, "keys": {}}

    def _save_data(self):
        with self.db_lock:
            with open(self.db_file, 'w', encoding='utf-8') as f:
                json.dump(self.data, f, indent=4, ensure_ascii=False)

    def get_user(self, user_id):
        return self.data["users"].get(str(user_id))

    def create_user(self, user_id):
        user_id_str = str(user_id)
        if user_id_str not in self.data["users"]:
            self.data["users"][user_id_str] = {
                "state": States.NORMAL,
                "credits": 0,
                "sender_email": None,
                "sender_password": None,
                "created_at": datetime.now().isoformat(),
                "temp_data": {}
            }
            self._save_data()
            logger.info(f"Nuevo usuario creado: {user_id}")
            return True
        return False

    def update_user(self, user_id, key, value):
        user_id_str = str(user_id)
        if user_id_str in self.data["users"]:
            self.data["users"][user_id_str][key] = value
            self._save_data()

    def get_all_users(self):
        return self.data["users"]

    def delete_user(self, user_id):
        user_id_str = str(user_id)
        if user_id_str in self.data["users"]:
            del self.data["users"][user_id_str]
            self._save_data()
            return True
        return False

    def create_key(self, credits):
        key = str(uuid.uuid4())
        self.data["keys"][key] = {
            "credits": credits,
            "used": False,
            "used_by": None,
            "used_at": None
        }
        self._save_data()
        return key

    def redeem_key(self, user_id, key):
        if key in self.data["keys"] and not self.data["keys"][key]["used"]:
            key_data = self.data["keys"][key]
            credits_to_add = key_data["credits"]
            
            user = self.get_user(user_id)
            user["credits"] += credits_to_add
            
            key_data["used"] = True
            key_data["used_by"] = user_id
            key_data["used_at"] = datetime.now().isoformat()
            
            self._save_data()
            logger.info(f"Usuario {user_id} canjeó la clave {key} por {credits_to_add} créditos.")
            return credits_to_add
        return None

    def get_all_keys(self):
        return self.data["keys"]


# ======================================================================================
# --- GESTOR DE ENVÍO DE CORREOS ---
# ======================================================================================

def send_email(sender_email, sender_password, recipient, subject, body, body_type='plain'):
    """Envía un correo electrónico usando SMTP de Gmail."""
    try:
        msg = MIMEMultipart()
        msg['From'] = sender_email
        msg['To'] = recipient
        msg['Subject'] = subject
        msg.attach(MIMEText(body, body_type)) # 'plain' o 'html'

        server = smtplib.SMTP('smtp.gmail.com', 587)
        server.starttls()
        server.login(sender_email, sender_password)
        text = msg.as_string()
        server.sendmail(sender_email, recipient, text)
        server.quit()
        return True, "Correo enviado exitosamente."
    except smtplib.SMTPAuthenticationError:
        logger.error(f"Error de autenticación para {sender_email}. Contraseña de aplicación incorrecta o acceso no permitido.")
        return False, "Error de autenticación. Verifica tu email y contraseña de aplicación."
    except Exception as e:
        logger.error(f"Error inesperado al enviar correo desde {sender_email}: {e}")
        return False, f"Error inesperado: {e}"


# ======================================================================================
# --- MENÚS Y TECLADOS (KEYBOARDS) ---
# ======================================================================================

def get_user_menu():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("⚙️ Configurar Cuenta", callback_data='setup'),
        types.InlineKeyboardButton("📧 Enviar Correo", callback_data='send'),
        types.InlineKeyboardButton("➕ Añadir Créditos", callback_data='redeem_menu'),
        types.InlineKeyboardButton("ℹ️ Mi Estado", callback_data='my_status')
    )
    return markup

def get_admin_menu():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("🔑 Generar Clave", callback_data='admin_generate_key'),
        types.InlineKeyboardButton("👤 Gestionar Usuario", callback_data='admin_manage_user'),
        types.InlineKeyboardButton("📄 Ver Usuarios", callback_data='admin_view_users_page_0'),
        types.InlineKeyboardButton("🔑 Ver Claves", callback_data='admin_view_keys_page_0'),
        types.InlineKeyboardButton("💬 Anuncio Global", callback_data='admin_broadcast'),
        types.InlineKeyboardButton("🔙 Menú Principal", callback_data='main_menu')
    )
    return markup

def get_cancel_button(text="Cancelar", callback="cancel"):
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton(f"❌ {text}", callback_data=callback))
    return markup

def get_confirmation_keyboard(yes_callback, no_callback):
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("✅ Sí, proceder", callback_data=yes_callback),
        types.InlineKeyboardButton("❌ No, cancelar", callback_data=no_callback)
    )
    return markup

def get_email_body_type_keyboard():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("📄 Texto Plano", callback_data='body_type_plain'),
        types.InlineKeyboardButton("🌐 HTML", callback_data='body_type_html')
    )
    return markup

def get_pagination_keyboard(total_items, page, items_per_page, callback_prefix):
    markup = types.InlineKeyboardMarkup()
    total_pages = (total_items + items_per_page - 1) // items_per_page
    row = []
    if page > 0:
        row.append(types.InlineKeyboardButton("<< Anterior", callback_data=f"{callback_prefix}_{page - 1}"))
    
    row.append(types.InlineKeyboardButton(f"Pág {page + 1}/{total_pages}", callback_data="no_action"))
    
    if page < total_pages - 1:
        row.append(types.InlineKeyboardButton("Siguiente >>", callback_data=f"{callback_prefix}_{page + 1}"))
        
    markup.row(*row)
    markup.add(types.InlineKeyboardButton("🔙 Volver al panel", callback_data="admin_panel"))
    return markup


# ======================================================================================
# --- FUNCIONES DE UTILIDAD ---
# ======================================================================================

db = DatabaseManager(DATABASE_FILE)
bot = telebot.TeleBot(TOKEN)

def is_admin(user_id):
    return user_id == ADMIN_ID

def update_user_state(user_id, state, temp_data=None):
    db.update_user(user_id, "state", state)
    if temp_data is not None:
        db.update_user(user_id, "temp_data", temp_data)
    elif state == States.NORMAL:
        db.update_user(user_id, "temp_data", {})

def get_user_state(user_id):
    user_data = db.get_user(user_id)
    return user_data['state'] if user_data else States.NORMAL


# ======================================================================================
# --- MANEJADORES DE COMANDOS (/start, /admin) ---
# ======================================================================================

@bot.message_handler(commands=['start', 'help'])
def command_start(message):
    user_id = message.from_user.id
    db.create_user(user_id)
    update_user_state(user_id, States.NORMAL)
    bot.send_message(
        message.chat.id,
        "¡Hola! 👋 Soy tu bot para envíos masivos de correos.\n\n"
        "Usa los botones de abajo para empezar.",
        reply_markup=get_user_menu(),
        parse_mode='Markdown'
    )

@bot.message_handler(commands=['admin'])
def command_admin(message):
    user_id = message.from_user.id
    if not is_admin(user_id):
        bot.reply_to(message, "⛔ No tienes permisos para acceder a este comando.")
        return
    
    update_user_state(user_id, States.NORMAL)
    bot.send_message(
        message.chat.id,
        "👑 *Panel de Administración*",
        reply_markup=get_admin_menu(),
        parse_mode='Markdown'
    )

# ======================================================================================
# --- MANEJADOR DE CALLBACKS (Botones) ---
# ======================================================================================

@bot.callback_query_handler(func=lambda call: True)
def handle_callback_query(call):
    user_id = call.from_user.id
    chat_id = call.message.chat.id
    message_id = call.message.message_id
    
    db.create_user(user_id) # Asegura que el usuario exista
    
    # --- Acciones Generales ---
    if call.data == 'cancel':
        update_user_state(user_id, States.NORMAL)
        bot.edit_message_text("Operación cancelada.", chat_id, message_id)
        command_start(call.message) # Muestra el menú principal de nuevo
        return

    if call.data == 'main_menu':
        update_user_state(user_id, States.NORMAL)
        bot.edit_message_text(
            "¡Hola! 👋 Soy tu bot para envíos masivos de correos.",
            chat_id, message_id, reply_markup=get_user_menu()
        )
        return
        
    if call.data == 'admin_panel':
        if not is_admin(user_id): return
        update_user_state(user_id, States.NORMAL)
        bot.edit_message_text(
            "👑 *Panel de Administración*",
            chat_id, message_id, reply_markup=get_admin_menu(), parse_mode='Markdown'
        )
        return

    # --- Flujo de Usuario ---
    if call.data == 'setup':
        update_user_state(user_id, States.WAITING_EMAIL)
        bot.edit_message_text(
            "⚙️ *Configuración de Cuenta*\n\n"
            "Por favor, ingresa tu dirección de correo de Gmail (ej. `tu.correo@gmail.com`).",
            chat_id, message_id, reply_markup=get_cancel_button(), parse_mode='Markdown'
        )
    
    elif call.data == 'redeem_menu':
        update_user_state(user_id, States.WAITING_REDEEM_KEY)
        bot.edit_message_text(
            "➕ *Añadir Créditos*\n\n"
            "Ingresa la clave de activación que te proporcionó el administrador.",
            chat_id, message_id, reply_markup=get_cancel_button(), parse_mode='Markdown'
        )
        
    elif call.data == 'my_status':
        user_data = db.get_user(user_id)
        created_date = datetime.fromisoformat(user_data['created_at']).strftime('%d/%m/%Y')
        status_msg = (
            f"ℹ️ *Estado de tu Cuenta*\n\n"
            f"📧 **Correo Configurado**: `{user_data.get('sender_email', 'No configurado')}`\n"
            f"💰 **Créditos Disponibles**: `{user_data.get('credits', 0)}`\n"
            f"🗓️ **Miembro desde**: `{created_date}`"
        )
        bot.edit_message_text(status_msg, chat_id, message_id, parse_mode='Markdown', reply_markup=get_cancel_button("Volver", "main_menu"))
    
    elif call.data == 'send':
        user_data = db.get_user(user_id)
        if not user_data.get('sender_email') or not user_data.get('sender_password'):
            bot.answer_callback_query(call.id, "Primero debes configurar tu cuenta.", show_alert=True)
            return
        if user_data.get('credits', 0) <= 0:
            bot.answer_callback_query(call.id, "No tienes créditos para enviar correos.", show_alert=True)
            return
        update_user_state(user_id, States.WAITING_RECIPIENT)
        bot.edit_message_text(
            "📧 *Nuevo Envío (Paso 1/5)*\n\n"
            "Ingresa el correo del **destinatario**.",
            chat_id, message_id, reply_markup=get_cancel_button(), parse_mode='Markdown'
        )

    elif call.data.startswith('body_type_'):
        body_type = call.data.split('_')[-1] # 'plain' o 'html'
        user_data = db.get_user(user_id)
        temp_data = user_data.get('temp_data', {})
        temp_data[TempData.BODY_TYPE] = body_type
        
        update_user_state(user_id, States.WAITING_BODY_CONTENT, temp_data)
        
        body_prompt = "Escribe el cuerpo del mensaje."
        if body_type == 'html':
            body_prompt += "\nPuedes usar etiquetas HTML como `<b>texto en negrita</b>` o `<i>cursiva</i>`."
            
        bot.edit_message_text(
            f"📧 *Nuevo Envío (Paso 5/5)*\n\n{body_prompt}",
            chat_id, message_id, reply_markup=get_cancel_button(), parse_mode='Markdown'
        )
        
    elif call.data == 'confirm_send':
        user_data = db.get_user(user_id)
        temp_data = user_data.get('temp_data', {})
        
        # Iniciar el proceso de envío
        bot.edit_message_text(f"⏳ Enviando *{temp_data[TempData.SEND_COUNT]}* correos... Esto puede tardar.", chat_id, message_id, parse_mode='Markdown')
        
        sent_successfully = 0
        for i in range(temp_data[TempData.SEND_COUNT]):
            subject = f"{temp_data[TempData.SUBJECT]} [{uuid.uuid4().hex[:6]}]" # Añadir ID único para evitar spam filters
            success, result_message = send_email(
                user_data['sender_email'],
                user_data['sender_password'],
                temp_data[TempData.RECIPIENT],
                subject,
                temp_data[TempData.BODY],
                temp_data[TempData.BODY_TYPE]
            )
            if success:
                sent_successfully += 1
                time.sleep(1.5) # Pausa para no saturar el servidor SMTP
            else:
                bot.send_message(chat_id, f"🛑 **Error Crítico en Envío**\nEl envío se detuvo después de {sent_successfully} correos.\n*Motivo*: {result_message}", parse_mode='Markdown')
                break # Detener el bucle en caso de error
        
        if sent_successfully > 0:
            new_credits = user_data['credits'] - sent_successfully
            db.update_user(user_id, 'credits', new_credits)
            bot.send_message(chat_id, f"✅ ¡Envío completado! Se enviaron *{sent_successfully}* correos.\nTe quedan *{new_credits}* créditos.", parse_mode='Markdown')
        
        update_user_state(user_id, States.NORMAL)
        command_start(call.message) # Volver al menú
    
    # --- Flujo de Administrador ---
    elif call.data == 'admin_generate_key':
        update_user_state(user_id, States.ADMIN_KEY_CREDITS)
        bot.edit_message_text(
            "🔑 *Generar Clave*\n\n"
            "¿Cuántos créditos debe tener esta clave? Ingresa un número.",
            chat_id, message_id, reply_markup=get_cancel_button("Cancelar", "admin_panel")
        )

    elif call.data.startswith('admin_view_users_page_'):
        page = int(call.data.split('_')[-1])
        users = db.get_all_users()
        users_list = list(users.items())
        items_per_page = 5
        
        start_index = page * items_per_page
        end_index = start_index + items_per_page
        page_items = users_list[start_index:end_index]
        
        text = "📄 *Lista de Usuarios*\n\n"
        if not page_items:
            text += "No hay usuarios en esta página."
        else:
            for uid, data in page_items:
                text += f"👤 `ID: {uid}`\n"
                text += f"   💰 Créditos: {data['credits']}\n"
                text += f"   📧 Email: `{data.get('sender_email', 'N/A')}`\n"
                text += "-------------------\n"

        markup = get_pagination_keyboard(len(users_list), page, items_per_page, "admin_view_users_page")
        bot.edit_message_text(text, chat_id, message_id, reply_markup=markup, parse_mode='Markdown')
        
    elif call.data.startswith('admin_view_keys_page_'):
        page = int(call.data.split('_')[-1])
        keys = db.get_all_keys()
        keys_list = list(keys.items())
        items_per_page = 5

        start_index = page * items_per_page
        end_index = start_index + items_per_page
        page_items = keys_list[start_index:end_index]

        text = "🔑 *Lista de Claves Generadas*\n\n"
        if not page_items:
            text += "No hay claves en esta página."
        else:
            for key, data in page_items:
                used_status = "✅ Usada" if data['used'] else "❌ Sin usar"
                text += f"Clave: `{key}`\n"
                text += f"   💰 Créditos: {data['credits']} | {used_status}\n"
                if data['used']:
                     text += f"   👤 Por: `{data['used_by']}`\n"
                text += "-------------------\n"
        
        markup = get_pagination_keyboard(len(keys_list), page, items_per_page, "admin_view_keys_page")
        bot.edit_message_text(text, chat_id, message_id, reply_markup=markup, parse_mode='Markdown')

    elif call.data == 'admin_broadcast':
        update_user_state(user_id, States.ADMIN_BROADCAST)
        bot.edit_message_text(
            "📢 *Anuncio Global*\n\n"
            "Escribe el mensaje que quieres enviar a todos los usuarios del bot. "
            "Se enviará tal cual lo escribas.",
            chat_id, message_id, reply_markup=get_cancel_button("Cancelar", "admin_panel")
        )
        
    elif call.data == 'admin_manage_user':
        update_user_state(user_id, States.ADMIN_MANAGE_USER_SEARCH)
        bot.edit_message_text(
            "👤 *Gestionar Usuario*\n\n"
            "Ingresa el ID numérico del usuario que deseas gestionar.",
            chat_id, message_id, reply_markup=get_cancel_button("Cancelar", "admin_panel")
        )
    
    elif call.data.startswith('manage_user_'):
        action = call.data.split('_')[2]
        user_data = db.get_user(user_id)
        target_user_id = user_data['temp_data'][TempData.TARGET_USER_ID]
        
        if action == "addcredits":
            update_user_state(user_id, States.ADMIN_ADD_CREDITS, {TempData.TARGET_USER_ID: target_user_id})
            bot.edit_message_text(f"➕ Ingresa la cantidad de créditos a *añadir* al usuario `{target_user_id}`.", chat_id, message_id, parse_mode='Markdown')
        elif action == "removecredits":
            update_user_state(user_id, States.ADMIN_REMOVE_CREDITS, {TempData.TARGET_USER_ID: target_user_id})
            bot.edit_message_text(f"➖ Ingresa la cantidad de créditos a *quitar* al usuario `{target_user_id}`.", chat_id, message_id, parse_mode='Markdown')
        elif action == 'delete':
            update_user_state(user_id, States.ADMIN_DELETE_USER_CONFIRM, {TempData.TARGET_USER_ID: target_user_id})
            markup = get_confirmation_keyboard("confirm_delete_user", "admin_panel")
            bot.edit_message_text(f"🚨 **¡ATENCIÓN!** 🚨\n\n¿Estás seguro de que quieres borrar al usuario `{target_user_id}`? Esta acción es irreversible y eliminará todos sus datos.", chat_id, message_id, reply_markup=markup, parse_mode='Markdown')
    
    elif call.data == 'confirm_delete_user':
        target_user_id = db.get_user(user_id)['temp_data'][TempData.TARGET_USER_ID]
        if db.delete_user(target_user_id):
            bot.edit_message_text(f"✅ Usuario `{target_user_id}` borrado con éxito.", chat_id, message_id, parse_mode='Markdown')
        else:
            bot.edit_message_text(f"❌ No se pudo borrar al usuario `{target_user_id}`.", chat_id, message_id, parse_mode='Markdown')
        update_user_state(user_id, States.NORMAL)
        bot.send_message(chat_id, "Regresando al panel...", reply_markup=get_admin_menu())

    bot.answer_callback_query(call.id) # Confirma la recepción del callback


# ======================================================================================
# --- MANEJADOR DE MENSAJES DE TEXTO ---
# ======================================================================================

@bot.message_handler(content_types=['text'])
def handle_text_messages(message):
    user_id = message.from_user.id
    chat_id = message.chat.id
    text = message.text.strip()
    
    db.create_user(user_id) # Asegura que el usuario exista
    user_data = db.get_user(user_id)
    state = user_data.get('state', States.NORMAL)
    temp_data = user_data.get('temp_data', {})
    
    # === LÓGICA DE ESTADOS DEL USUARIO ===
    if state == States.WAITING_EMAIL:
        if "@" not in text or "." not in text:
            bot.reply_to(message, "❌ Correo inválido. Asegúrate de que tenga un formato correcto (ej. `correo@dominio.com`).")
            return
        db.update_user(user_id, 'sender_email', text)
        update_user_state(user_id, States.WAITING_PASSWORD)
        bot.send_message(
            chat_id,
            "✅ Email guardado.\n\n"
            "Ahora, ingresa tu **contraseña de aplicación** de Google.\n\n"
            "⚠️ *Importante*: Esta no es tu contraseña normal. Es una clave de 16 caracteres sin espacios que generas en la sección 'Seguridad' de tu cuenta de Google.",
            parse_mode='Markdown'
        )
    
    elif state == States.WAITING_PASSWORD:
        if len(text.replace(" ", "")) != 16:
            bot.reply_to(message, "❌ La contraseña de aplicación debe tener 16 caracteres. Inténtalo de nuevo.")
            return
        db.update_user(user_id, 'sender_password', text.replace(" ", ""))
        update_user_state(user_id, States.NORMAL)
        bot.send_message(chat_id, "✅ ¡Configuración completa! Ya puedes enviar correos.", reply_markup=get_user_menu())

    elif state == States.WAITING_REDEEM_KEY:
        credits = db.redeem_key(user_id, text)
        if credits is not None:
            new_total = db.get_user(user_id)['credits']
            bot.send_message(chat_id, f"🎉 ¡Éxito! Se añadieron *{credits}* créditos. Tu nuevo total es *{new_total}*.", parse_mode='Markdown')
        else:
            bot.send_message(chat_id, "❌ Clave inválida o ya utilizada.")
        update_user_state(user_id, States.NORMAL)
        command_start(message)
        
    elif state == States.WAITING_RECIPIENT:
        if "@" not in text or "." not in text:
            bot.reply_to(message, "❌ Correo de destinatario inválido. Vuelve a intentarlo.")
            return
        temp_data[TempData.RECIPIENT] = text
        update_user_state(user_id, States.WAITING_SEND_COUNT, temp_data)
        bot.send_message(chat_id, "📧 *Nuevo Envío (Paso 2/5)*\n\n¿Cuántos correos idénticos quieres enviar a este destinatario?", parse_mode='Markdown')

    elif state == States.WAITING_SEND_COUNT:
        try:
            count = int(text)
            if count <= 0: raise ValueError
            if count > user_data['credits']:
                bot.reply_to(message, f"❌ No tienes suficientes créditos. Tienes {user_data['credits']} y quieres enviar {count}.")
                return
            temp_data[TempData.SEND_COUNT] = count
            update_user_state(user_id, States.WAITING_SUBJECT, temp_data)
            bot.send_message(chat_id, "📧 *Nuevo Envío (Paso 3/5)*\n\nAhora, escribe el **asunto** del correo.", parse_mode='Markdown')
        except (ValueError, TypeError):
            bot.reply_to(message, "❌ Ingresa un número válido y positivo.")

    elif state == States.WAITING_SUBJECT:
        temp_data[TempData.SUBJECT] = text
        update_user_state(user_id, States.WAITING_BODY_TYPE, temp_data)
        bot.send_message(
            chat_id, 
            "📧 *Nuevo Envío (Paso 4/5)*\n\n¿Qué tipo de contenido tendrá tu correo?", 
            reply_markup=get_email_body_type_keyboard(), 
            parse_mode='Markdown'
        )

    elif state == States.WAITING_BODY_CONTENT:
        temp_data[TempData.BODY] = text
        update_user_state(user_id, States.WAITING_SEND_CONFIRMATION, temp_data)
        
        summary = (
            f"🚨 *Confirmación de Envío*\n\n"
            f"Vas a enviar lo siguiente:\n"
            f" destinatario: `{temp_data[TempData.RECIPIENT]}`\n"
            f" Cantidad: *{temp_data[TempData.SEND_COUNT]}* correos\n"
            f" Asunto: `{temp_data[TempData.SUBJECT]}`\n"
            f" Formato: `{temp_data[TempData.BODY_TYPE]}`\n\n"
            f"Esto consumirá *{temp_data[TempData.SEND_COUNT]}* de tus créditos. ¿Estás seguro?"
        )
        markup = get_confirmation_keyboard('confirm_send', 'cancel')
        bot.send_message(chat_id, summary, reply_markup=markup, parse_mode='Markdown')
        
    # === LÓGICA DE ESTADOS DEL ADMINISTRADOR ===
    elif is_admin(user_id):
        if state == States.ADMIN_KEY_CREDITS:
            try:
                credits = int(text)
                if credits <= 0: raise ValueError
                key = db.create_key(credits)
                bot.send_message(chat_id, f"🔑 ¡Clave generada!\n\n`{key}`\n\nCon *{credits}* créditos.", parse_mode='Markdown')
                logger.info(f"Admin {user_id} generó clave {key} con {credits} créditos.")
            except (ValueError, TypeError):
                bot.reply_to(message, "❌ Ingresa un número válido y positivo.")
            update_user_state(user_id, States.NORMAL)
            command_admin(message)

        elif state == States.ADMIN_BROADCAST:
            users = db.get_all_users()
            sent_count = 0
            failed_count = 0
            bot.send_message(chat_id, f"📢 Enviando anuncio a {len(users)} usuarios... Por favor, espera.")
            for uid in users:
                try:
                    bot.send_message(uid, f"📢 *Anuncio del Administrador:*\n\n{text}", parse_mode='Markdown')
                    sent_count += 1
                    time.sleep(0.1) # Evita rate limits de Telegram
                except Exception as e:
                    failed_count += 1
                    logger.warning(f"No se pudo enviar anuncio a {uid}: {e}")
            bot.send_message(chat_id, f"✅ Anuncio enviado a *{sent_count}* usuarios.\n❌ Falló en *{failed_count}* usuarios.")
            update_user_state(user_id, States.NORMAL)
            command_admin(message)

        elif state == States.ADMIN_MANAGE_USER_SEARCH:
            try:
                target_id = int(text)
                target_user_data = db.get_user(target_id)
                if not target_user_data:
                    bot.reply_to(message, "❌ No se encontró un usuario con ese ID.")
                    return
                
                update_user_state(user_id, States.NORMAL, {TempData.TARGET_USER_ID: target_id})
                created_date = datetime.fromisoformat(target_user_data['created_at']).strftime('%d/%m/%Y')
                
                manage_text = (
                    f"👤 *Gestionando a*: `{target_id}`\n\n"
                    f"📧 **Email**: `{target_user_data.get('sender_email', 'N/A')}`\n"
                    f"💰 **Créditos**: `{target_user_data.get('credits', 0)}`\n"
                    f"🗓️ **Miembro desde**: `{created_date}`\n\n"
                    "¿Qué deseas hacer?"
                )
                markup = types.InlineKeyboardMarkup(row_width=2)
                markup.add(
                    types.InlineKeyboardButton("➕ Añadir Créditos", callback_data='manage_user_addcredits'),
                    types.InlineKeyboardButton("➖ Quitar Créditos", callback_data='manage_user_removecredits'),
                    types.InlineKeyboardButton("❌ Borrar Usuario", callback_data='manage_user_delete'),
                    types.InlineKeyboardButton("🔙 Volver al Panel", callback_data='admin_panel')
                )
                bot.send_message(chat_id, manage_text, reply_markup=markup, parse_mode='Markdown')
                
            except (ValueError, TypeError):
                bot.reply_to(message, "❌ Ingresa un ID de usuario numérico válido.")

        elif state == States.ADMIN_ADD_CREDITS:
            try:
                credits_to_add = int(text)
                target_user_id = temp_data[TempData.TARGET_USER_ID]
                target_user_data = db.get_user(target_user_id)
                new_credits = target_user_data['credits'] + credits_to_add
                db.update_user(target_user_id, 'credits', new_credits)
                bot.send_message(chat_id, f"✅ Se añadieron *{credits_to_add}* créditos al usuario `{target_user_id}`. Nuevo total: *{new_credits}*.", parse_mode='Markdown')
                bot.send_message(target_user_id, f"🎉 ¡Recibiste *{credits_to_add}* créditos del administrador! Ahora tienes *{new_credits}*.", parse_mode='Markdown')
            except (ValueError, TypeError):
                bot.reply_to(message, "❌ Ingresa un número válido.")
            update_user_state(user_id, States.NORMAL)
            command_admin(message)

        elif state == States.ADMIN_REMOVE_CREDITS:
            try:
                credits_to_remove = int(text)
                target_user_id = temp_data[TempData.TARGET_USER_ID]
                target_user_data = db.get_user(target_user_id)
                new_credits = max(0, target_user_data['credits'] - credits_to_remove)
                db.update_user(target_user_id, 'credits', new_credits)
                bot.send_message(chat_id, f"✅ Se quitaron *{credits_to_remove}* créditos al usuario `{target_user_id}`. Nuevo total: *{new_credits}*.", parse_mode='Markdown')
            except (ValueError, TypeError):
                bot.reply_to(message, "❌ Ingresa un número válido.")
            update_user_state(user_id, States.NORMAL)
            command_admin(message)


# ======================================================================================
# --- INICIO DEL BOT (POLLING ROBUSTO) ---
# ======================================================================================

if __name__ == '__main__':
    logger.info("Iniciando el bot...")
    while True:
        try:
            logger.info("El bot está en línea y escuchando actualizaciones.")
            bot.polling(none_stop=True, interval=0, timeout=20)
        except Exception as e:
            logger.error(f"¡El bot se ha caído! Error: {e}")
            logger.info("Reiniciando en 10 segundos...")
            time.sleep(10)
        except KeyboardInterrupt:
            logger.info("Apagando el bot por solicitud del usuario (Ctrl+C).")
            break # Sale del bucle y termina el programa
        
        except Exception as e:
            logger.error(f"¡El bot se ha caído! Error: {e}")
            logger.info("Reiniciando en 10 segundos...")
            time.sleep(10)
        