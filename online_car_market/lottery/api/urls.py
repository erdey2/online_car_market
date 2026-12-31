from rest_framework.routers import DefaultRouter

from .views.campaign import (
    CampaignViewSet,
    AdminCampaignViewSet,
    LotteryPaymentViewSet,
    AdminPaymentViewSet,
    LotteryEntryViewSet,
    LotteryWinnerViewSet,
)

app_name = "lottery"

router = DefaultRouter()

# Public campaign endpoints
router.register(
    r"campaigns",
    CampaignViewSet,
    basename="campaign",
)

# Admin campaign endpoints
router.register(
    r"admin/campaigns",
    AdminCampaignViewSet,
    basename="admin-campaign",
)

# Participant payment endpoints
router.register(
    r"payments",
    LotteryPaymentViewSet,
    basename="payment",
)

# Admin payment endpoints
router.register(
    r"admin/payments",
    AdminPaymentViewSet,
    basename="admin-payment",
)

# Participant entries
router.register(
    r"my-entries",
    LotteryEntryViewSet,
    basename="my-entry",
)

# Public winners
router.register(
    r"winners",
    LotteryWinnerViewSet,
    basename="winner",
)

urlpatterns = router.urls
