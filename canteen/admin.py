from django.contrib import admin

from .models import MenuItem, Order, OrderItem, Stall, StallStaff

admin.site.register(Stall)
admin.site.register(StallStaff)
admin.site.register(MenuItem)


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("ticket_number", "stall", "status", "total", "created_at")
    inlines = [OrderItemInline]