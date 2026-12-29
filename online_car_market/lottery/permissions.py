from rest_framework.permissions import BasePermission


class IsLotteryAdmin(BasePermission):
    """
    Allows admin and super_admin users.
    """
    def has_permission(self, request, view):
        user = request.user

        return (
            user
            and user.is_authenticated
            and (
                user.is_superuser
                or user.role in ["admin", "super_admin"]
            )
        )

class IsSuperAdmin(BasePermission):
    """
    Allows only super_admin or Django superuser.
    """

    def has_permission(self, request, view):

        user = request.user

        return (
            user
            and user.is_authenticated
            and (
                user.is_superuser
                or user.role == "super_admin"
            )
        )
