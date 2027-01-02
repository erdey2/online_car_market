from rest_framework import serializers
from django.utils import timezone
from ..models import LotteryCampaign, LotteryPayment, LotteryEntry, LotteryWinner
from online_car_market.inventory.api.serializers import CarDetailSerializer


class LotteryCampaignListSerializer(serializers.ModelSerializer):

    car_details = CarDetailSerializer(source="car", read_only=True)
    car_image = serializers.SerializerMethodField()

    class Meta:
        model = LotteryCampaign

        fields = [
            "id",
            "title",
            "description",
            "car",
            "car_details",
            "car_image",
            "entry_price",
            "max_entries",
            "start_date",
            "end_date",
            "status",
            "terms_conditions",
            "created_at",
        ]

        read_only_fields = fields

    def get_car_image(self, obj):
        car_image = obj.car.images.first()

        if car_image and car_image.image:
            return car_image.image.build_url(secure=True)

        return None

class LotteryCampaignCreateSerializer(serializers.ModelSerializer):

    class Meta:
        model = LotteryCampaign

        fields = [
            "id",
            "title",
            "description",
            "car",
            "entry_price",
            "max_entries",
            "start_date",
            "end_date",
            "terms_conditions",
            "permit_reference",
        ]

        read_only_fields = ["id"]

    def validate_entry_price(self, value):

        if value <= 0:
            raise serializers.ValidationError(
                "Entry price must be greater than zero."
            )

        return value

    def validate_max_entries(self, value):

        if value <= 0:
            raise serializers.ValidationError(
                "Maximum entries must be greater than zero."
            )

        return value

    def validate(self, attrs):

        start_date = attrs.get("start_date")
        end_date = attrs.get("end_date")

        if start_date and end_date:

            if start_date >= end_date:
                raise serializers.ValidationError({
                    "end_date": (
                        "End date must be after start date."
                    )
                })

        if start_date and start_date <= timezone.now():

            raise serializers.ValidationError({
                "start_date": (
                    "Start date must be in the future."
                )
            })

        return attrs

    def create(self, validated_data):

        request = self.context["request"]

        return LotteryCampaign.objects.create(
            created_by=request.user,
            status=LotteryCampaign.Status.DRAFT,
            **validated_data,
        )

class LotteryPaymentCreateSerializer(serializers.ModelSerializer):

    receipt_image = serializers.ImageField(
        required=True,
        allow_null=False,
    )

    class Meta:
        model = LotteryPayment

        fields = [
            "id",
            "campaign",
            "amount",
            "payment_method",
            "transaction_reference",
            "receipt_image",
            "created_at",
        ]

        read_only_fields = [
            "id",
            "created_at",
        ]

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError(
                "Payment amount must be greater than zero."
            )
        return value

    def validate_campaign(self, campaign):
        now = timezone.now()

        if campaign.status != LotteryCampaign.Status.OPEN:
            raise serializers.ValidationError(
                "This campaign is not currently open."
            )

        if now < campaign.start_date:
            raise serializers.ValidationError(
                "This campaign has not started yet."
            )

        if now >= campaign.end_date:
            raise serializers.ValidationError(
                "The campaign deadline has passed."
            )

        if campaign.entry_price <= 0:
            raise serializers.ValidationError(
                "The campaign has an invalid entry price."
            )

        eligible_entries = LotteryEntry.objects.filter(
            campaign=campaign,
            status=LotteryEntry.Status.ACTIVE,
            payment__status=LotteryPayment.Status.APPROVED,
        ).count()

        if eligible_entries >= campaign.max_entries:
            raise serializers.ValidationError(
                "This campaign has reached its maximum entry capacity."
            )

        return campaign

    def validate(self, attrs):
        campaign = attrs.get("campaign")
        amount = attrs.get("amount")

        if campaign and amount is not None:
            if campaign.entry_price <= 0:
                raise serializers.ValidationError({
                    "campaign": "Invalid campaign entry price."
                })

            if amount % campaign.entry_price != 0:
                raise serializers.ValidationError({
                    "amount": (
                        "Payment amount must be a multiple "
                        "of the campaign entry price."
                    )
                })

        return attrs

    def create(self, validated_data):
        request = self.context["request"]

        return LotteryPayment.objects.create(
            user=request.user,
            status=LotteryPayment.Status.PENDING,
            **validated_data,
        )

# PAYMENT LIST AND DETAIL
class LotteryPaymentListSerializer(serializers.ModelSerializer):

    campaign_title = serializers.CharField(
        source="campaign.title",
        read_only=True,
    )

    receipt_image = serializers.SerializerMethodField()

    class Meta:
        model = LotteryPayment

        fields = [
            "id",
            "campaign",
            "campaign_title",
            "amount",
            "payment_method",
            "transaction_reference",
            "receipt_image",
            "status",
            "verified_at",
            "rejection_reason",
            "created_at",
        ]

        read_only_fields = fields

    def get_receipt_image(self, obj):

        if not obj.receipt_image:
            return None

        return obj.receipt_image.build_url(secure=True)

# ADMIN PAYMENT REVIEW
class LotteryPaymentReviewSerializer(serializers.Serializer):

    action = serializers.ChoiceField(
        choices=["approve", "reject"]
    )

    rejection_reason = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=2000,
    )

    def validate(self, attrs):

        if attrs["action"] == "reject":

            reason = attrs.get("rejection_reason", "").strip()

            if not reason:
                raise serializers.ValidationError({
                    "rejection_reason": (
                        "A rejection reason is required."
                    )
                })

            attrs["rejection_reason"] = reason

        return attrs

# LOTTERY ENTRIES
class LotteryEntrySerializer(serializers.ModelSerializer):

    campaign_title = serializers.CharField(
        source="campaign.title",
        read_only=True,
    )

    class Meta:
        model = LotteryEntry

        fields = [
            "id",
            "ticket_number",
            "campaign",
            "campaign_title",
            "payment",
            "status",
            "created_at",
        ]

        read_only_fields = fields

# LOTTERY WINNERS
class LotteryWinnerSerializer(serializers.ModelSerializer):

    campaign_title = serializers.CharField(
        source="campaign.title",
        read_only=True,
    )

    ticket_number = serializers.CharField(
        source="entry.ticket_number",
        read_only=True,
    )

    class Meta:
        model = LotteryWinner

        fields = [
            "id",
            "campaign",
            "campaign_title",
            "ticket_number",
            "created_at",
            "prize_delivered",
            "delivery_date",
        ]

        read_only_fields = fields
