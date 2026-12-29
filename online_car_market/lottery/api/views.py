from django.db import transaction
from django.utils import timezone

from rest_framework import generics, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny

from drf_spectacular.utils import extend_schema, OpenApiResponse

from ..models import LotteryCampaign, LotteryPayment, LotteryEntry, LotteryWinner
from .serializers import (LotteryCampaignListSerializer, LotteryCampaignCreateSerializer,
                          LotteryPaymentListSerializer, LotteryPaymentCreateSerializer,
                          LotteryEntrySerializer, LotteryWinnerSerializer, LotteryPaymentReviewSerializer)

from ..services.campaign_service import close_campaign_if_required
from ..services.payment_service import approve_payment
from ..services.draw_service import perform_draw

from ..permissions import IsLotteryAdmin, IsSuperAdmin

class CampaignListView(generics.ListAPIView):
    """
    Public campaign listing.
    """

    serializer_class = LotteryCampaignListSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):

        return LotteryCampaign.objects.filter(
            status=LotteryCampaign.Status.OPEN
        ).order_by("-created_at")

class CampaignDetailView(generics.RetrieveAPIView):
    """
    Campaign details.
    """

    serializer_class = LotteryCampaignListSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):

        return LotteryCampaign.objects.filter(
            status__in=[
                LotteryCampaign.Status.OPEN,
                LotteryCampaign.Status.CLOSED,
                LotteryCampaign.Status.DRAWN,
                LotteryCampaign.Status.COMPLETED,
            ]
        )

class AdminCampaignListCreateView(generics.ListCreateAPIView):
    """
    Admin campaign management.
    """

    permission_classes = [IsAuthenticated, IsLotteryAdmin]

    def get_queryset(self):

        return LotteryCampaign.objects.all().order_by("-created_at")

    def get_serializer_class(self):

        if self.request.method == "POST":
            return LotteryCampaignCreateSerializer

        return LotteryCampaignListSerializer

class LotteryPaymentCreateView(generics.CreateAPIView):
    """
    Participant submits payment evidence.
    """
    serializer_class = LotteryPaymentCreateSerializer
    permission_classes = [IsAuthenticated]

class MyLotteryPaymentsView(generics.ListAPIView):
    """
    Authenticated user's payment history.
    """

    serializer_class = LotteryPaymentListSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):

        return LotteryPayment.objects.filter(
            user=self.request.user
        ).select_related(
            "campaign",
            "user"
        ).order_by("-created_at")

class AdminPendingPaymentsView(generics.ListAPIView):
    """
    List pending payment submissions.
    """

    serializer_class = LotteryPaymentListSerializer

    permission_classes = [IsAuthenticated, IsLotteryAdmin]

    def get_queryset(self):

        return LotteryPayment.objects.filter(
            status=LotteryPayment.Status.PENDING
        ).select_related(
            "user",
            "campaign"
        ).order_by("created_at")

class AdminPaymentReviewView(APIView):
    """
    Approve or reject a payment.
    """

    permission_classes = [IsAuthenticated, IsLotteryAdmin]

    @extend_schema(
        request=LotteryPaymentReviewSerializer,
        responses={
            200: OpenApiResponse(
                description="Payment reviewed successfully."
            ),
            400: OpenApiResponse(
                description="Invalid payment review."
            ),
            404: OpenApiResponse(
                description="Payment not found."
            ),
        }
    )
    def post(self, request, pk):

        serializer = LotteryPaymentReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        action = serializer.validated_data["action"]

        try:
            payment = LotteryPayment.objects.get(pk=pk)
            if action == "approve":
                entries = approve_payment(payment_id=payment.id, admin_user=request.user)

                return Response({
                    "message": "Payment approved successfully.",
                    "payment_id": payment.id,
                    "generated_entries": len(entries),
                })

            if action == "reject":
                with transaction.atomic():

                    payment = (LotteryPayment.objects.select_for_update().get(pk=pk))

                    if payment.status != LotteryPayment.Status.PENDING:
                        return Response(
                            {
                                "message": (
                                    "Only pending payments "
                                    "can be rejected."
                                )
                            },
                            status=status.HTTP_400_BAD_REQUEST
                        )

                    payment.status = LotteryPayment.Status.REJECTED
                    payment.verified_by = request.user
                    payment.verified_at = timezone.now()
                    payment.rejection_reason = (
                        serializer.validated_data[
                            "rejection_reason"
                        ]
                    )

                    payment.save()

                return Response({
                    "message": "Payment rejected successfully.",
                    "payment_id": payment.id,
                })

        except LotteryPayment.DoesNotExist:

            return Response(
                {"message": "Payment not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        except ValueError as exc:

            return Response(
                {"message": str(exc)},
                status=status.HTTP_400_BAD_REQUEST
            )

class MyLotteryEntriesView(generics.ListAPIView):
    """
    List entries belonging to the authenticated user.
    """
    serializer_class = LotteryEntrySerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):

        return LotteryEntry.objects.filter(
            user=self.request.user,
            status=LotteryEntry.Status.ACTIVE,
            payment__status=LotteryPayment.Status.APPROVED,
        ).select_related(
            "campaign",
            "payment"
        ).order_by("-created_at")

class LotteryWinnerListView(generics.ListAPIView):
    """
    Display officially published winners.
    """
    serializer_class = LotteryWinnerSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):

        return LotteryWinner.objects.filter(
            campaign__status="completed",
            identity_verified=True,
        ).select_related(
            "campaign",
            "entry"
        ).order_by("-created_at")

class AdminCampaignCloseView(APIView):
    """
    Close a campaign when its closing conditions are satisfied.
    """

    permission_classes = [IsAuthenticated, IsLotteryAdmin]

    def post(self, request, pk):

        try:
            campaign = LotteryCampaign.objects.get(pk=pk)
            closed = close_campaign_if_required(campaign_id=campaign.id)

            if not closed:

                return Response(
                    {
                        "message": (
                            "Campaign could not be closed. "
                            "Check its status and closing conditions."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            return Response({
                "message": "Campaign closed successfully."
            })

        except LotteryCampaign.DoesNotExist:

            return Response(
                {"message": "Campaign not found."},
                status=status.HTTP_404_NOT_FOUND
            )

class AdminCampaignDrawView(APIView):
    """
    Execute an authorized campaign draw.
    """
    permission_classes = [IsAuthenticated, IsSuperAdmin]
    def post(self, request, pk):

        try:

            result = perform_draw(campaign_id=pk, admin_user=request.user)

            return Response({
                "message": "Draw completed successfully.",
                "winner_ticket": result.entry.ticket_number,
            })

        except LotteryCampaign.DoesNotExist:

            return Response(
                {"message": "Campaign not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        except ValueError as exc:

            return Response(
                {"message": str(exc)},
                status=status.HTTP_400_BAD_REQUEST
            )






