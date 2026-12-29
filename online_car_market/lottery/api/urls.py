
from django.urls import path
from .views.campaign import (CampaignListView, CampaignDetailView, AdminCampaignListCreateView,
                             LotteryPaymentCreateView, MyLotteryPaymentsView, MyLotteryEntriesView,
                             AdminPaymentReviewView, LotteryWinnerListView, AdminPendingPaymentsView,
                             AdminPaymentReviewView, AdminCampaignCloseView, AdminCampaignDrawView)

app_name = "lottery"


urlpatterns = [

    # Public campaign endpoints
    path(
        "campaigns/",
        CampaignListView.as_view(),
        name="campaign-list"
    ),

    path(
        "campaigns/<int:pk>/",
        CampaignDetailView.as_view(),
        name="campaign-detail"
    ),

    # Participant payment endpoints
    path(
        "payments/",
        LotteryPaymentCreateView.as_view(),
        name="payment-create"
    ),

    path(
        "my-payments/",
        MyLotteryPaymentsView.as_view(),
        name="my-payments"
    ),

    # Participant entry endpoints
    path(
        "my-entries/",
        MyLotteryEntriesView.as_view(),
        name="my-entries"
    ),

    # Public winner endpoints
    path(
        "winners/",
        LotteryWinnerListView.as_view(),
        name="winner-list"
    ),

    # Admin campaign endpoints
    path(
        "admin/campaigns/",
        AdminCampaignListCreateView.as_view(),
        name="admin-campaign-list"
    ),

    path(
        "admin/campaigns/<int:pk>/close/",
        AdminCampaignCloseView.as_view(),
        name="admin-campaign-close"
    ),

    path(
        "admin/campaigns/<int:pk>/draw/",
        AdminCampaignDrawView.as_view(),
        name="admin-campaign-draw"
    ),

    # Admin payment endpoints
    path(
        "admin/payments/",
        AdminPendingPaymentsView.as_view(),
        name="admin-pending-payments"
    ),

    path(
        "admin/payments/<int:pk>/review/",
        AdminPaymentReviewView.as_view(),
        name="admin-payment-review"
    ),
]
