

# Telegram Mass Mailer Bot (Spammer)

## ⚠️ Uso educativo y ético

**Este bot fue diseñado únicamente para pruebas educativas, pentesting ético y automatización legítima en cuentas propias, nunca para fines ilícitos ni violar políticas de Telegram o servidores de correo. El uso indebido es responsabilidad exclusiva del usuario.**

***

## Características

- Envío masivo de correos electrónicos (Gmail) controlado por créditos.
- Sistema de cuentas por usuario (correo y clave de aplicación).
- Menú interactivo para configurar correo, enviar mensajes, canjear claves.
- Panel de administración: generar claves de crédito, ver usuarios, enviar anuncios globales.
- Control antispam y rate-limit para evitar bloqueos.
- Compatible con Replit y auto-keep-alive vía UptimeRobot/Flask.

***

## Instalación

1. **Clona el repositorio o crea un archivo en Replit:**
    ```bash
    git clone https://github.com/tuusuario/spammer-bot.git
    ```

2. **Instala dependencias:**
    ```bash
    pip install pyTelegramBotAPI python-dotenv flask
    ```

3. **Configura tu .env o variables en el código:**
    ```
    TELEGRAM_TOKEN=tu_token_de_bot
    ADMIN_ID=tu_id_de_usuario
    ```

4. **Arranca el bot:**
    ```bash
    python bot.py
    ```

5. (Opcional) **Activa keep_alive para 24/7 en Replit:**
    - Añade `keep_alive.py` con Flask y pon `from keep_alive import keep_alive` y `keep_alive()` en tu `bot.py`.
    - Configura [UptimeRobot](https://uptimerobot.com/) para ping.

***

## Uso básico

- `/start` — Inicia el bot y muestra menú principal.
- `/help` — Muestra ayuda y comandos.
- Configura tu cuenta Gmail con clave de aplicación.
- Canjea claves VIP para obtener créditos.
- Envía correos masivos con control de créditos y reportes.

***

## Comandos de Administrador

- `/admin` — Accede al panel.
- `/key <cantidad>` — Genera clave VIP para créditos.
- `/broadcast <mensaje>` — Envía un anuncio a todos los usuarios.
- `/debug`, `/report`, `/stats` — Obtén información avanzada y reportes gráficos.

***

## Seguridad

- Los datos de usuario y clave nunca deben compartirse ni usarse para campañas externas.
- Corre el bot sólo en cuentas propias y con consentimiento.

***

## Créditos y licencia

Desarrollado por **Alvaro Manzo** (@Alvaro-Manzo) para fines educativos y pruebas éticas.

Licencia: [MIT](LICENSE)

***

¿Dudas, errores o necesitas soporte? Contáctame
CORREO: jogobonito029@gmail.com

***

**Advertencia legal:** El uso para fines no éticos o contra políticas de servicio puede llevar al bloqueo de tu cuenta, correo o acciones legales. Usa siempre bajo tu propio riesgo y responsabilidad.

