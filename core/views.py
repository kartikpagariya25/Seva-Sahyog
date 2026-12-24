from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from core import roles
from scholarship.models import ApplicationDocument, Assessment, Instalment, Scheme
from support.models import Message


def home(request):
    today = timezone.localdate()
    schemes = [s for s in Scheme.objects.filter(is_open=True).prefetch_related("documents") if s.is_accepting(today)]
    return render(request, "public/home.html", {"schemes": schemes})


def document_file(user, pk):
    item = get_object_or_404(ApplicationDocument.objects.select_related("application"), pk=pk)
    return item.file, item.application.user_id == user.pk or roles.has_role(user, *roles.VERIFIERS)


def receipt_file(user, pk):
    item = get_object_or_404(Instalment.objects.select_related("sanction__application"), pk=pk)
    return item.receipt, item.sanction.application.user_id == user.pk or roles.has_role(user, *roles.SANCTION_VIEWERS)


def attachment_file(user, pk):
    item = get_object_or_404(Message.objects.select_related("ticket"), pk=pk)
    owner = item.ticket.raised_for_id == user.pk and not item.internal
    return item.attachment, owner or roles.has_role(user, *roles.TICKET_AGENTS)


def assessment_file(user, pk):
    item = get_object_or_404(Assessment, pk=pk)
    return item.attachment, roles.has_role(user, *roles.VERIFIERS)


FILES = {"document": document_file, "receipt": receipt_file, "attachment": attachment_file, "assessment": assessment_file}


@login_required
def private_file(request, kind, pk):
    if kind not in FILES:
        raise Http404
    file, allowed = FILES[kind](request.user, pk)
    if not allowed:
        raise PermissionDenied
    if not file:
        raise Http404
    extension = file.name.rsplit(".", 1)[-1]
    response = FileResponse(file.open("rb"), filename=f"{kind}-{pk}.{extension}")
    response["X-Content-Type-Options"] = "nosniff"
    return response
