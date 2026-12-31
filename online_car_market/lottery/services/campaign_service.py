from django.db import transaction
from django.utils import timezone

from ..models import (
    LotteryCampaign,
    LotteryEntry,
    LotteryPayment,
    LotteryAuditLog,
)


@transaction.atomic
def open_campaign(campaign_id, admin_user):

    campaign = (
        LotteryCampaign.objects
        .select_for_update()
        .get(id=campaign_id)
    )

    if campaign.status != LotteryCampaign.Status.DRAFT:
        raise ValueError(
            "Only draft campaigns can be opened."
        )

    now = timezone.now()

    if campaign.end_date <= now:
        raise ValueError(
            "Campaign deadline has already passed."
        )

    if campaign.end_date <= campaign.start_date:
        raise ValueError(
            "Campaign end date must be after its start date."
        )

    if campaign.entry_price <= 0:
        raise ValueError(
            "Campaign entry price must be greater than zero."
        )

    if campaign.max_entries <= 0:
        raise ValueError(
            "Campaign maximum entries must be greater than zero."
        )

    # Determine campaign status
    if campaign.start_date > now:
        campaign.status = LotteryCampaign.Status.SCHEDULED
    else:
        campaign.status = LotteryCampaign.Status.OPEN

    campaign.activated_by = admin_user
    campaign.activated_at = now

    campaign.save(update_fields=[
        "status",
        "activated_by",
        "activated_at",
        "updated_at",
    ])

    LotteryAuditLog.objects.create(
        campaign=campaign,
        performed_by=admin_user,
        action="CAMPAIGN_OPENED",
        description=(
            "Campaign activated by HuluCar administration."
        ),
    )

    return campaign

@transaction.atomic
def close_campaign_if_required(campaign_id, admin_user):

    campaign = (
        LotteryCampaign.objects
        .select_for_update()
        .get(id=campaign_id)
    )

    if campaign.status != LotteryCampaign.Status.OPEN:
        return False

    eligible_count = LotteryEntry.objects.filter(
        campaign=campaign,
        status=LotteryEntry.Status.ACTIVE,
        payment__status=LotteryPayment.Status.APPROVED,
    ).count()

    capacity_reached = eligible_count >= campaign.max_entries
    deadline_reached = timezone.now() >= campaign.end_date

    if not capacity_reached and not deadline_reached:
        return False

    campaign.status = LotteryCampaign.Status.CLOSED

    campaign.save(update_fields=[
        "status",
        "updated_at",
    ])

    LotteryAuditLog.objects.create(
        campaign=campaign,
        action="CAMPAIGN_CLOSED",
        performed_by=admin_user,
        description=(
            f"Campaign automatically closed. "
            f"Eligible entries: {eligible_count}. "
            f"Maximum entries: {campaign.max_entries}. "
            f"Capacity reached: {capacity_reached}. "
            f"Deadline reached: {deadline_reached}."
        ),
    )

    return True
