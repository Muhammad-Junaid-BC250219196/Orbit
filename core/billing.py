import os

import stripe
from django.db import transaction
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .models import Workspace

limits = {
    "Free": (1, 5, 7),
    "Starter": (3, 50, 10),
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


def checkout(space, plan):
    price = os.environ["PRICE_" + plan.upper()]
    base = os.environ["PUBLIC_URL"].rstrip("/") + f"/{space.pk}/billing/"
    key = os.environ["STRIPE_KEY"]
    if not space.customer:
        space.customer = stripe.Customer.create(
            api_key=key,
            metadata={"workspace": str(space.pk)},
            idempotency_key=f"orbit-workspace-{space.pk}",
        ).id
        space.save(update_fields=["customer"])
    return stripe.checkout.Session.create(
        api_key=key,
        customer=space.customer,
        mode="subscription",
        line_items=[{"price": price, "quantity": 1}],
        success_url=base,
        cancel_url=base,
        client_reference_id=str(space.pk),
        allow_promotion_codes=True,
    ).url
