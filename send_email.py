"""Email the AI-trends update to the user via Gmail.

Reads EMAIL_FROM, EMAIL_TO and GMAIL_APP_PASSWORD from the environment.
All three are required; the addresses and password must never be stored in
this repository.

Usage:
  python send_email.py "Subject line" body.txt
  python send_email.py "Subject line" body.txt --attach AI-TRENDS.md
  python send_email.py "Subject line" body.txt --html digest.html
"""

import os
import re
import smtplib
import ssl
import sys
from email.message import EmailMessage
from pathlib import Path


def get_mail_settings():
    """Require dedicated Gmail addresses and a nonempty app password."""
    values = {}
    for name in ("EMAIL_FROM", "EMAIL_TO"):
        value = os.environ.get(name, "").strip()
        if not re.fullmatch(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@gmail\.com", value, re.IGNORECASE):
            raise SystemExit(f"ERROR: {name} must be configured with a Gmail address.")
        values[name] = value

    # Accept Google's spaced display format without logging the secret.
    password = "".join(os.environ.get("GMAIL_APP_PASSWORD", "").split())
    if not password:
        raise SystemExit("ERROR: GMAIL_APP_PASSWORD must be configured.")
    return values["EMAIL_FROM"], values["EMAIL_TO"], password


def main():
    if len(sys.argv) < 3:
        print("usage: send_email.py SUBJECT BODY_FILE [--html FILE] [--attach FILE]")
        sys.exit(1)

    from_address, to_address, password = get_mail_settings()
    subject = sys.argv[1]
    body = Path(sys.argv[2]).read_text(encoding="utf-8")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = from_address
    msg["To"] = to_address
    msg.set_content(body)

    if "--html" in sys.argv:
        html_path = Path(sys.argv[sys.argv.index("--html") + 1])
        msg.add_alternative(html_path.read_text(encoding="utf-8"), subtype="html")

    if "--attach" in sys.argv:
        attach_path = Path(sys.argv[sys.argv.index("--attach") + 1])
        msg.add_attachment(
            attach_path.read_bytes(),
            maintype="text",
            subtype="markdown",
            filename=attach_path.name,
        )

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30, context=ssl.create_default_context()) as server:
            server.login(from_address, password)
            server.send_message(msg)
    except smtplib.SMTPAuthenticationError as exc:
        # SMTP response bodies can include account details; log only the code.
        print(f"ERROR: Gmail rejected SMTP authentication (code {exc.smtp_code}).")
        print("Check that the app password belongs to the configured sender.")
        sys.exit(1)
    except (smtplib.SMTPException, OSError) as exc:
        # Do not print a server reply or traceback that could include addresses.
        print(f"ERROR: Unable to send Gmail message ({type(exc).__name__}).")
        sys.exit(1)

    print("Email sent.")


if __name__ == "__main__":
    main()
