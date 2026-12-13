"""
Module: SMTP Email Dispatcher & Template Engine (email_sender.py)
Provides secure local SMTP credential storage, connection testing,
personalized consultative HTML/plaintext email generation, and rate-limited batch dispatching.
"""
import os
import json
import smtplib
import ssl
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Dict, Any, Optional, Tuple
from config import BASE_DIR

CONFIG_FILE = os.path.join(BASE_DIR, "smtp_config.json")

DEFAULT_SMTP_CONFIG = {
    "smtp_host": "smtp.gmail.com",
    "smtp_port": 587,
    "smtp_user": "",
    "smtp_password": "",
    "sender_name": "Harsh Patel | Epexio Techno Solutions",
    "use_tls": True,
    "use_ssl": False
}

def load_smtp_config() -> Dict[str, Any]:
    """Loads saved SMTP settings from local json configuration."""
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
                config = dict(DEFAULT_SMTP_CONFIG)
                config.update(saved)
                return config
        except Exception:
            pass
    return dict(DEFAULT_SMTP_CONFIG)

def save_smtp_config(
    host: str,
    port: int,
    username: str,
    password: str,
    sender_name: str = "Harsh Patel | Epexio Techno Solutions",
    use_tls: bool = True,
    use_ssl: bool = False
) -> bool:
    """Saves SMTP credentials to local configuration file."""
    config = {
        "smtp_host": host.strip(),
        "smtp_port": int(port),
        "smtp_user": username.strip(),
        "smtp_password": password.strip(),
        "sender_name": sender_name.strip(),
        "use_tls": bool(use_tls),
        "use_ssl": bool(use_ssl)
    }
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2)
        return True
    except Exception:
        return False

def test_smtp_connection(config: Dict[str, Any]) -> Tuple[bool, str]:
    """Tests connection and authentication with the configured SMTP server."""
    host = config.get("smtp_host", "").strip()
    port = int(config.get("smtp_port", 587))
    user = config.get("smtp_user", "").strip()
    password = config.get("smtp_password", "").strip()
    use_ssl = bool(config.get("use_ssl", False))
    use_tls = bool(config.get("use_tls", True))

    if not host or not user or not password:
        return False, "Host, Username, and App Password are all required."

    try:
        if use_ssl or port == 465:
            context = ssl.create_default_context()
            with smtplib.SMTP_SSL(host, port, context=context, timeout=10) as server:
                server.login(user, password)
                return True, f"Successfully authenticated with {host}:{port} as {user}!"
        else:
            with smtplib.SMTP(host, port, timeout=10) as server:
                server.ehlo()
                if use_tls:
                    context = ssl.create_default_context()
                    server.starttls(context=context)
                    server.ehlo()
                server.login(user, password)
                return True, f"Successfully authenticated with {host}:{port} as {user}!"
    except smtplib.SMTPAuthenticationError as e:
        return False, f"Authentication Failed (Error {e.smtp_code}): Check your App Password or Username."
    except smtplib.SMTPConnectError as e:
        return False, f"Connection Failed: Could not connect to {host}:{port}."
    except Exception as e:
        return False, f"SMTP Error: {str(e)}"

class EmailDraft(dict):
    """
    Dual-mode email container supporting both dictionary key lookup (draft['subject'])
    and tuple unpacking (subject, body_text, body_html = draft).
    """
    def __iter__(self):
        yield self["subject"]
        yield self["body_text"]
        yield self["body_html"]

def generate_default_email(lead: Dict[str, Any]) -> EmailDraft:
    """
    Generates tailored subject, plain text body, and responsive HTML email
    representing Epexio Techno Solutions (Harsh Patel).
    Returns: EmailDraft (supports both dict indexing and tuple unpacking)
    """
    raw_name = lead.get("business_name", "Valued Business").strip()
    clean_name = raw_name.split("-")[0].split("|")[0].strip() or "Valued Partner"
    district = lead.get("district", "your city").strip()
    category = lead.get("industry_category", "business").strip()
    rating = float(lead.get("rating", 0.0) or 0.0)
    reviews = int(lead.get("review_count", 0) or 0)
    track_type = lead.get("lead_track", "FRESH")
    service = lead.get("target_track", "WEB_DEV")

    # Subject Line
    if service == "ECOMM_APP":
        subject = f"B2B ordering portal concept for {clean_name} - Epexio"
        angle_text = (
            f"Came across {clean_name} while reviewing commercial suppliers and manufacturers around {district}. "
            "Most distributors we work with spend valuable hours daily managing dealer inquiries and handwritten order sheets. "
            "We engineer streamlined digital product catalogs and mobile ordering portals that allow your dealers to view stock and place orders in seconds."
        )
        cta_text = "Would you be open to a brief 5-minute call, or may I share a quick 2-minute video demo of our ordering system?"
    elif service == "DIGITAL_MKTG":
        subject = f"Creative branding & social retainer preview for {clean_name}"
        angle_text = (
            f"Love what you have built at {clean_name} in {district}! "
            f"For an active {category}, keeping a consistent flow of high-quality festival posts, Instagram reels, and branding keeps walk-ins steady and turns online viewers into regular customers."
        )
        cta_text = "We have prepared a sample 3-post creative set designed specifically around your brand. Would you be open to taking a look?"
    elif track_type == "AUTHORITY" or reviews >= 15:
        subject = f"Official digital portfolio for {clean_name} ({rating:.1f}★ reputation)"
        angle_text = (
            f"It was wonderful to see your outstanding {rating:.1f}★ reputation across {reviews}+ client reviews in {district}. It clearly reflects the deep trust you've built locally. "
            "While your local reputation is exceptional, we noticed you don't currently have an official central website linked to your profile. "
            "Many high-intent clients searching online look for an official portal to verify services and get in touch directly."
        )
        cta_text = f"Would you be open to a brief 5-minute call, or may I share a quick sample concept of how an official digital portfolio could look for {clean_name}?"
    else:
        subject = f"Quick question regarding digital presence for {clean_name} - Epexio"
        angle_text = (
            f"First off, congratulations on establishing {clean_name} in {district} — wishing your venture great success! "
            f"For a growing {category}, having a fast, official Google-indexed website early builds instant credibility and ensures new local clients can call you directly instead of browsing competitors."
        )
        cta_text = f"We have drafted a quick, clean 1-page starter website preview tailored for {clean_name}. Would you be open to taking a look whenever convenient?"

    # Plaintext Body
    text_body = (
        f"Hello {clean_name} team,\n\n"
        f"Greetings from Epexio Techno Solutions!\n\n"
        f"{angle_text}\n\n"
        f"My name is Harsh Patel. At Epexio, we partner with emerging businesses, clinics, and MSMEs across Gujarat to engineer high-speed official websites, business software, and digital growth tools.\n\n"
        f"{cta_text}\n\n"
        f"Warm regards,\n"
        f"Harsh Patel\n"
        f"Founder | Epexio Techno Solutions\n"
        f"Phone: +91 90169 50157\n"
        f"Website: https://www.epexio.in\n"
        f"Vadodara, Gujarat, India"
    )

    # Responsive HTML Body
    html_body = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; line-height: 1.6; color: #1a1a1a; margin: 0; padding: 20px; background-color: #f8fafc; }}
  .container {{ max-width: 600px; margin: 0 auto; background: #ffffff; border-radius: 8px; border: 1px solid #e2e8f0; padding: 32px; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.05); }}
  .header {{ border-bottom: 2px solid #0284c7; padding-bottom: 16px; margin-bottom: 24px; }}
  .brand {{ font-size: 20px; font-weight: 700; color: #0f172a; letter-spacing: -0.5px; }}
  .tagline {{ font-size: 13px; color: #64748b; margin-top: 2px; }}
  .content p {{ margin: 0 0 16px 0; font-size: 15px; color: #334155; }}
  .highlight-box {{ background-color: #f0f9ff; border-left: 4px solid #0284c7; padding: 14px 18px; margin: 20px 0; border-radius: 0 6px 6px 0; }}
  .signature {{ margin-top: 28px; padding-top: 20px; border-top: 1px solid #f1f5f9; }}
  .name {{ font-weight: 700; font-size: 16px; color: #0f172a; margin-bottom: 2px; }}
  .title {{ font-size: 13px; color: #64748b; margin-bottom: 12px; }}
  .contact-link {{ font-size: 13px; color: #0284c7; text-decoration: none; margin-right: 16px; }}
</style>
</head>
<body>
  <div class="container">
    <div class="header">
      <div class="brand">⚡ Epexio Techno Solutions</div>
      <div class="tagline">Custom Web Architecture, B2B Software & Digital Growth Systems</div>
    </div>
    <div class="content">
      <p>Hello <strong>{clean_name}</strong> team,</p>
      <p>Greetings from Epexio Techno Solutions!</p>
      <p>{angle_text}</p>
      <div class="highlight-box">
        <p style="margin:0; font-size:14px; color:#0369a1;">
          <strong>Our Focus:</strong> High-speed custom web portals, mobile catalog applications, and dedicated business tech tailored to MSMEs across Gujarat and India.
        </p>
      </div>
      <p>{cta_text}</p>
    </div>
    <div class="signature">
      <div class="name">Harsh Patel</div>
      <div class="title">Founder | Epexio Techno Solutions</div>
      <div>
        <a href="tel:+919016950157" class="contact-link">📞 +91 90169 50157</a>
        <a href="https://www.epexio.in" target="_blank" class="contact-link">🌐 www.epexio.in</a>
      </div>
    </div>
  </div>
</body>
</html>"""

    return EmailDraft({
        "subject": subject,
        "body_text": text_body,
        "body_html": html_body
    })

def send_email(
    to_email: str,
    subject: str,
    body_text: str,
    body_html: Optional[str] = None,
    config: Optional[Dict[str, Any]] = None
) -> Tuple[bool, str]:
    """
    Dispatches a multipart email via configured SMTP server with error isolation.
    Returns (success: bool, error_message: str)
    """
    if not config:
        config = load_smtp_config()

    host = config.get("smtp_host", "").strip()
    port = int(config.get("smtp_port", 587))
    user = config.get("smtp_user", "").strip()
    password = config.get("smtp_password", "").strip()
    sender_name = config.get("sender_name", "Harsh Patel | Epexio Techno Solutions").strip()
    use_ssl = bool(config.get("use_ssl", False))
    use_tls = bool(config.get("use_tls", True))

    if not host or not user or not password:
        return False, "SMTP configuration missing: Host, User, and Password are required."

    if not to_email or "@" not in to_email:
        return False, f"Invalid destination email: '{to_email}'"

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"{sender_name} <{user}>"
    msg["To"] = to_email
    msg["Reply-To"] = user

    part1 = MIMEText(body_text, "plain", "utf-8")
    msg.attach(part1)

    if body_html:
        part2 = MIMEText(body_html, "html", "utf-8")
        msg.attach(part2)

    try:
        if use_ssl or port == 465:
            context = ssl.create_default_context()
            with smtplib.SMTP_SSL(host, port, context=context, timeout=12) as server:
                server.login(user, password)
                server.sendmail(user, [to_email], msg.as_string())
        else:
            with smtplib.SMTP(host, port, timeout=12) as server:
                server.ehlo()
                if use_tls:
                    context = ssl.create_default_context()
                    server.starttls(context=context)
                    server.ehlo()
                server.login(user, password)
                server.sendmail(user, [to_email], msg.as_string())
        return True, "Email dispatched successfully!"
    except smtplib.SMTPRecipientsRefused:
        return False, f"Recipient rejected: {to_email}"
    except smtplib.SMTPAuthenticationError:
        return False, "SMTP authentication failed: check user and password."
    except Exception as e:
        return False, f"Failed sending to {to_email}: {str(e)}"
