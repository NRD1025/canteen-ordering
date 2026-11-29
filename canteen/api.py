import json
from functools import wraps

from django.contrib.auth import authenticate, login
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .models import StallStaff

ACTIVE = ["pending", "confirmed", "preparing", "ready"]

# Same rules as the Tkinter buttons, enforced again on the server
NEXT_ACTIONS = {
    "pending":   ["confirmed", "cancelled"],
    "confirmed": ["preparing", "cancelled"],
    "preparing": ["ready", "cancelled"],
    "ready":     ["completed", "cancelled"],
}


def read_json(request):
    try:
        return json.loads(request.body or b"{}")
    except ValueError:
        return {}


def staff_required(view):
    """Must be logged in AND linked to a stall. Sets request.stall."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({"ok": False, "error": "Login required"}, status=401)
        staff = StallStaff.objects.filter(user=request.user).select_related("stall").first()
        if staff is None:
            return JsonResponse({"ok": False, "error": "Not stall staff"}, status=403)
        request.stall = staff.stall   # the stall comes from the DB, never from the client
        return view(request, *args, **kwargs)
    return wrapper


@csrf_exempt
@require_POST
def api_login(request):
    data = read_json(request)
    user = authenticate(request,
                        username=data.get("username", ""),
                        password=data.get("password", ""))
    staff = StallStaff.objects.filter(user=user).select_related("stall").first() if user else None
    if staff is None:
        return JsonResponse({"ok": False})       # 200, so Tkinter shows "Wrong username or password"
    login(request, user)                         # creates the session cookie
    return JsonResponse({"ok": True, "stall": staff.stall.name})


@staff_required
@require_GET
def api_orders(request):
    stall = request.stall
    active = (stall.orders.filter(status__in=ACTIVE)
              .prefetch_related("items__menu_item"))          # already oldest first (Meta.ordering)
    done = stall.orders.filter(status="completed",
                               created_at__date=timezone.localdate()).count()

    orders = []
    for o in active:
        local = timezone.localtime(o.created_at)
        orders.append({
            "id": o.id,
            "ticket_number": o.ticket_number,
            "customer_name": o.customer_name,
            "payment_method": o.payment_method,
            "status": o.status,
            "total": float(o.total),
            "created_at": local.strftime("%I:%M %p").lstrip("0"),
            "items": [{"name": i.menu_item.name, "quantity": i.quantity} for i in o.items.all()],
        })
    return JsonResponse({"completed_today": done, "orders": orders})


@csrf_exempt
@staff_required
@require_POST
def api_order_status(request, order_id):
    order = request.stall.orders.filter(id=order_id).first()   # only THIS stall's orders
    if order is None:
        return JsonResponse({"ok": False, "error": "Order not found"}, status=404)

    new_status = read_json(request).get("status")
    if new_status not in NEXT_ACTIONS.get(order.status, []):
        return JsonResponse({"ok": False, "error": "Status change not allowed"}, status=400)

    order.status = new_status
    order.save(update_fields=["status"])
    return JsonResponse({"ok": True})


@staff_required
@require_GET
def api_menu(request):
    items = request.stall.items.order_by("id")
    return JsonResponse({"items": [
        {"id": i.id, "name": i.name, "price": float(i.price), "is_available": i.is_available}
        for i in items
    ]})


@csrf_exempt
@staff_required
@require_POST
def api_availability(request, item_id):
    item = request.stall.items.filter(id=item_id).first()      # only THIS stall's items
    if item is None:
        return JsonResponse({"ok": False, "error": "Item not found"}, status=404)

    value = read_json(request).get("is_available")
    if not isinstance(value, bool):
        return JsonResponse({"ok": False, "error": "is_available must be true or false"}, status=400)

    item.is_available = value
    item.save(update_fields=["is_available"])
    return JsonResponse({"ok": True})