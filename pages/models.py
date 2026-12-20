import uuid

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q


class SubmissionGuard(models.Model):
    """Short-lived counters and claims shared by all application workers."""

    key = models.CharField(max_length=64, primary_key=True)
    hits = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField(db_index=True)


class Course(models.Model):
    slug = models.SlugField(max_length=80, unique=True)
    name = models.CharField(max_length=160)
    category = models.CharField(max_length=80, default='Course')
    description = models.TextField()
    price = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(0)])
    is_available = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['display_order', 'name']

    def __str__(self):
        return self.name


class Order(models.Model):
    STATUS_NEW = 'new'
    STATUS_PENDING = 'pending'
    STATUS_CONTACTED = 'contacted'
    STATUS_COMPLETED = 'completed'
    STATUS_CANCELLED = 'cancelled'
    STATUS_CHOICES = [
        (STATUS_NEW, 'New'),
        (STATUS_PENDING, 'Pending payment'),
        (STATUS_CONTACTED, 'Contacted'),
        (STATUS_COMPLETED, 'Paid'),
        (STATUS_CANCELLED, 'Cancelled'),
    ]

    order_number = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    customer_name = models.CharField(max_length=120)
    customer_email = models.EmailField()
    notes = models.TextField(blank=True)
    subtotal = models.DecimalField(max_digits=8, decimal_places=2)
    checkout_fingerprint = models.CharField(max_length=64, blank=True, db_index=True)
    stripe_session_id = models.CharField(max_length=255, unique=True, null=True, blank=True)
    stripe_payment_intent_id = models.CharField(max_length=255, blank=True)
    owner_notified_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['checkout_fingerprint'],
                condition=Q(status='pending') & ~Q(checkout_fingerprint=''),
                name='unique_pending_checkout_fingerprint',
            ),
        ]

    def __str__(self):
        return f'Order {self.order_number} from {self.customer_name}'


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product_id = models.CharField(max_length=80)
    product_name = models.CharField(max_length=160)
    unit_price = models.DecimalField(max_digits=8, decimal_places=2)
    quantity = models.PositiveIntegerField()
    line_total = models.DecimalField(max_digits=8, decimal_places=2)

    def __str__(self):
        return f'{self.product_name} x {self.quantity}'
