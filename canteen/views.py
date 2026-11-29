import secrets
from decimal import Decimal

from django.contrib import messages
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import MenuItem, Order, OrderItem, Stall

MAX_QTY = 20
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I to avoid confusion
ACTIVE_STATUSES = ["pending", "confirmed", "preparing", "ready"]


# ---------- helpers ----------
def get_cart_rows(request):
    """Return (stall, rows, total) built from the session cart + database."""
    cart = request.session.get("cart")
    if not cart or not cart["items"]:
        return None, [], Decimal("0")

    stall = Stall.objects.filter(id=cart["stall_id"]).first()
    items = MenuItem.objects.filter(stall=stall, id__in=cart["items"].keys()).order_by("id")

    rows, total = [], Decimal("0")
    for item in items:
        qty = cart["items"][str(item.id)]
        line_total = item.price * qty
        rows.append({"item": item, "quantity": qty, "line_total": line_total})
        total += line_total
    return stall, rows, total


def back_to_item(item):
    """Redirect to the stall page, scrolled to the item's card."""
    return redirect(f"{reverse('stall_detail', args=[item.stall_id])}#item-{item.id}")


def make_reference_code():
    """Random 8-character code; retried in the rare case it already exists."""
    while True:
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
        if not Order.objects.filter(reference_code=code).exists():
            return code


def remember_order(request, code):
    """Store the reference code in this browser's session list."""
    codes = request.session.get("my_orders", [])
    if code not in codes:
        codes.append(code)
    request.session["my_orders"] = codes


def main_context(request, track_error=None):
    codes = request.session.get("my_orders", [])
    current = Order.objects.filter(
        reference_code__in=codes, status__in=ACTIVE_STATUSES
    ).select_related("stall")
    return {
        "stalls": Stall.objects.all(),
        "current_orders": current,
        "track_error": track_error,
    }


def create_order(stall, rows, total, name, payment):
    """Create the order, its items and its ticket number in one transaction."""
    with transaction.atomic():
        # Lock the stall row so two checkouts can't get the same ticket number
        Stall.objects.select_for_update().get(pk=stall.pk)

        today = timezone.localdate()
        count_today = Order.objects.filter(stall=stall, created_at__date=today).count()
        ticket = f"{stall.letter}-{count_today + 1:03d}"

        status = "pending" if payment == "cash" else "confirmed"  # online payments are auto-confirmed

        order = Order.objects.create(
            stall=stall,
            ticket_number=ticket,
            reference_code=make_reference_code(),
            customer_name=name,
            payment_method=payment,
            status=status,
            total=total,
        )
        
        OrderItem.objects.bulk_create([
            OrderItem(order=order, menu_item=r["item"], quantity=r["quantity"], price=r["item"].price)
            for r in rows
        ])
    return order


# ---------- pages ----------
def main(request):
    return render(request, "canteen/main.html", main_context(request))


def stall_detail(request, stall_id):
    stall = get_object_or_404(Stall, id=stall_id)
    return render(request, "canteen/stall.html", {
        "stall": stall,
        "items": stall.items.order_by("id"),
    })


@require_POST
def cart_add(request):
    try:
        item_id = int(request.POST.get("item_id", ""))
    except ValueError:
        return redirect("main")
    item = get_object_or_404(MenuItem, id=item_id)

    try:
        qty = int(request.POST.get("quantity", 1))
    except ValueError:
        qty = 1
    qty = max(1, min(qty, MAX_QTY))

    # Server-side: sold-out items can never be added, even with a forged POST
    if not item.is_available:
        messages.error(request, f"{item.name} is sold out.")
        return back_to_item(item)

    cart = request.session.get("cart")

    # Server-side one-stall rule
    if cart and cart["items"] and cart["stall_id"] != item.stall_id:
        request.session["cart_conflict"] = True
        return redirect("cart")

    if not cart or not cart["items"]:
        cart = {"stall_id": item.stall_id, "items": {}}

    key = str(item.id)  # JSON session keys must be strings
    cart["items"][key] = min(cart["items"].get(key, 0) + qty, MAX_QTY)
    request.session["cart"] = cart  # reassign so Django saves the change

    messages.success(request, f"Added {qty} x {item.name} to your cart.")
    return back_to_item(item)


def cart_view(request):
    if request.method == "POST":
        cart = request.session.get("cart")
        action = request.POST.get("action")
        if cart:
            if action == "clear":
                del request.session["cart"]
            elif action == "remove":
                cart["items"].pop(request.POST.get("item_id", ""), None)
                if cart["items"]:
                    request.session["cart"] = cart
                else:
                    del request.session["cart"]
        return redirect("cart")

    stall, rows, total = get_cart_rows(request)
    return render(request, "canteen/cart.html", {
        "stall": stall,
        "rows": rows,
        "count": len(rows),
        "total": total,
        "conflict": request.session.pop("cart_conflict", False),
    })


def checkout(request):
    stall, rows, total = get_cart_rows(request)
    if not rows:
        return redirect("cart")

    if request.method == "POST":
        # Re-check availability: an item may have sold out while in the cart
        sold_out = [r["item"].name for r in rows if not r["item"].is_available]
        if sold_out:
            messages.error(request, "Sold out: " + ", ".join(sold_out) + ". Remove it to continue.")
            return redirect("cart")

        payment = request.POST.get("payment_method")
        if payment not in dict(Order.PAYMENT_CHOICES):
            return redirect("checkout")
        name = request.POST.get("customer_name", "").strip()[:100]

        order = create_order(stall, rows, total, name, payment)
        remember_order(request, order.reference_code)
        del request.session["cart"]
        return redirect("receipt", reference_code=order.reference_code)

    return render(request, "canteen/checkout.html", {
        "stall": stall, "rows": rows, "total": total,
    })


def receipt(request, reference_code):
    order = get_object_or_404(Order, reference_code=reference_code.upper())
    return render(request, "canteen/receipt.html", {"order": order})


@require_POST
def track_order(request):
    code = request.POST.get("reference_code", "").strip().upper()
    order = Order.objects.filter(reference_code=code).first() if code else None
    if order is None:
        return render(request, "canteen/main.html",
                      main_context(request, track_error="No order found with that code. Check it and try again."))
    remember_order(request, order.reference_code)
    return redirect("receipt", reference_code=order.reference_code)


def order_status(request, reference_code):
    """Public endpoint: returns ONLY the status, nothing personal."""
    order = get_object_or_404(Order, reference_code=reference_code.upper())
    return JsonResponse({"status": order.status, "label": order.get_status_display()})