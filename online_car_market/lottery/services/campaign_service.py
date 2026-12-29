from django.db import transaction
from django.utils import timezone
from ..models import LotteryCampaign, LotteryEntry, LotteryPayment


@transaction.atomic
def close_campaign_if_required(campaign_id):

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

    if capacity_reached or deadline_reached:

        campaign.status = LotteryCampaign.Status.CLOSED
        campaign.save(update_fields=["status", "updated_at"])

        return True

    return False
