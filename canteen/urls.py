from django.urls import path
from . import api, views

urlpatterns = [
    # customer pages
    path("", views.main, name="main"),
    path("stall/<int:stall_id>/", views.stall_detail, name="stall_detail"),
    path("cart/", views.cart_view, name="cart"),
    path("cart/add/", views.cart_add, name="cart_add"),
    path("checkout/", views.checkout, name="checkout"),
    path("receipt/<str:reference_code>/", views.receipt, name="receipt"),
    path("track/", views.track_order, name="track_order"),
    path("status/<str:reference_code>/", views.order_status, name="order_status"),

    # staff API (used only by Tkinter)
    path("api/login/", api.api_login),
    path("api/orders/", api.api_orders),
    path("api/orders/<int:order_id>/status/", api.api_order_status),
    path("api/menu/", api.api_menu),
    path("api/menu/<int:item_id>/availability/", api.api_availability),
]