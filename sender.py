# sender.py

import smtplib
from email.mime.text import MIMEText

def send_email(sender_email, sender_password, recipient_email, subject, body):
    """
    Envía un correo electrónico usando las credenciales proporcionadas.
    """
    smtp_server = 'smtp.gmail.com'
    smtp_port = 587

    try:
        server = smtplib.SMTP(smtp_server, smtp_port)
        server.starttls()
        server.login(sender_email, sender_password)

        msg = MIMEText(body)
        msg['Subject'] = subject
        msg['From'] = sender_email
        msg['To'] = recipient_email

        server.sendmail(sender_email, recipient_email, msg.as_string())
        server.quit()
        return True, "Correo enviado exitosamente."
    except smtplib.SMTPAuthenticationError:
        return False, "Error de autenticación. Verifica la contraseña de aplicación."
    except smtplib.SMTPRecipientsRefused:
        return False, "Destinatario rechazado. El correo no existe o está mal escrito."
    except smtplib.SMTPException as e:
        return False, f"Ocurrió un error SMTP: {e}"
    except Exception as e:
        return False, f"Ocurrió un error inesperado: {e}"