"""test creating emails"""

from unittest.mock import patch

from django.contrib.auth.models import Group
from django.test import TestCase
from django.test.client import RequestFactory
from django.utils import translation

from bookwyrm import emailing, models
from bookwyrm.management.commands import initdb


@patch("bookwyrm.emailing.send_email.delay")
class Emailing(TestCase):
    """every response to a get request, html or json"""

    @classmethod
    def setUpTestData(cls):
        """we need basic test data and mocks"""
        with (
            patch("bookwyrm.suggested_users.rerank_suggestions_task.delay"),
            patch("bookwyrm.activitystreams.populate_stream_task.delay"),
            patch("bookwyrm.lists_stream.populate_lists_task.delay"),
        ):
            cls.local_user = models.User.objects.create_user(
                "mouse@local.com",
                "mouse@mouse.mouse",
                "password",
                local=True,
                localname="mouse",
            )

            cls.rat = models.User.objects.create_user(
                "rat@local.com",
                "rat@mouse.mouse",
                "password",
                local=True,
                localname="rat",
            )

            cls.admin = models.User.objects.create_user(
                "admin@local.com",
                "admin@mouse.mouse",
                "password",
                local=True,
                localname="admin",
            )

            cls.admin_de = models.User.objects.create_user(
                "admin_de@local.com",
                "admin_de@mouse.mouse",
                "password",
                local=True,
                localname="admin_de",
                preferred_language="de-de",
            )

        initdb.init_groups()
        group = Group.objects.get(name="admin")
        cls.admin.groups.set([group])
        cls.admin_de.groups.set([group])

    def setUp(self):
        """other test data"""
        self.factory = RequestFactory()

    def test_report_email(self, email_mock):
        """check if report emails are in the right language"""
        report = models.Report.objects.create(
            user=self.local_user, reported_user=self.rat
        )

        with translation.override("es-es"):
            emailing.moderation_report_email(report)

        self.assertEqual(email_mock.call_count, 2)

        mock_reports = email_mock.call_args_list

        for mock_report in mock_reports:
            recipient = mock_report.args[0]
            subject = mock_report.args[1]

            if recipient == "admin_de@mouse.mouse":
                self.assertEqual(subject, "Neuer Bericht für BookWyrm")
                self.assertEqual(len(mock_report.args), 4)
            elif recipient == "admin@mouse.mouse":
                self.assertEqual(subject, "New report for BookWyrm")
                self.assertEqual(len(mock_report.args), 4)
            else:
                self.fail()

    def test_invite_email(self, email_mock):
        """load the invite email"""
        invite_request = models.InviteRequest.objects.create(
            email="test@email.com",
            invite=models.SiteInvite.objects.create(user=self.local_user),
        )

        emailing.invite_email(invite_request)

        self.assertEqual(email_mock.call_count, 1)
        args = email_mock.call_args[0]
        self.assertEqual(args[0], "test@email.com")
        self.assertEqual(args[1], "You're invited to join BookWyrm!")
        self.assertEqual(len(args), 4)

    def test_password_reset_email(self, _):
        """load the password reset email"""
        reset = models.PasswordReset.objects.create(user=self.local_user)

        with patch("bookwyrm.emailing.send_email") as email_mock:
            emailing.password_reset_email(reset)

        self.assertEqual(email_mock.call_count, 1)
        args = email_mock.call_args[0]
        self.assertEqual(args[0], "mouse@mouse.mouse")
        self.assertEqual(args[1], "Reset your BookWyrm password")
        self.assertEqual(len(args), 4)
