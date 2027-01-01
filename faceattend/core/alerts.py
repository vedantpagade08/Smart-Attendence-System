"""Low-attendance email alerts. Sending needs internet; everything else stays offline."""
import smtplib
import ssl
from email.message import EmailMessage

from faceattend.core import config


def build_alerts(subject_rows, contacts, recently_sent, required=75.0, min_held=3):
    """
    subject_rows:  report rows with the subject as the last column
    contacts:      {student_id: (student_email, parent_email)}
    recently_sent: {student_id} already emailed within the cooldown
    Returns (alerts, ids_without_email). One alert per student.
    """
    low = {}
    for sid, name, cls, _, attended, held, pct, _, subject in subject_rows:
        if held >= min_held and pct != "" and pct < required:
            low.setdefault((sid, name, cls), []).append(
                f"  {subject}: {pct}% ({attended} of {held} lectures)")

    alerts, missing = [], []
    for (sid, name, cls), lines in low.items():
        if sid in recently_sent:
            continue
        to = [a for a in contacts.get(sid, ()) if a and "@" in a]
        if not to:
            missing.append(sid)
            continue
        body = (f"Attendance for {name} (class {cls}) is below {required:.0f}% in:\n\n"
                + "\n".join(lines)
                + "\n\nPlease contact the class teacher if you think this is a mistake.\n")
        alerts.append({"student_id": sid, "to": to, "subject": f"Low attendance: {name}", "body": body})
    return alerts, missing


def is_configured():
    return bool(config.SMTP_HOST and config.SMTP_USER and config.SMTP_PASSWORD)


def send_alerts(alerts):
    """Returns (sent_student_ids, error_messages). Each address gets its own message."""
    sent, errors = [], []
    try:
        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=20) as server:
            server.starttls(context=ssl.create_default_context())
            server.login(config.SMTP_USER, config.SMTP_PASSWORD)
            for alert in alerts:
                delivered = False
                for address in alert["to"]:
                    try:
                        msg = EmailMessage()
                        msg["From"], msg["To"], msg["Subject"] = config.SMTP_USER, address, alert["subject"]
                        msg.set_content(alert["body"])
                        server.send_message(msg)
                        delivered = True
                    except (smtplib.SMTPException, ValueError) as e:
                        errors.append(f"{alert['student_id']}: {e}")
                if delivered:
                    sent.append(alert["student_id"])
    except (smtplib.SMTPException, OSError) as e:
        errors.append(str(e))
    return sent, errors
