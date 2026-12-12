import requests

from email.utils import parseaddr
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.mail.backends.base import BaseEmailBackend


class BrevoEmailBackend(BaseEmailBackend):
    """Envoie les emails transactionnels via l'API Brevo."""

    API_URL = "https://api.brevo.com/v3/smtp/email"

    def send_messages(self, email_messages):
        """Envoie les messages et retourne le nombre d'envois acceptés."""

        if not email_messages:
            return 0

        if not settings.BREVO_API_KEY:
            raise ImproperlyConfigured(
                "La clé API Brevo est manquante."
            )

        headers = {
            "api-key": settings.BREVO_API_KEY,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        sent_count = 0

        for message in email_messages:

            if not message.to:
                continue

            # Sépare le nom et l'adresse de l'expéditeur.
            sender_name, sender_email = parseaddr(
                message.from_email
            )

            # Prépare les données attendues par Brevo.
            payload = {
                "sender": {
                    "name": sender_name or "AdmiGuide",
                    "email": sender_email,
                },
                "to": [
                    {"email": email}
                    for email in message.to
                ],
                "subject": message.subject,
                "textContent": message.body,
            }

            try:
                response = requests.post(
                    self.API_URL,
                    headers=headers,
                    json=payload,
                    timeout=15,
                    allow_redirects=False,
                )

                if response.status_code != 201:
                    raise requests.RequestException(
                        f"Erreur Brevo : HTTP {response.status_code}"
                    )

                sent_count += 1

            except requests.RequestException:
                if not self.fail_silently:
                    raise

        return sent_count