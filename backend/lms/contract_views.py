"""Program sales contracts.

Coaches (Claire & James, role "trainer") and admins add/delete a contract per
program. Sales (and admins) download contracts and email one to a client for the
program the client selected, before final payment.

Endpoints (under /api/lms/):
  GET    program-contracts/                   list (sales, trainer, admin)
  POST   program-contracts/                   multipart {programId, file, title?} (trainer, admin)
  PATCH  program-contracts/<id>/              multipart {title?, file?} rename/replace (trainer, admin)
  DELETE program-contracts/<id>/              (trainer, admin)
  GET    program-contracts/<id>/download/     file (sales, trainer, admin)
  GET    program-contracts/recipients/        clients the user may send a contract to
  POST   program-contracts/<id>/send/         {clientUserId} (sales: own/unassigned clients;
                                              coaches & admin: any client)
"""

import logging
import mimetypes
import os

from django.conf import settings
from django.core.mail import EmailMessage
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from comms.utils import send_ops_email

from .coach_content_views import _default_title, _validated_upload
from .models import ProgramContract, Service

logger = logging.getLogger(__name__)

VIEW_ROLES = {"sales", "trainer", "admin"}
MANAGE_ROLES = {"trainer", "admin"}
SEND_ROLES = {"sales", "trainer", "admin"}
CONTRACT_EXTENSIONS = {"pdf", "doc", "docx"}


def _role(user):
    return "admin" if user.is_superuser else getattr(user, "role", "")


def _forbidden(message):
    return Response({"error": message}, status=status.HTTP_403_FORBIDDEN)


def _contract_data(contract):
    name = os.path.basename(contract.file.name or "")
    return {
        "id": contract.id,
        "programId": contract.service_id,
        "programTitle": contract.service.title,
        "title": contract.title,
        "fileName": name,
        "fileExtension": name.rsplit(".", 1)[-1].lower() if "." in name else "",
        "fileSize": contract.file_size,
        "uploadedBy": (contract.uploaded_by.get_full_name() or contract.uploaded_by.email)
        if contract.uploaded_by
        else "",
        "createdAt": contract.created_at.isoformat(),
    }


def _validate_contract_upload(upload):
    """Return an error message, or None if the upload is an acceptable contract file."""
    ext = upload.name.rsplit(".", 1)[-1].lower() if "." in upload.name else ""
    if ext not in CONTRACT_EXTENSIONS:
        return "Contracts must be a PDF or Word document (.pdf, .doc, .docx)."
    _, error = _validated_upload(upload)
    return error


def _sendable_clients(user):
    """Clients this user may send a contract to."""
    from people.models import Client

    clients = Client.objects.select_related("user").filter(user__is_active=True, user__role="client")
    if _role(user) == "sales":
        from django.db.models import Q

        clients = clients.filter(Q(assigned_sales=user) | Q(assigned_sales__isnull=True))
    return clients


class ProgramContractsView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request):
        if _role(request.user) not in VIEW_ROLES:
            return _forbidden("You do not have access to program contracts.")
        contracts = ProgramContract.objects.select_related("service", "uploaded_by").exclude(
            service__status="archived"
        )
        program_id = request.query_params.get("programId")
        if program_id:
            contracts = contracts.filter(service_id=program_id)
        return Response(
            {
                "contracts": [_contract_data(c) for c in contracts],
                "canManage": _role(request.user) in MANAGE_ROLES,
                "canSend": _role(request.user) in SEND_ROLES,
            }
        )

    def post(self, request):
        if _role(request.user) not in MANAGE_ROLES:
            return _forbidden("Only Claire, James or an admin can add contracts.")
        service = get_object_or_404(Service, id=request.data.get("programId"))
        upload = request.FILES.get("file")
        if upload is None:
            return Response({"error": "Choose a contract file to upload."}, status=status.HTTP_400_BAD_REQUEST)
        error = _validate_contract_upload(upload)
        if error:
            return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)
        title = ((request.data.get("title") or "").strip() or _default_title(upload))[:255]
        contract = ProgramContract.objects.create(
            service=service,
            title=title,
            file=upload,
            file_size=upload.size or 0,
            uploaded_by=request.user,
        )
        logger.info("Contract %s added to program %s by %s", contract.id, service.id, request.user.id)
        return Response(_contract_data(contract), status=status.HTTP_201_CREATED)


class ProgramContractDetailView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def patch(self, request, contract_id):
        """Rename a contract and/or replace its file (coaches and admins)."""
        if _role(request.user) not in MANAGE_ROLES:
            return _forbidden("Only Claire, James or an admin can edit contracts.")
        contract = get_object_or_404(ProgramContract.objects.select_related("service"), id=contract_id)
        title = request.data.get("title")
        upload = request.FILES.get("file")
        if title is None and upload is None:
            return Response({"error": "Send a new title and/or file."}, status=status.HTTP_400_BAD_REQUEST)

        fields = []
        if title is not None:
            title = str(title).strip()
            if not title:
                return Response({"error": "Title cannot be empty."}, status=status.HTTP_400_BAD_REQUEST)
            contract.title = title[:255]
            fields.append("title")

        old_file = None
        if upload is not None:
            error = _validate_contract_upload(upload)
            if error:
                return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)
            old_file = contract.file.name
            contract.file = upload
            contract.file_size = upload.size or 0
            contract.uploaded_by = request.user
            fields += ["file", "file_size", "uploaded_by"]

        contract.save(update_fields=fields)
        if old_file and old_file != contract.file.name:
            try:
                contract.file.storage.delete(old_file)
            except Exception:
                logger.warning("Could not remove replaced contract file %s", old_file)
        logger.info("Contract %s edited by %s (%s)", contract.id, request.user.id, ", ".join(fields))
        return Response(_contract_data(contract), status=status.HTTP_200_OK)

    def delete(self, request, contract_id):
        if _role(request.user) not in MANAGE_ROLES:
            return _forbidden("Only Claire, James or an admin can delete contracts.")
        contract = get_object_or_404(ProgramContract, id=contract_id)
        title = contract.title
        stored = contract.file
        contract.delete()
        try:
            stored.delete(save=False)
        except Exception:
            logger.warning("Could not remove contract file for %s", contract_id)
        return Response({"message": f"'{title}' was deleted."})


class ProgramContractDownloadView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, contract_id):
        if _role(request.user) not in VIEW_ROLES:
            return _forbidden("You do not have access to program contracts.")
        contract = get_object_or_404(ProgramContract, id=contract_id)
        try:
            handle = contract.file.open("rb")
        except (FileNotFoundError, ValueError):
            return Response({"error": "The contract file is missing."}, status=status.HTTP_404_NOT_FOUND)
        name = os.path.basename(contract.file.name)
        return FileResponse(
            handle,
            as_attachment=True,
            filename=name,
            content_type=mimetypes.guess_type(name)[0] or "application/octet-stream",
        )


class ProgramContractRecipientsView(APIView):
    """Clients the logged-in user may send a contract to."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        if _role(request.user) not in SEND_ROLES:
            return _forbidden("You cannot send contracts.")
        clients = _sendable_clients(request.user).order_by("first_name", "last_name")[:1000]
        return Response(
            {
                "recipients": [
                    {
                        "userId": str(c.user_id),
                        "name": (c.full_name or "").strip() or c.user.email,
                        "email": c.user.email or c.email or "",
                        "programStatus": c.program_status,
                        "contractStatus": c.contract_status,
                        "programOfInterest": c.program_of_interest or "",
                    }
                    for c in clients
                ]
            }
        )


class ProgramContractSendView(APIView):
    """Email a contract to a client and mark their contract status as sent."""

    permission_classes = [IsAuthenticated]

    def post(self, request, contract_id):
        from people.models import Client

        role = _role(request.user)
        if role not in SEND_ROLES:
            return _forbidden("Only sales, coaches or an admin can send contracts to clients.")
        contract = get_object_or_404(ProgramContract.objects.select_related("service"), id=contract_id)
        client = get_object_or_404(
            Client.objects.select_related("user", "assigned_sales"), user__id=request.data.get("clientUserId")
        )
        if role == "sales" and client.assigned_sales_id not in (None, request.user.id):
            return _forbidden("This client is assigned to another salesperson.")
        recipient = (client.user.email or client.email or "").strip()
        if not recipient:
            return Response({"error": "This client has no email address."}, status=status.HTTP_400_BAD_REQUEST)

        sender = client.assigned_sales or request.user
        sender_name = (sender.get_full_name() or "").strip() or "your Sales Executive"
        sender_email = (sender.email or "").strip()
        first_name = (client.first_name or client.user.first_name or "").strip() or "there"
        program = contract.service.title
        body = (
            f"Hi {first_name},\n\n"
            f"Please find attached your client contract for {program}.\n\n"
            "Please review and sign the contract before your final program payment. "
            "If you have any questions about the contract or the program, simply reply to this email "
            f"and {sender_name} will be happy to help.\n\n"
            "Best regards,\n"
            "The CEO Influencers Team"
        )
        message = EmailMessage(
            subject=f"Your Client Contract - {program} - The CEO Influencers",
            body=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[recipient],
            cc=[sender_email] if sender_email and sender_email.lower() != recipient.lower() else [],
            reply_to=[sender_email] if sender_email else [],
        )
        try:
            with contract.file.open("rb") as handle:
                name = os.path.basename(contract.file.name)
                message.attach(name, handle.read(), mimetypes.guess_type(name)[0] or "application/octet-stream")
        except (FileNotFoundError, ValueError):
            return Response({"error": "The contract file is missing."}, status=status.HTTP_404_NOT_FOUND)
        try:
            if message.send(fail_silently=False) != 1:
                raise RuntimeError("email backend reported 0 messages sent")
        except Exception:
            logger.exception("Contract %s email to client %s failed", contract.id, client.user_id)
            return Response(
                {"error": "The contract email could not be sent. Please try again."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        # Only move forward from "not sent"; never downgrade a signed contract.
        if client.contract_status == "not_sent":
            client.contract_status = "sent_unsigned"
            client.save(update_fields=["contract_status", "updated_at"])

        send_ops_email(
            subject="Client Contract Sent",
            message=(
                f"Client: {client.full_name} ({recipient})\n"
                f"Program: {program}\n"
                f"Contract: {contract.title}\n"
                f"Sent by: {request.user.get_full_name() or request.user.email}"
            ),
        )
        return Response(
            {
                "message": f"Contract sent to {recipient}.",
                "contractStatus": client.contract_status,
            },
            status=status.HTTP_200_OK,
        )
