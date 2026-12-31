import hashlib
import secrets

from django.db import transaction

from ..models import (
    LotteryCampaign,
    LotteryEntry,
    LotteryPayment,
    LotteryDraw,
    LotteryWinner,
    LotteryAuditLog,
)


@transaction.atomic
def perform_draw(campaign_id, admin_user):

    campaign = (
        LotteryCampaign.objects
        .select_for_update()
        .get(id=campaign_id)
    )

    if campaign.status != LotteryCampaign.Status.CLOSED:
        raise ValueError(
            "Only closed campaigns can be drawn."
        )

    if LotteryDraw.objects.filter(campaign=campaign).exists():
        raise ValueError(
            "A draw has already been performed."
        )

    # Get all eligible tickets in a deterministic order.
    eligible_entries = list(
        LotteryEntry.objects.filter(
            campaign=campaign,
            status=LotteryEntry.Status.ACTIVE,
            payment__status=LotteryPayment.Status.APPROVED,
        ).select_related(
            "user",
            "payment",
        ).order_by("ticket_number")
    )

    if not eligible_entries:
        raise ValueError(
            "There are no eligible entries for this campaign."
        )

    # Create a hash of the eligible ticket snapshot.
    ticket_data = "\n".join(
        entry.ticket_number
        for entry in eligible_entries
    )

    entries_hash = hashlib.sha256(
        ticket_data.encode("utf-8")
    ).hexdigest()

    # Secure random winner selection.
    winner_entry = secrets.choice(eligible_entries)

    participant_count = len({
        entry.user_id
        for entry in eligible_entries
    })

    # Create draw record.
    draw = LotteryDraw.objects.create(
        campaign=campaign,
        participant_count=participant_count,
        entries_hash=entries_hash,
        algorithm_version="secrets.choice-v1",
        performed_by=admin_user,
    )

    # Create winner record.
    winner = LotteryWinner.objects.create(
        campaign=campaign,
        draw=draw,
        entry=winner_entry,
    )

    campaign.status = LotteryCampaign.Status.DRAWN

    campaign.save(update_fields=[
        "status",
        "updated_at",
    ])

    # Record the draw in the audit log.
    LotteryAuditLog.objects.create(
        campaign=campaign,
        performed_by=admin_user,
        action="CAMPAIGN_DRAWN",
        description=(
            f"Campaign draw completed. "
            f"Winner ticket: {winner_entry.ticket_number}. "
            f"Eligible tickets: {len(eligible_entries)}. "
            f"Distinct participants: {participant_count}. "
            f"Entries SHA-256: {entries_hash}. "
            f"Algorithm: secrets.choice-v1."
        ),
    )

    return winner
