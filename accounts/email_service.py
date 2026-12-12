from django.conf import settings
from django.core.mail import send_mail
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from .tokens import email_verification_token


def send_verification_email(user):
    """Envoie un lien de vérification à l'utilisateur."""

    # Encode l'identifiant de l'utilisateur.
    uid = urlsafe_base64_encode(
        force_bytes(user.pk)
    )

    # Génère le token sécurisé de vérification.
    token = email_verification_token.make_token(user)

    # Construit le lien vers la page Angular.
    verification_url = (
        f"{settings.FRONTEND_URL}/"
        f"verifier-email/{uid}/{token}"
    )

    # Envoie l'email via le backend Brevo.
    return send_mail(
        subject="Confirmez votre adresse e-mail AdmiGuide",
        message=(
            f"Bonjour {user.nom_complet},\n\n"
            "Bienvenue sur AdmiGuide !\n\n"
            "Pour confirmer votre adresse e-mail, "
            "veuillez utiliser le lien suivant :\n\n"
            f"{verification_url}\n\n"
            "Ce lien est valable pendant 3 jours.\n\n"
            "Si vous n'avez pas créé de compte AdmiGuide, "
            "ignorez cet e-mail.\n\n"
            "L'équipe AdmiGuide."
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )