import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

SMTP_SERVER = os.environ.get("SPRING_MAIL_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.environ.get("SPRING_MAIL_PORT", "587"))
SENDER_EMAIL = os.environ.get("SPRING_MAIL_USERNAME", "")
APP_PASSWORD = os.environ.get("SPRING_MAIL_PASSWORD", "")
RECIPIENT_EMAIL = os.environ.get("TEST_RECIPIENT_EMAIL", SENDER_EMAIL)

if not SENDER_EMAIL or not APP_PASSWORD:
    raise SystemExit("Please set SPRING_MAIL_USERNAME and SPRING_MAIL_PASSWORD environment variables.")

msg = MIMEMultipart()
msg["From"] = SENDER_EMAIL
msg["To"] = RECIPIENT_EMAIL
msg["Subject"] = "🚨 [Smart City AI] Gmail SMTP Verification Test"

body = f"""
====================================================
SMART CITY AI PLATFORM — SMTP VERIFICATION ALERT
====================================================

Hello Admin,

This is a test notification confirming that Gmail SMTP integration
is working properly for {RECIPIENT_EMAIL}!

System Status: ONLINE
AI Conflict Detection Engine: ACTIVE
ML Microservice: CONNECTED

----------------------------------------------------
http://localhost:8080/
"""

msg.attach(MIMEText(body, "plain"))

try:
    print(f"--> Connecting to {SMTP_SERVER}:{SMTP_PORT}...")
    server = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
    server.starttls()
    print("--> Authenticating with Gmail App Password...")
    server.login(SENDER_EMAIL, APP_PASSWORD)
    print(f"--> Sending test email to {RECIPIENT_EMAIL}...")
    server.sendmail(SENDER_EMAIL, RECIPIENT_EMAIL, msg.as_string())
    server.quit()
    print(f"\n[SUCCESS] SMTP Email sent successfully to {RECIPIENT_EMAIL}! Please check your Inbox.")
except Exception as e:
        print(f"\n[ERROR] Failed to send email: {e}")
