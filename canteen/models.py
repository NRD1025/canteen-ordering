from django.conf import settings
from django.db import models


class Stall(models.Model):
    name = models.CharField(max_length=100)
    letter = models.CharField(max_length=1, unique=True, help_text="Ticket prefix, e.g. A")
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to="stalls/", blank=True)

    def __str__(self):
        return self.name


class StallStaff(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    stall = models.ForeignKey(Stall, on_delete=models.CASCADE, related_name="staff")

    def __str__(self):
        return f"{self.user.username} ({self.stall.name})"


class MenuItem(models.Model):
    stall = models.ForeignKey(Stall, on_delete=models.CASCADE, related_name="items")
    name = models.CharField(max_length=150)
    price = models.DecimalField(max_digits=8, decimal_places=2)
    image = models.ImageField(upload_to="menu/", blank=True)
    is_available = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} ({self.stall.name})"


class Order(models.Model):
    PAYMENT_CHOICES = [("cash", "Cash"), ("card", "Card"), ("gcash", "GCash")]
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("confirmed", "Confirmed"),
        ("preparing", "Preparing"),
        ("ready", "Ready"),
        ("completed", "Completed"),
        ("cancelled", "Cancelled"),
    ]

    stall = models.ForeignKey(Stall, on_delete=models.PROTECT, related_name="orders")
    ticket_number = models.CharField(max_length=10)
    reference_code = models.CharField(max_length=12, unique=True)
    customer_name = models.CharField(max_length=100, blank=True)
    payment_method = models.CharField(max_length=10, choices=PAYMENT_CHOICES)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="pending")
    total = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.ticket_number} ({self.status})"


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    menu_item = models.ForeignKey(MenuItem, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField(default=1)
    price = models.DecimalField(max_digits=8, decimal_places=2)  # price at time of order

    @property
    def line_total(self):
        return self.quantity * self.price
    
    def __str__(self):
        return f"{self.quantity} x {self.menu_item.name}"