from django.db import transaction
from django.utils import timezone

from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response

from drf_spectacular.utils import extend_schema, OpenApiResponse

from ..models import (
    LotteryCampaign,
    LotteryPayment,
    LotteryEntry,
    LotteryWinner,
    LotteryAuditLog,
)

from ..serializers import (
    LotteryCampaignListSerializer,
    LotteryCampaignCreateSerializer,
    LotteryPaymentListSerializer,
    LotteryPaymentCreateSerializer,
    LotteryEntrySerializer,
    LotteryWinnerSerializer,
    LotteryPaymentReviewSerializer,
)

from ..services.campaign_service import (
    close_campaign_if_required,
    approve_campaign,
)

from ..services.payment_service import approve_payment
from ..services.draw_service import perform_draw

from ..permissions import IsLotteryAdmin, IsSuperAdmin


# PUBLIC CAMPAIGNS
class CampaignViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Public campaign listing and campaign details.
    """
    serializer_class = LotteryCampaignListSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):

        if self.action == "list":
            return LotteryCampaign.objects.filter(
                status=LotteryCampaign.Status.OPEN
            ).order_by("-created_at")

        return LotteryCampaign.objects.filter(
            status__in=[
                LotteryCampaign.Status.OPEN,
                LotteryCampaign.Status.CLOSED,
                LotteryCampaign.Status.DRAWN,
                LotteryCampaign.Status.COMPLETED,
            ]
        ).order_by("-created_at")

# ADMIN CAMPAIGN MANAGEMENT
class AdminCampaignViewSet(viewsets.ModelViewSet):
    """
    Admin campaign management.

    Admin operations:
    - Create campaign
    - List campaigns
    - View campaign details
    - Submit campaign for internal approval
    - Approve campaign
    - Close campaign
    - Draw campaign winner
    """
    permission_classes = [IsAuthenticated, IsLotteryAdmin]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):

        return LotteryCampaign.objects.all().select_related(
            "car",
            "created_by",
            "approved_by",
        ).order_by("-created_at")

    def get_serializer_class(self):

        if self.action == "create":
            return LotteryCampaignCreateSerializer

        return LotteryCampaignListSerializer

    # SUBMIT CAMPAIGN
    @extend_schema(
        request=None,
        responses={
            200: OpenApiResponse(
                description="Campaign submitted for internal approval."
            ),
            400: OpenApiResponse(
                description="Campaign cannot be submitted."
            ),
        },
    )
    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        """
        Submit a draft campaign for internal admin approval.
        """
        with transaction.atomic():

            campaign = self.get_object()

            if campaign.status != LotteryCampaign.Status.DRAFT:
                return Response(
                    {
                        "message": "Only draft campaigns can be submitted."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            now = timezone.now()

            if campaign.start_date <= now:
                return Response(
                    {
                        "message": "Campaign start date must be in the future."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if campaign.end_date <= campaign.start_date:
                return Response(
                    {
                        "message": "Campaign end date must be after its start date."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            campaign.status = LotteryCampaign.Status.PENDING_APPROVAL

            campaign.save(update_fields=[
                "status",
                "updated_at",
            ])

            LotteryAuditLog.objects.create(
                campaign=campaign,
                performed_by=request.user,
                action="CAMPAIGN_SUBMITTED",
                description="Campaign submitted for internal approval.",
            )

        return Response({
            "message": "Campaign submitted successfully.",
            "campaign_id": campaign.id,
            "status": campaign.status,
        })

    # APPROVE CAMPAIGN
    @extend_schema(
        request=None,
        responses={
            200: OpenApiResponse(
                description="Campaign approved successfully."
            ),
            400: OpenApiResponse(
                description="Campaign approval failed."
            ),
            404: OpenApiResponse(
                description="Campaign not found."
            ),
        },
    )
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        """
        Internally approve a submitted campaign.
        """

        try:
            with transaction.atomic():

                campaign = approve_campaign(
                    campaign_id=pk,
                    admin_user=request.user,
                )

                LotteryAuditLog.objects.create(
                    campaign=campaign,
                    performed_by=request.user,
                    action="CAMPAIGN_APPROVED",
                    description=(
                        "Campaign approved internally by HuluCar administration."
                    ),
                )

            return Response({
                "message": "Campaign approved successfully.",
                "campaign_id": campaign.id,
                "status": campaign.status,
                "approved_by": request.user.id,
                "approved_at": campaign.approved_at,
            })

        except LotteryCampaign.DoesNotExist:
            return Response(
                {"message": "Campaign not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        except ValueError as exc:
            return Response(
                {"message": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

    # CLOSE CAMPAIGN
    @extend_schema(
        request=None,
        responses={
            200: OpenApiResponse(
                description="Campaign closed successfully."
            ),
            400: OpenApiResponse(
                description="Campaign closing conditions are not satisfied."
            ),
            404: OpenApiResponse(
                description="Campaign not found."
            ),
        },
    )
    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        """
        Close a campaign when capacity or deadline conditions are satisfied.
        """

        try:
            campaign = self.get_object()

            closed = close_campaign_if_required(
                campaign_id=campaign.id
            )

            if not closed:
                return Response(
                    {
                        "message": (
                            "Campaign could not be closed. "
                            "Check its status and closing conditions."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            LotteryAuditLog.objects.create(
                campaign=campaign,
                performed_by=request.user,
                action="CAMPAIGN_CLOSED",
                description="Campaign closed by administrator.",
            )

            return Response({
                "message": "Campaign closed successfully."
            })

        except LotteryCampaign.DoesNotExist:
            return Response(
                {"message": "Campaign not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

    # DRAW WINNER
    @extend_schema(
        request=None,
        responses={
            200: OpenApiResponse(
                description="Campaign draw completed successfully."
            ),
            400: OpenApiResponse(
                description="Campaign draw failed."
            ),
            404: OpenApiResponse(
                description="Campaign not found."
            ),
        },
    )
    @action(
        detail=True,
        methods=["post"],
        permission_classes=[IsAuthenticated, IsSuperAdmin],
    )
    def draw(self, request, pk=None):
        """
        Execute the campaign winner draw.

        Only a super administrator can perform the draw.
        """

        try:
            result = perform_draw(
                campaign_id=pk,
                admin_user=request.user,
            )

            return Response({
                "message": "Draw completed successfully.",
                "campaign_id": pk,
                "winner_ticket": result.entry.ticket_number,
            })

        except LotteryCampaign.DoesNotExist:
            return Response(
                {"message": "Campaign not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        except ValueError as exc:
            return Response(
                {"message": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

    def get_permissions(self):
        """
        Apply stricter permission to the draw action.
        """

        if self.action == "draw":
            return [IsAuthenticated(), IsSuperAdmin()]

        return [permission() for permission in self.permission_classes]

# USER PAYMENT MANAGEMENT
class LotteryPaymentViewSet(viewsets.ModelViewSet):
    """
    Participant payment management.

    list: View the authenticated user's payments.
    create: Submit a new payment with receipt evidence.
    retrieve: View one of the authenticated user's payments.
    """

    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):

        return LotteryPayment.objects.filter(
            user=self.request.user
        ).select_related(
            "campaign",
            "user",
        ).order_by("-created_at")

    def get_serializer_class(self):

        if self.action == "create":
            return LotteryPaymentCreateSerializer

        return LotteryPaymentListSerializer

# ADMIN PAYMENT MANAGEMENT
class AdminPaymentViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Admin payment management.

    list: Display pending payment submissions.
    retrieve: View a pending payment.
    review: Approve or reject a payment.
    """

    serializer_class = LotteryPaymentListSerializer
    permission_classes = [IsAuthenticated, IsLotteryAdmin]

    def get_queryset(self):

        return LotteryPayment.objects.filter(
            status=LotteryPayment.Status.PENDING
        ).select_related(
            "user",
            "campaign",
        ).order_by("created_at")

    # APPROVE OR REJECT PAYMENT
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
        },
    )
    @action(detail=True, methods=["post"])
    def review(self, request, pk=None):
        """
        Approve or reject a participant's payment.
        """

        serializer = LotteryPaymentReviewSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        review_action = serializer.validated_data["action"]

        try:

            if review_action == "approve":

                payment = self.get_object()

                entries = approve_payment(
                    payment_id=payment.id,
                    admin_user=request.user,
                )

                return Response({
                    "message": "Payment approved successfully.",
                    "payment_id": payment.id,
                    "generated_entries": len(entries),
                })

            # REJECT PAYMENT
            with transaction.atomic():
                # Lock campaign first to keep lock ordering
                payment_info = self.get_object()

                LotteryCampaign.objects.select_for_update().get(
                    pk=payment_info.campaign_id
                )

                payment = LotteryPayment.objects.select_for_update().get(
                    pk=pk
                )

                if payment.status != LotteryPayment.Status.PENDING:
                    return Response(
                        {
                            "message": (
                                "Only pending payments "
                                "can be rejected."
                            )
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                payment.status = LotteryPayment.Status.REJECTED
                payment.verified_by = request.user
                payment.verified_at = timezone.now()
                payment.rejection_reason = (
                    serializer.validated_data.get(
                        "rejection_reason", ""
                    )
                )

                payment.save(update_fields=[
                    "status",
                    "verified_by",
                    "verified_at",
                    "rejection_reason",
                ])

                LotteryAuditLog.objects.create(
                    campaign=payment.campaign,
                    performed_by=request.user,
                    action="PAYMENT_REJECTED",
                    description=(
                        f"Payment {payment.id} rejected. "
                        f"Reason: {payment.rejection_reason}"
                    ),
                )

            return Response({
                "message": "Payment rejected successfully.",
                "payment_id": payment.id,
            })

        except LotteryPayment.DoesNotExist:
            return Response(
                {"message": "Payment not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        except LotteryCampaign.DoesNotExist:
            return Response(
                {"message": "Campaign not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        except ValueError as exc:
            return Response(
                {"message": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

# USER LOTTERY ENTRIES
class LotteryEntryViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Display entries belonging to the authenticated user.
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
            "payment",
        ).order_by("-created_at")


# PUBLIC WINNER LIST
class LotteryWinnerViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Display officially published winners.
    """

    serializer_class = LotteryWinnerSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):

        return LotteryWinner.objects.filter(
            campaign__status=LotteryCampaign.Status.COMPLETED,
            identity_verified=True,
        ).select_related(
            "campaign",
            "entry",
        ).order_by("-created_at")
