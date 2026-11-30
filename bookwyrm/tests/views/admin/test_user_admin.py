"""test for app action functionality"""

from unittest.mock import patch

from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.template.response import TemplateResponse
from django.test import TestCase
from django.test.client import RequestFactory

from bookwyrm import models, views
from bookwyrm.models.report import USER_PERMS
from bookwyrm.management.commands import initdb
from bookwyrm.tests.validate_html import validate_html


class UserAdminViews(TestCase):
    """every response to a get request, html or json"""

    @classmethod
    def setUpTestData(cls):
        """we need basic test data and mocks"""
        initdb.init_groups()
        initdb.init_permissions()
        moderator = Group.objects.get(name="moderator")
        editor = Group.objects.get(name="editor")
        cls.local_user = models.User.objects.create_user(
            "mouse@local.com",
            "mouse@mouse.mouse",
            "password",
            local=True,
            localname="mouse",
        )
        cls.user_user = models.User.objects.create_user(
            "user@local.com",
            "user@user.user",
            "password",
            local=True,
            localname="user",
        )
        cls.user_editor = models.User.objects.create_user(
            "editor@local.com",
            "editor@editor.editor",
            "password",
            local=True,
            localname="editor",
        )
        cls.user_editor_2 = models.User.objects.create_user(
            "editor_2@local.com",
            "editor_2@editor_2.editor_2",
            "password",
            local=True,
            localname="editor_2",
        )
        cls.local_user.groups.set([moderator])
        cls.user_editor.groups.set([editor])
        cls.user_editor_2.groups.set([editor])

    def setUp(self):
        """individual test setup"""
        self.factory = RequestFactory()

    def test_user_admin_list_page(self):
        """there are so many views, this just makes sure it LOADS"""
        view = views.UserAdminList.as_view()
        request = self.factory.get("")
        request.user = self.local_user

        result = view(request)
        self.assertIsInstance(result, TemplateResponse)
        validate_html(result.render())
        self.assertEqual(result.status_code, 200)

    def test_user_admin_page(self):
        """there are so many views, this just makes sure it LOADS"""
        view = views.UserAdmin.as_view()
        request = self.factory.get("")
        request.user = self.local_user

        result = view(request, self.local_user.id)

        self.assertIsInstance(result, TemplateResponse)
        validate_html(result.render())
        self.assertEqual(result.status_code, 200)

    @patch("bookwyrm.suggested_users.rerank_suggestions_task.delay")
    @patch("bookwyrm.activitystreams.populate_stream_task.delay")
    @patch("bookwyrm.suggested_users.remove_user_task.delay")
    def test_user_admin_page_post(self, *_):
        """set the user's group"""
        group = Group.objects.get(name="editor")
        self.assertEqual(
            list(self.local_user.groups.values_list("name", flat=True)), ["moderator"]
        )

        view = views.UserAdmin.as_view()
        request = self.factory.post("", {"groups": [group.id]})
        request.user = self.local_user

        with patch("bookwyrm.models.activitypub_mixin.broadcast_task.apply_async"):
            result = view(request, self.local_user.id)

        self.assertIsInstance(result, TemplateResponse)
        validate_html(result.render())

        self.assertEqual(
            list(self.local_user.groups.values_list("name", flat=True)), ["editor"]
        )

    def test_user_admin_remove_2fa(self):
        """ Admin can remove 2FA for a user"""
        self.user_user.two_factor_auth = True
        self.user_user.save(broadcast=False)

        view = views.Remove2FAAdmin.as_view()
        request = self.factory.post("")
        request.user = self.local_user
        view(request, self.user_user.id)

        self.user_user.refresh_from_db()
        self.assertFalse(self.user_user.two_factor_auth)

    def test_user_admin_remove_2fa_permission_denied(self):
        """ Admin can remove 2FA for a user"""
        self.user_user.two_factor_auth = True
        self.user_user.save(broadcast=False)

        view = views.Remove2FAAdmin.as_view()
        request = self.factory.post("")
        request.user = self.user_editor
        with self.assertRaises(PermissionDenied):
            view(request, self.user_user.id)

        self.user_user.refresh_from_db()
        self.assertTrue(self.user_user.two_factor_auth)

    @patch("bookwyrm.suggested_users.rerank_suggestions_task.delay")
    @patch("bookwyrm.activitystreams.populate_stream_task.delay")
    @patch("bookwyrm.suggested_users.remove_user_task.delay")
    def test_user_admin_page_post_with_report(self, *_):
        """set the user's group"""
        group = Group.objects.get(name="editor")
        self.assertEqual(
            list(self.local_user.groups.values_list("name", flat=True)), ["moderator"]
        )

        report = models.Report.objects.create(
            reported_user=self.local_user, user=self.local_user
        )

        view = views.UserAdmin.as_view()
        request = self.factory.post("", {"groups": [group.id]})
        request.user = self.local_user

        with patch("bookwyrm.models.activitypub_mixin.broadcast_task.apply_async"):
            result = view(request, self.local_user.id, report.id)

        self.assertIsInstance(result, TemplateResponse)
        validate_html(result.render())

        self.assertEqual(
            list(self.local_user.groups.values_list("name", flat=True)), ["editor"]
        )
        # make sure a report action was created
        self.assertTrue(
            models.ReportAction.objects.filter(
                report=report, action_type=USER_PERMS
            ).exists()
        )

    def test_force_password_reset_page(self):
        """Force password resets from admin panel"""
        view = views.ForcePasswordResetAdmin.as_view()
        request = self.factory.get("")
        request.user = self.local_user

        result = view(request)
        validate_html(result.render())

    def test_force_password_reset_page_confirm(self):
        """Confirm selection for force password reset page"""
        view = views.ForcePasswordResetAdmin.as_view()
        request = self.factory.get("", {"group": "all"})
        request.user = self.local_user

        result = view(request)
        validate_html(result.render())
        self.assertEqual(result.context_data["count"], 4)

        request = self.factory.get("", {"group": "moderator"})
        request.user = self.local_user
        result = view(request)
        validate_html(result.render())
        self.assertEqual(result.context_data["count"], 1)

        request = self.factory.get("", {"group": "editor"})
        request.user = self.local_user
        result = view(request)
        validate_html(result.render())
        self.assertEqual(result.context_data["count"], 2)

        request = self.factory.get("", {"group": "user"})
        request.user = self.local_user
        result = view(request)
        validate_html(result.render())
        self.assertEqual(result.context_data["count"], 1)

    def test_force_password_reset_page_post(self):
        """Force reset for users"""
        view = views.ForcePasswordResetAdmin.as_view()
        request = self.factory.post("", {"group": "editor"})
        request.user = self.local_user

        result = view(request)
        validate_html(result.render())

        self.assertEqual(result.context_data["force_count"], 2)

        self.user_editor.refresh_from_db()
        self.assertTrue(self.user_editor.force_password_reset)

        self.user_editor_2.refresh_from_db()
        self.assertTrue(self.user_editor_2.force_password_reset)

        self.user_user.refresh_from_db()
        self.assertFalse(self.user_user.force_password_reset)

        self.local_user.refresh_from_db()
        self.assertFalse(self.local_user.force_password_reset)
