from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from core.limits import too_many
from core.web import applicant_required, attempt
from support import services
from support.models import CATEGORIES


@applicant_required
def home(request):
    if request.method == "POST":
        if too_many(request, "ticket", 10):
            messages.error(request, "Too many tickets in a short time. Please try again later.")
        else:
            application = request.user.applications.filter(pk=request.POST.get("application") or None).first()
            created = []
            if attempt(request, lambda: created.append(services.create_ticket(
                request.user, request.POST.get("subject"), request.POST.get("category"), request.POST.get("message"),
                request.user, application, upload=request.FILES.get("attachment"),
            )), "Your ticket has been raised."):
                return redirect("support-ticket", created[0].pk)
    return render(request, "support/home.html", {
        "tickets": request.user.tickets.all(), "categories": [c for c, _ in CATEGORIES],
        "applications": request.user.applications.select_related("scheme"),
    })


@applicant_required
def ticket(request, pk):
    item = get_object_or_404(request.user.tickets, pk=pk)
    if request.method == "POST" and not too_many(request, "reply", 60):
        if attempt(request, lambda: services.add_message(
            item, request.user, request.POST.get("message"), from_staff=False, upload=request.FILES.get("attachment"),
        ), "Reply sent."):
            return redirect("support-ticket", pk)
    return render(request, "support/ticket.html", {"ticket": item, "thread": item.messages.filter(internal=False)})
