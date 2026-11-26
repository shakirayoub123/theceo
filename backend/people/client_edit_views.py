"""Edit a client's contact details and resend their login (admin / assigned sales).

Endpoints (under /api/people/):
  GET   clients/<user_id>/edit/          current editable details
  PATCH clients/<user_id>/edit/          update contact details (incl. email)
  POST  clients/<user_id>/resend-login/  new temporary password emailed to the client

Only contact details are editable here. Payment, program and contract status are
deliberately NOT editable - they are set by real payments and existing flows.

Changing the email keeps everything that is keyed by email in step: the login
(User.email), the client profile copy (Client.email), assessment answers
(ClientFormAnswers.user_email) and the lead record (Lead.email).
"""

import logging

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from comms.utils import send_ops_email

from .models import Client, Lead

logger = logging.getLogger(__name__)
User = get_user_model()

# API field -> Client model field
EDITABLE_FIELDS = {
    "firstName": "first_name",
    "lastName": "last_name",
    "email": "email",
    "phone": "phone",
    "address": "address",
    "jobTitle": "job_title",
    "position": "position",
    "industry": "industry",
    "programOfInterest": "program_of_interest",
}
REQUIRED_FIELDS = {"firstName", "lastName", "email"}


def _editable_client_or_error(request, user_id):
    """Return (client, None) or (None, Response) after the permission check."""
    client = get_object_or_404(Client.objects.select_related("user", "assigned_sales"), user__id=user_id)
    role = getattr(request.user, "role", "")
    if role == "admin" or request.user.is_superuser:
        return client, None
    if role == "sales" and client.assigned_sales_id == request.user.id:
        return client, None
    return None, Response(
        {"error": "Only an admin or the client's assigned salesperson can edit this client."},
        status=status.HTTP_403_FORBIDDEN,
    )


def _client_data(client):
    return {
        "userId": str(client.user_id),
        "firstName": client.first_name or "",
        "lastName": client.last_name or "",
        "email": client.user.email or client.email or "",
        "phone": client.phone or "",
        "address": client.address or "",
        "jobTitle": client.job_title or "",
        "position": client.position or "",
        "industry": client.industry or "",
        "programOfInterest": client.program_of_interest or "",
    }


class ClientEditView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, user_id):
        client, error = _editable_client_or_error(request, user_id)
        if error:
            return error
        return Response(_client_data(client), status=status.HTTP_200_OK)

    def patch(self, request, user_id):
        client, error = _editable_client_or_error(request, user_id)
        if error:
            return error

        unknown = set(request.data) - set(EDITABLE_FIELDS)
        if unknown:
            return Response(
                {"error": f"These fields cannot be edited here: {', '.join(sorted(unknown))}."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        errors = {}
        cleaned = {}
        for api_field, model_field in EDITABLE_FIELDS.items():
            if api_field not in request.data:
                continue
            value = request.data.get(api_field)
            value = "" if value is None else str(value).strip()
            if api_field in REQUIRED_FIELDS and not value:
                errors[api_field] = "This field is required."
                continue
            max_length = Client._meta.get_field(model_field).max_length
            if max_length and len(value) > max_length:
                errors[api_field] = f"Must be {max_length} characters or fewer."
                continue
            cleaned[model_field] = value

        new_email = cleaned.get("email")
        old_email = client.user.email or client.email or ""
        email_changed = bool(new_email) and new_email.lower() != old_email.lower()
        if new_email:
            new_email = new_email.lower()
            cleaned["email"] = new_email
            try:
                validate_email(new_email)
            except ValidationError:
                errors["email"] = "Enter a valid email address."
            else:
                if email_changed and User.objects.filter(email__iexact=new_email).exclude(id=client.user_id).exists():
                    errors["email"] = "Another account already uses this email address."
        if errors:
            return Response({"errors": errors}, status=status.HTTP_400_BAD_REQUEST)
        if not cleaned:
            return Response({"error": "Nothing to update."}, status=status.HTTP_400_BAD_REQUEST)

        from lms.models import ClientFormAnswers

        with transaction.atomic():
            for model_field, value in cleaned.items():
                # Optional profile fields are nullable; store blanks as None like elsewhere.
                if value == "" and Client._meta.get_field(model_field).null:
                    value = None
                setattr(client, model_field, value)
            client.save()

            user = client.user
            user_fields = []
            for model_field in ("first_name", "last_name", "email"):
                if model_field in cleaned and getattr(user, model_field) != cleaned[model_field]:
                    setattr(user, model_field, cleaned[model_field])
                    user_fields.append(model_field)
            if user_fields:
                user.save(update_fields=user_fields)

            moved_answers = 0
            if email_changed and old_email:
                # Assessment answers are stored by email: move them with the client.
                moved_answers = ClientFormAnswers.objects.filter(user_email__iexact=old_email).update(
                    user_email=new_email
                )
                # Lead.email is unique; only move it if the new address is free.
                if not Lead.objects.filter(email__iexact=new_email).exists():
                    Lead.objects.filter(email__iexact=old_email).update(email=new_email)

        if email_changed:
            logger.info(
                "Client %s email changed by user %s (%s answers moved)",
                client.user_id, request.user.id, moved_answers,
            )
            send_ops_email(
                subject="Client Email Corrected",
                message=(
                    f"Client: {client.full_name} (ID {client.user_id})\n"
                    f"Old email: {old_email}\n"
                    f"New email: {new_email}\n"
                    f"Changed by: {request.user.get_full_name() or request.user.email}"
                ),
            )

        data = _client_data(client)
        data["emailChanged"] = email_changed
        return Response(data, status=status.HTTP_200_OK)


class ClientResendLoginView(APIView):
    """Issue a new temporary password and email the login details to the client."""

    permission_classes = [IsAuthenticated]

    def post(self, request, user_id):
        client, error = _editable_client_or_error(request, user_id)
        if error:
            return error
        user = client.user
        if not user.email:
            return Response({"error": "This client has no email address."}, status=status.HTTP_400_BAD_REQUEST)

        # Reuse the exact onboarding email sales already sends to new clients.
        from .views import SalesCreateClientView

        temporary_password = user.generate_strong_password()
        try:
            SalesCreateClientView()._send_client_onboarding_email(
                user=user,
                temporary_password=temporary_password,
                sales_user=client.assigned_sales or request.user,
            )
        except Exception:
            logger.exception("Resend login email failed for client %s", user.id)
            return Response(
                {"error": "A new password was set but the email could not be sent. Please try again."},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        return Response(
            {"message": f"New login details sent to {user.email}.", "email": user.email},
            status=status.HTTP_200_OK,
        )
