from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed


def verified_user_authentication_rule(user):
    """Vérifie si l'utilisateur est autorisé à se connecter."""

    if user is None or not user.is_active:
        return False

    # Préserve l'accès des superutilisateurs actifs.
    if user.is_superuser:
        return True

    # Refuse les comptes dont l'adresse email n'est pas vérifiée.
    if not user.is_email_verified:
        raise AuthenticationFailed(
            "Veuillez confirmer votre adresse e-mail.",
            code="email_not_verified",
        )

    return True


class VerifiedJWTAuthentication(JWTAuthentication):
    """Vérifie également les utilisateurs possédant déjà un token."""

    def get_user(self, validated_token):
        user = super().get_user(validated_token)

        if not verified_user_authentication_rule(user):
            raise AuthenticationFailed(
                "Ce compte est inaccessible."
            )

        return user