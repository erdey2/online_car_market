import hashlib
import secrets
from django.db import transaction
from django.utils import timezone
from ..models import (LotteryCampaign, LotteryEntry,
                      LotteryPayment, LotteryDraw,
                      LotteryWinner, LotteryAuditLog)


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

    # Prevent drawing an already drawn campaign.
    if LotteryDraw.objects.filter(campaign=campaign).exists():
        raise ValueError("A draw has already been performed.")

    eligible_entries = list(
        LotteryEntry.objects.filter(
            campaign=campaign,
            status=LotteryEntry.Status.ACTIVE,
            payment__status=LotteryPayment.Status.APPROVED,
        ).order_by("ticket_number")
    )

    if not eligible_entries:
        raise ValueError(
            "There are no eligible entries for this campaign."
        )

    # Hash the ordered list of eligible ticket numbers.
    ticket_data = "\n".join(
        entry.ticket_number for entry in eligible_entries
    )

    entries_hash = hashlib.sha256(
        ticket_data.encode("utf-8")
    ).hexdigest()

    # Cryptographically secure random selection.
    winner_entry = secrets.choice(eligible_entries)

    # Number of distinct participants, not number of tickets.
    participant_count = len({
        entry.user_id for entry in eligible_entries
    })

    draw = LotteryDraw.objects.create(
        campaign=campaign,
        participant_count=participant_count,
        entries_hash=entries_hash,
        algorithm_version="secrets.choice-v1",
        performed_by=admin_user,
    )

    winner = LotteryWinner.objects.create(
        campaign=campaign,
        draw=draw,
        entry=winner_entry,
    )

    campaign.status = LotteryCampaign.Status.DRAWN
    campaign.save(update_fields=["status", "updated_at"])

    LotteryAuditLog.objects.create(
        campaign=campaign,
        performed_by=admin_user,
        action="CAMPAIGN_DRAWN",
        description=(
            f"Draw performed. "
            f"Winner ticket: {winner_entry.ticket_number}. "
            f"Eligible tickets: {len(eligible_entries)}. "
            f"Distinct participants: {participant_count}. "
            f"Entries SHA-256: {entries_hash}."
        ),
    )

    return winner
