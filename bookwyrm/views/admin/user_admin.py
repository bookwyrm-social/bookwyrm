"""manage user"""

from django.contrib.auth.models import Permission
from django.contrib.auth.decorators import login_required, permission_required
from django.contrib.auth.models import Group
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.utils.decorators import method_decorator
from django.views import View

from bookwyrm import forms, models
from bookwyrm.models.report import USER_PERMS
from bookwyrm.settings import PAGE_LENGTH


@method_decorator(login_required, name="dispatch")
@method_decorator(
    permission_required("bookwyrm.moderate_user", raise_exception=True),
    name="dispatch",
)
class UserAdminList(View):
    """admin view of users on this server"""

    def get(self, request, status="local"):
        """list of users"""
        filters = {}
        exclusions = {}
        if server := request.GET.get("server"):
            server = models.FederatedServer.objects.filter(server_name=server).first()
            filters["federated_server"] = server
            filters["federated_server__isnull"] = False

        if username := request.GET.get("username"):
            filters["username__icontains"] = username

        if email := request.GET.get("email"):
            filters["email__endswith"] = email

        filters["local"] = status in ["local", "deleted"]
        if status == "deleted":
            filters["deactivation_reason__icontains"] = "deletion"
        else:
            exclusions["deactivation_reason__icontains"] = "deletion"

        users = models.User.objects.filter(**filters).exclude(**exclusions)

        sort = request.GET.get("sort", "-created_date")
        sort_fields = [
            "created_date",
            "last_active_date",
            "username",
            "federated_server__server_name",
            "is_active",
        ]

        if sort in sort_fields + ["-{:s}".format(f) for f in sort_fields]:
            users = users.order_by(sort)

        paginated = Paginator(users, PAGE_LENGTH)
        page = paginated.get_page(request.GET.get("page"))
        data = {
            "users": page,
            "page_range": paginated.get_elided_page_range(
                page.number, on_each_side=2, on_ends=1
            ),
            "sort": sort,
            "server": server,
            "status": status,
        }
        return TemplateResponse(request, "settings/users/user_admin.html", data)


@method_decorator(login_required, name="dispatch")
@method_decorator(
    permission_required("bookwyrm.moderate_user", raise_exception=True),
    name="dispatch",
)
class UserAdmin(View):
    """moderate an individual user"""

    def get(self, request, user_id, report_id=None):
        """user view"""
        user = get_object_or_404(models.User, id=user_id)
        data = {"user": user, "group_form": forms.UserGroupForm()}
        return TemplateResponse(request, "settings/users/user.html", data)

    def post(self, request, user_id, report_id=None):
        """update user group"""
        user = get_object_or_404(models.User, id=user_id)

        if request.POST.get("groups") == "":
            user.groups.set([])
            form = forms.UserGroupForm(instance=user)
        else:
            form = forms.UserGroupForm(request.POST, instance=user)
            if form.is_valid():
                form.save(request)

        if report_id:
            models.Report.record_action(report_id, USER_PERMS, request.user)

        data = {"user": user, "group_form": form}
        return TemplateResponse(request, "settings/users/user.html", data)


@method_decorator(login_required, name="dispatch")
@method_decorator(
    permission_required("bookwyrm.moderate_user", raise_exception=True),
    name="dispatch",
)
class ActivateUserAdmin(View):
    """activate a user manually"""

    def post(self, request, user_id):
        """activate user"""
        user = get_object_or_404(models.User, id=user_id)
        user.reactivate()
        return redirect("settings-user", user.id)


@method_decorator(login_required, name="dispatch")
@method_decorator(
    permission_required("bookwyrm.moderate_user", raise_exception=True),
    name="dispatch",
)
class Remove2FAAdmin(View):
    """Manually remove a user's two factor authentication"""

    def post(self, request, user_id):
        """activate user"""
        user = get_object_or_404(models.User, id=user_id, local=True)
        user.two_factor_auth = False
        user.save(update_fields=["two_factor_auth"], broadcast=False)
        return redirect("settings-user", user.id)


@method_decorator(login_required, name="dispatch")
@method_decorator(
    permission_required("bookwyrm.moderate_user", raise_exception=True),
    name="dispatch",
)
class ForcePasswordResetAdmin(View):
    """Require a group of users to reset their passwords"""

    def get(self, request):
        """user view"""
        group = request.GET.get("group")
        data = {"groups": Group.objects.all(), "group": group}

        user_queryset = models.User.objects.filter(local=True, is_deleted=False)
        if group == "all":
            data["count"] = user_queryset.count()
        elif group == "user":
            data["count"] = user_queryset.filter(groups__isnull=True).count()
        elif group:
            data["count"] = user_queryset.filter(groups__name=group).count()

        return TemplateResponse(
            request, "settings/users/force_password_reset.html", data
        )

    def post(self, request):
        """force password reset and log out groups of users"""
        group = request.POST.get("group")
        user_queryset = models.User.objects.filter(local=True, is_deleted=False)
        if group == "user":
            user_queryset = user_queryset.filter(groups__isnull=True)
        elif group != "all":
            user_queryset = user_queryset.filter(groups__name=group)

        user_queryset.update(force_password_reset=True)

        data = {
            "groups": Group.objects.all(),
            "force_count": user_queryset.count(),
            "submitted": True,
        }
        return TemplateResponse(
            request, "settings/users/force_password_reset.html", data
        )


@method_decorator(login_required, name="dispatch")
@method_decorator(
    permission_required("bookwyrm.moderate_user", raise_exception=True),
    name="dispatch",
)
class SetMergePermission(View):
    """allow or disallow merge permissions for a user"""

    def post(self, request, user_id):
        """set or unset merge permission"""
        user = get_object_or_404(models.User, id=user_id)
        perm = Permission.objects.get(codename="manage_data")
        if user.has_perm("bookwyrm.manage_data"):
            user.user_permissions.remove(perm)
        else:
            user.user_permissions.add(perm)
        return redirect("settings-user", user.id)
