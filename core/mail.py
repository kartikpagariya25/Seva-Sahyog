import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.template.loader import render_to_string

log = logging.getLogger("seva.mail")


def notify(to: str, subject: str, lines: list[str], path: str = "") -> None:
    link = f"{settings.SITE_URL}{path}" if path else ""

    def send():
        message = EmailMultiAlternatives(subject, "\n\n".join([*lines, link]).strip(), settings.DEFAULT_FROM_EMAIL, [to])
        message.attach_alternative(render_to_string("emails/notice.html", {"subject": subject, "lines": lines, "link": link}), "text/html")
        try:
            message.send()
        except Exception:
            log.exception("Could not send mail to %s", to)

    if to:
        transaction.on_commit(send)
