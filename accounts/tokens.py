from django.contrib.auth.tokens import PasswordResetTokenGenerator


class EmailVerificationTokenGenerator(PasswordResetTokenGenerator):
    """Génère les tokens de vérification d'adresse email."""

    # Distingue ce token de celui de réinitialisation du mot de passe.
    key_salt = "accounts.tokens.EmailVerificationTokenGenerator"

    def _make_hash_value(self, user, timestamp):
        """Lie le token à l'utilisateur et à son état de vérification."""

        return (
            f"{user.pk}"
            f"{user.email}"
            f"{user.password}"
            f"{user.is_email_verified}"
            f"{timestamp}"
        )


# Instance utilisée pour générer et vérifier les tokens.
email_verification_token = EmailVerificationTokenGenerator()