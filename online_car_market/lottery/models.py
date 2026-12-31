from django.db import models
from django.conf import settings
from django.utils import timezone
from cloudinary.models import CloudinaryField

class LotteryCampaign(models.Model):

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PENDING_APPROVAL = "pending_approval", "Pending Approval"
        SCHEDULED = "scheduled", "Scheduled"
        OPEN = "open", "Open"
        CLOSED = "closed", "Closed"
        DRAWN = "drawn", "Drawn"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    car = models.ForeignKey(
        "inventory.Car",
        on_delete=models.PROTECT,
        related_name="lottery_campaigns"
    )
    entry_price = models.DecimalField(max_digits=12, decimal_places=2)
    max_entries = models.PositiveIntegerField()
    start_date = models.DateTimeField()
    end_date = models.DateTimeField()
    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.DRAFT
    )
    terms_conditions = models.TextField()
    permit_reference = models.CharField(max_length=150, blank=True)
    regulatory_approved_at = models.DateTimeField(null=True, blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_lottery_campaigns"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    activated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="approved_lottery_campaigns"
    )

    activated_at = models.DateTimeField(
        null=True,
        blank=True
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

class LotteryPayment(models.Model):

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        REFUND_PENDING = "refund_pending", "Refund Pending"
        REFUNDED = "refunded", "Refunded"

    class PaymentMethod(models.TextChoices):
        BANK = "bank", "Bank Transfer"
        TELEBIRR = "telebirr", "Telebirr"
        OTHER = "other", "Other"

    campaign = models.ForeignKey(
        "lottery.LotteryCampaign",
        on_delete=models.PROTECT,
        related_name="payments"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="lottery_payments"
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    payment_method = models.CharField(max_length=30, choices=PaymentMethod.choices)
    transaction_reference = models.CharField(max_length=150)
    receipt_image = CloudinaryField(
        'image',
        folder='hulucar/lottery/receipts',
        blank=True,
        null=True
    )

    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.PENDING
    )
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="verified_lottery_payments"
    )

    verified_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["payment_method", "transaction_reference"],
                name="unique_lottery_payment_reference",
            )
        ]

    def __str__(self):
        return f"{self.user} - {self.amount}"

class LotteryEntry(models.Model):

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        VOID = "void", "Void"

    campaign = models.ForeignKey(
        "lottery.LotteryCampaign",
        on_delete=models.PROTECT,
        related_name="entries"
    )

    payment = models.ForeignKey(
        "lottery.LotteryPayment",
        on_delete=models.PROTECT,
        related_name="entries"
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="lottery_entries"
    )

    ticket_number = models.CharField(max_length=50, unique=True)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.ACTIVE
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return self.ticket_number

class LotteryDraw(models.Model):

    campaign = models.OneToOneField(
        "lottery.LotteryCampaign",
        on_delete=models.PROTECT,
        related_name="draw"
    )

    participant_count = models.PositiveIntegerField()
    entries_hash = models.CharField(max_length=64)
    algorithm_version = models.CharField(max_length=50)
    random_seed_commitment = models.CharField(max_length=128, blank=True)

    evidence_file = models.FileField(
        upload_to="lottery/draws/",
        null=True,
        blank=True
    )
    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT
    )
    drawn_at = models.DateTimeField(auto_now_add=True)

class LotteryWinner(models.Model):

    campaign = models.OneToOneField(
        "lottery.LotteryCampaign",
        on_delete=models.PROTECT,
        related_name="winner"
    )

    draw = models.OneToOneField("lottery.LotteryDraw", on_delete=models.PROTECT)
    entry = models.OneToOneField("lottery.LotteryEntry", on_delete=models.PROTECT)
    identity_verified = models.BooleanField(default=False)
    prize_delivered = models.BooleanField(default=False)
    delivery_date = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

class LotteryAuditLog(models.Model):

    campaign = models.ForeignKey(
        "lottery.LotteryCampaign",
        on_delete=models.PROTECT,
        related_name="audit_logs"
    )
    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT
    )
    action = models.CharField(max_length=100)
    description = models.TextField()
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
