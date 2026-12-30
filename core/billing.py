import os

import stripe
from django.db import transaction
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .models import Workspace

limits = {
    "Free": (1, 5, 1),
    "Starter": (3, 50, 3),
    "Pro": (10, 200, 15),
    "Agency": (25, 500, 50),
    "Enterprise": (100, 2000, 200),
}


@csrf_exempt
@require_POST
@transaction.atomic
def webhook(request):
    secret = os.getenv("STRIPE_WEBHOOK_SECRET")
    if not secret:
        return HttpResponse(status=503)
    try:
        e = stripe.Webhook.construct_event(
            request.body, request.headers.get("Stripe-Signature", ""), secret
        )
    except (ValueError, stripe.SignatureVerificationError):
        return HttpResponse(status=400)
    if e.type in (
        "customer.subscription.updated",
        "customer.subscription.created",
        "customer.subscription.deleted",
    ):
        obj = e.data.object
        s = Workspace.objects.select_for_update().filter(customer=obj.customer).first()
        if (
            s
            and s.event_set.get_or_create(reference=e.id, defaults=dict(kind=e.type))[1]
            and e.created >= s.billing_time
        ):
            price = obj["items"].data[0].price.id
            s.plan = next(
                (
                    p
                    for p in limits
                    if os.getenv("PRICE_" + p.upper()) == price
                    and obj.status in ["active", "trialing"]
                ),
                "Free",
            )
            s.billing_time = e.created
            s.save()
    return HttpResponse()
