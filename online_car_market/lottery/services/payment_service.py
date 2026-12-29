import secrets
from decimal import Decimal
from django.db import transaction
from django.utils import timezone
from ..models import LotteryCampaign, LotteryPayment, LotteryEntry, LotteryAuditLog
from .campaign_service import close_campaign_if_required


def generate_ticket_number(campaign):
    """
    Generate a practically collision-resistant ticket number.
    """
    token = secrets.token_hex(8).upper()
    return f"LC{campaign.id}-{token}"

@transaction.atomic
def approve_payment(payment_id, admin_user):
    payment_info = LotteryPayment.objects.only("id", "campaign_id").get(id=payment_id)
    campaign = (
        LotteryCampaign.objects
        .select_for_update()
        .get(id=payment_info.campaign_id)
    )

    payment = (
        LotteryPayment.objects
        .select_for_update()
        .get(id=payment_id)
    )

    if payment.status != LotteryPayment.Status.PENDING:
        raise ValueError("Payment is not pending.")

    if campaign.status != LotteryCampaign.Status.OPEN:
        raise ValueError("Campaign is not open.")

    now = timezone.now()

    if now < campaign.start_date:
        raise ValueError("Campaign has not started.")

    if now >= campaign.end_date:
        raise ValueError("Campaign deadline has passed.")

    if campaign.entry_price <= Decimal("0"):
        raise ValueError("Invalid campaign entry price.")

    if payment.amount <= Decimal("0"):
        raise ValueError("Invalid payment amount.")

    if payment.campaign_id != campaign.id:
        raise ValueError("Payment campaign does not match.")

    entry_count_decimal = payment.amount / campaign.entry_price

    if entry_count_decimal != entry_count_decimal.to_integral_value():
        raise ValueError(
            "Payment must be an exact multiple of the entry price."
        )

    entry_count = int(entry_count_decimal)

    existing_count = LotteryEntry.objects.filter(
        campaign=campaign,
        status=LotteryEntry.Status.ACTIVE,
        payment__status=LotteryPayment.Status.APPROVED,
    ).count()

    remaining = campaign.max_entries - existing_count

    if entry_count > remaining:
        raise ValueError(
            f"Only {remaining} entries remain in this campaign."
        )

    # Approve the payment.
    payment.status = LotteryPayment.Status.APPROVED
    payment.verified_by = admin_user
    payment.verified_at = now
    payment.save(
        update_fields=[
            "status",
            "verified_by",
            "verified_at",
        ]
    )

    # Generate tickets.
    entries = []

    for _ in range(entry_count):
        entries.append(
            LotteryEntry(
                campaign=campaign,
                payment=payment,
                user=payment.user,
                ticket_number=generate_ticket_number(campaign),
                status=LotteryEntry.Status.ACTIVE,
            )
        )

    LotteryEntry.objects.bulk_create(entries)

    # Record the administrative action.
    LotteryAuditLog.objects.create(
        campaign=campaign,
        performed_by=admin_user,
        action="PAYMENT_APPROVED",
        description=(
            f"Payment {payment.id} approved. "
            f"{entry_count} entries generated."
        ),
    )

    # Close the campaign if its capacity has been reached.
    close_campaign_if_required(campaign.id)

    return entries
