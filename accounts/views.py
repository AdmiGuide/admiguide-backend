from django.shortcuts import render # type: ignore
from django.conf import settings # type: ignore
from django.contrib.auth.tokens import default_token_generator # type: ignore
from django.core.mail import send_mail # type: ignore
from django.utils.encoding import force_bytes # type: ignore
from django.utils.http import urlsafe_base64_encode # type: ignore
from rest_framework import generics, status, serializers # type: ignore
from django.utils.encoding import force_str # type: ignore
from django.utils.http import urlsafe_base64_decode # type: ignore
from rest_framework.permissions import ( # type: ignore
    AllowAny,
    IsAdminUser,
    IsAuthenticated,
) 
from rest_framework.response import Response # type: ignore
from rest_framework.views import APIView # type: ignore
from rest_framework_simplejwt.exceptions import TokenError # type: ignore
from rest_framework_simplejwt.tokens import RefreshToken # type: ignore

from .models import User
from .serializers import (
    AdminUserSerializer,
    AdminUserDetailSerializer,
    LogoutSerializer,
    ProfileSerializer,
    RegisterSerializer,
    PasswordResetRequestSerializer,
    PasswordResetConfirmSerializer,
    ResendVerificationSerializer,
)
from config.pagination import StandardPagination
from rest_framework.filters import SearchFilter # type: ignore

import requests
from django.db import transaction
from rest_framework.exceptions import APIException

from .email_service import send_verification_email
from .tokens import email_verification_token
import logging
from django.core.cache import cache
from rest_framework.throttling import ScopedRateThrottle

logger = logging.getLogger(__name__)

class RegisterView(generics.CreateAPIView):
    """Permet à un visiteur de créer un compte utilisateur."""

    queryset = User.objects.all()
    serializer_class = RegisterSerializer

    # L'inscription doit être accessible sans être connecté.
    permission_classes = [AllowAny]

    def perform_create(self, serializer):
        """Crée le compte et envoie l'email de vérification."""

        with transaction.atomic():

            user = serializer.save()

            try:
                sent_count = send_verification_email(user)

                if sent_count != 1:
                    raise APIException(
                        "Impossible d'envoyer l'e-mail de vérification."
                    )

            except requests.RequestException:
                raise APIException(
                    "Le service d'envoi d'e-mails est "
                    "temporairement indisponible."
                )


class EmailVerificationView(APIView):
    """Permet de confirmer l'adresse email d'un utilisateur."""

    permission_classes = [AllowAny]

    def post(self, request, uidb64, token):

        with transaction.atomic():

            # Récupère l'utilisateur à partir de son identifiant.
            try:
                user_id = force_str(
                    urlsafe_base64_decode(uidb64)
                )

                user = User.objects.select_for_update().get(
                    pk=user_id,
                    is_active=True,
                )

            except (
                TypeError,
                ValueError,
                OverflowError,
                User.DoesNotExist,
            ):
                return Response(
                    {
                        "detail": "Le lien de vérification est invalide."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Vérifie la validité du token.
            if not email_verification_token.check_token(user, token):
                return Response(
                    {
                        "detail": (
                            "Le lien de vérification est invalide, "
                            "expiré ou déjà utilisé."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Confirme l'adresse email.
            user.is_email_verified = True

            user.save(
                update_fields=["is_email_verified"]
            )

        return Response(
            {
                "detail": "Votre adresse e-mail a été vérifiée avec succès."
            },
            status=status.HTTP_200_OK,
        )


class ResendVerificationView(APIView):
    """Permet de demander un nouveau lien de vérification."""

    permission_classes = [AllowAny]
    authentication_classes = []

    # Limite la fréquence des demandes.
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "resend_verification"

    def post(self, request):

        serializer = ResendVerificationSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data["email"]

        user = User.objects.filter(
            email__iexact=email,
            is_active=True,
            is_email_verified=False,
        ).first()

        if user:
            cache_key = f"verification_email:{user.pk}"

            # Limite le renvoi à un email par minute et par compte.
            if cache.add(cache_key, True, timeout=60):
                try:
                    sent_count = send_verification_email(user)

                    if sent_count != 1:
                        logger.warning(
                            "Email de vérification non envoyé."
                        )

                except requests.RequestException:
                    logger.warning(
                        "Échec du renvoi de l'email de vérification."
                    )

        # Ne révèle pas si le compte existe.
        return Response(
            {
                "detail": (
                    "Si un compte non vérifié correspond à cette "
                    "adresse e-mail, un lien de vérification "
                    "vous sera envoyé."
                )
            },
            status=status.HTTP_200_OK,
        )


class PasswordResetRequestView(APIView):
    """Permet de demander un lien de réinitialisation du mot de passe."""

    permission_classes = [AllowAny]

    def post(self, request):
        """Génère et envoie un lien sécurisé si le compte existe."""

        serializer = PasswordResetRequestSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data["email"]

        user = User.objects.filter(
            email__iexact=email,
            is_active=True,
        ).first()

        # Ne révèle pas si l'adresse e-mail existe ou non.
        if user:
            uid = urlsafe_base64_encode(
                force_bytes(user.pk)
            )

            token = default_token_generator.make_token(
                user
            )

            reset_url = (
                f"{settings.FRONTEND_URL}/"
                f"reinitialiser-mot-de-passe/"
                f"{uid}/{token}"
            )

            send_mail(
                subject="Réinitialisation de votre mot de passe AdmiGuide",
                message=(
                    "Vous avez demandé la réinitialisation "
                    "de votre mot de passe.\n\n"
                    f"Utilisez ce lien :\n{reset_url}\n\n"
                    "Si vous n'êtes pas à l'origine de cette demande, "
                    "ignorez cet e-mail."
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
            )

        return Response(
            {
                "detail": (
                    "Si un compte correspond à cette adresse e-mail, "
                    "un lien de réinitialisation a été envoyé."
                )
            },
            status=status.HTTP_200_OK,
        )
    
class PasswordResetConfirmView(APIView):
    """Permet de définir un nouveau mot de passe avec un lien valide."""

    permission_classes = [AllowAny]

    def post(self, request, uidb64, token):
        """Vérifie le lien puis met à jour le mot de passe."""

        try:
            user_id = force_str(
                urlsafe_base64_decode(uidb64)
            )

            user = User.objects.get(
                pk=user_id,
                is_active=True,
            )

        except (
            TypeError,
            ValueError,
            OverflowError,
            User.DoesNotExist,
        ):
            return Response(
                {
                    "detail":
                        "Le lien de réinitialisation est invalide."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not default_token_generator.check_token(
            user,
            token,
        ):
            return Response(
                {
                    "detail":
                        "Le lien de réinitialisation est invalide ou expiré."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = PasswordResetConfirmSerializer(
            data=request.data,
            context={
                "user": user,
            },
        )

        serializer.is_valid(
            raise_exception=True
        )

        user.set_password(
            serializer.validated_data[
                "new_password"
            ]
        )

        user.save(
            update_fields=[
                "password",
            ]
        )

        return Response(
            {
                "detail":
                    "Votre mot de passe a été réinitialisé avec succès."
            },
            status=status.HTTP_200_OK,
        )

    
class LogoutView(generics.GenericAPIView):
    """Déconnecte l'utilisateur en invalidant son refresh token."""

    serializer_class = LogoutSerializer

    # Le refresh token suffit pour effectuer la déconnexion.
    permission_classes = [AllowAny]

    def post(self, request):
        """Valide puis ajoute le refresh token reçu à la blacklist."""

        # Vérifie que la requête contient bien un refresh token.
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        refresh_token = serializer.validated_data["refresh"]

        try:
            # Invalide le refresh token afin qu'il ne puisse plus être réutilisé.
            token = RefreshToken(refresh_token)
            token.blacklist()

            return Response(
                {"detail": "Déconnexion réussie."},
                status=status.HTTP_200_OK,
            )

        except TokenError:
            return Response(
                {"detail": "Refresh token invalide ou expiré."},
                status=status.HTTP_400_BAD_REQUEST,
            )


class ProfileView(generics.RetrieveUpdateAPIView):
    """Permet à l'utilisateur connecté de consulter ou modifier son profil."""

    serializer_class = ProfileSerializer

    # Seul un utilisateur authentifié peut accéder à son profil.
    permission_classes = [IsAuthenticated]

    def get_object(self):
        """Retourne uniquement l'utilisateur actuellement connecté."""
        return self.request.user



class AdminUserListView(generics.ListAPIView):
    """Permet à un administrateur de consulter les comptes."""

    serializer_class = AdminUserSerializer
    permission_classes = [IsAdminUser]
    pagination_class = StandardPagination

    # Recherche par nom ou adresse e-mail.
    filter_backends = [SearchFilter]
    search_fields = ["nom_complet", "email"]

    def get_queryset(self):
        """Retourne les comptes selon le filtre de statut."""

        queryset = User.objects.all().order_by("-date_joined")

        status_filter = self.request.query_params.get("status")

        if status_filter == "actif":
            queryset = queryset.filter(is_active=True)

        elif status_filter == "suspendu":
            queryset = queryset.filter(is_active=False)

        return queryset



class AdminUserDetailView(generics.RetrieveUpdateAPIView):
    """Permet à l'administrateur de consulter et gérer un compte."""

    queryset = User.objects.all()
    serializer_class = AdminUserDetailSerializer
    permission_classes = [IsAdminUser]

    def perform_update(self, serializer):
        """Empêche l'administrateur de suspendre son propre compte."""

        user = self.get_object()

        if (
            user.id == self.request.user.id
            and serializer.validated_data.get("is_active") is False
        ):
            raise serializers.ValidationError(
                {
                    "is_active":
                        "Vous ne pouvez pas suspendre votre propre compte."
                }
            )

        serializer.save()