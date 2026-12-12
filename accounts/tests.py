from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.test import override_settings
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from rest_framework import status
from rest_framework.test import APITestCase

from .models import User
from rest_framework_simplejwt.tokens import AccessToken
from .tokens import email_verification_token


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    FRONTEND_URL="http://localhost:4200",
)
class PasswordResetTests(APITestCase):
    """Tests du parcours de réinitialisation du mot de passe."""

    def setUp(self):
        self.user = User.objects.create_user(
            email="awa@gmail.com",
            nom_complet="Awa Ndiaye",
            password="AncienMotDePasse123!",
        )

    def test_password_reset_request_sends_email(self):
        """Un compte existant reçoit un e-mail de réinitialisation."""

        response = self.client.post(
            reverse("password-reset"),
            {
                "email": self.user.email,
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            len(mail.outbox),
            1,
        )

        self.assertIn(
            "reinitialiser-mot-de-passe",
            mail.outbox[0].body,
        )

    def test_password_reset_request_hides_unknown_email(self):
        """Une adresse inconnue reçoit la même réponse publique."""

        response = self.client.post(
            reverse("password-reset"),
            {
                "email": "inconnu@example.com",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            len(mail.outbox),
            0,
        )

    def test_password_reset_confirm_changes_password(self):
        """Un token valide permet de définir un nouveau mot de passe."""

        uid = urlsafe_base64_encode(
            force_bytes(self.user.pk)
        )

        token = default_token_generator.make_token(
            self.user
        )

        response = self.client.post(
            reverse(
                "password-reset-confirm",
                kwargs={
                    "uidb64": uid,
                    "token": token,
                },
            ),
            {
                "new_password": "NouveauMotDePasse123!",
                "confirm_password": "NouveauMotDePasse123!",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.user.refresh_from_db()

        self.assertTrue(
            self.user.check_password(
                "NouveauMotDePasse123!"
            )
        )

    def test_password_reset_confirm_rejects_invalid_token(self):
        """Un token invalide ne permet pas de modifier le mot de passe."""

        uid = urlsafe_base64_encode(
            force_bytes(self.user.pk)
        )

        response = self.client.post(
            reverse(
                "password-reset-confirm",
                kwargs={
                    "uidb64": uid,
                    "token": "token-invalide",
                },
            ),
            {
                "new_password": "NouveauMotDePasse123!",
                "confirm_password": "NouveauMotDePasse123!",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_password_reset_requires_matching_passwords(self):
        """Les deux mots de passe doivent être identiques."""

        uid = urlsafe_base64_encode(
            force_bytes(self.user.pk)
        )

        token = default_token_generator.make_token(
            self.user
        )

        response = self.client.post(
            reverse(
                "password-reset-confirm",
                kwargs={
                    "uidb64": uid,
                    "token": token,
                },
            ),
            {
                "new_password": "NouveauMotDePasse123!",
                "confirm_password": "AutreMotDePasse123!",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    FRONTEND_URL="http://localhost:4200",
    CACHES={
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "email-verification-tests",
        }
    },
)
class EmailVerificationTests(APITestCase):
    """Tests du parcours de vérification d'e-mail."""

    def setUp(self):
        self.password = "MotDePasseTest123!"

        self.user = User.objects.create_user(
            email="verification@example.com",
            nom_complet="Utilisateur Test",
            password=self.password,
        )

        self.uid = urlsafe_base64_encode(
            force_bytes(self.user.pk)
        )

        self.token = email_verification_token.make_token(
            self.user
        )

        self.verification_url = (
            f"/api/auth/verify-email/{self.uid}/{self.token}/"
        )

    def test_registration_sends_verification_email(self):
        """L'inscription crée un compte non vérifié et envoie un e-mail."""

        response = self.client.post(
            reverse("register"),
            {
                "nom_complet": "Awa Ndiaye",
                "email": "nouveau@example.com",
                "password": self.password,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)

        user = User.objects.get(email="nouveau@example.com")

        self.assertFalse(user.is_email_verified)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("verifier-email", mail.outbox[0].body)

    def test_login_before_verification(self):
        """Un utilisateur non vérifié ne peut pas se connecter."""

        response = self.client.post(
            reverse("login"),
            {
                "email": self.user.email,
                "password": self.password,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(
            response.data["code"],
            "email_not_verified",
        )

    def test_email_verification_and_login(self):
        """Un lien valide permet de vérifier le compte."""

        response = self.client.post(self.verification_url)

        self.assertEqual(response.status_code, 200)

        self.user.refresh_from_db()
        self.assertTrue(self.user.is_email_verified)

        response = self.client.post(
            reverse("login"),
            {
                "email": self.user.email,
                "password": self.password,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.data)

    def test_invalid_token(self):
        """Un token invalide ne permet pas de vérifier le compte."""

        response = self.client.post(
            f"/api/auth/verify-email/{self.uid}/token-invalide/"
        )

        self.assertEqual(response.status_code, 400)

        self.user.refresh_from_db()
        self.assertFalse(self.user.is_email_verified)

    def test_token_cannot_be_reused(self):
        """Un lien déjà utilisé devient invalide."""

        response = self.client.post(self.verification_url)
        self.assertEqual(response.status_code, 200)

        response = self.client.post(self.verification_url)
        self.assertEqual(response.status_code, 400)

    def test_resend_verification_email(self):
        """Un utilisateur non vérifié peut demander un nouveau lien."""

        response = self.client.post(
            "/api/auth/resend-verification/",
            {"email": self.user.email},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("verifier-email", mail.outbox[0].body)

    def test_unverified_user_cannot_access_profile(self):
        """Un ancien token JWT ne contourne pas la vérification."""

        token = AccessToken.for_user(self.user)

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {token}"
        )

        response = self.client.get(reverse("profile"))

        self.assertEqual(response.status_code, 401)