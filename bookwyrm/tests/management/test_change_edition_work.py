"""test the series upgrade command works"""

from django.test import TestCase

from bookwyrm import models
from bookwyrm.management.commands.change_edition_work import change_edition_work


class ChangeEditionWork(TestCase):
    """ "test upgrade series"""

    @classmethod
    def setUpTestData(cls):
        # create a bunch of authors
        cls.author_one = models.Author.objects.create(name="Alice Alicedottir")
        cls.author_two = models.Author.objects.create(name="Bob Bobson")

        # create a bunch of works
        cls.work_one = models.Work.objects.create(title="First test book")
        cls.work_two = models.Work.objects.create(title="Another tome")

        # create a bunch of editions
        cls.edition = models.Edition.objects.create(
            title="First test book", parent_work=cls.work_one, series="First series"
        )
        cls.edition.authors.set([cls.author_one, cls.author_two])

    def test_change_edition_work_no_work(self):
        """ "test upgrade series command"""
        change_edition_work(self.edition.id)

        self.edition.refresh_from_db()
        work = self.edition.parent_work

        self.assertEqual(self.edition.title, work.title)
        self.assertTrue(self.author_one in work.authors.all())
        self.assertTrue(self.author_two in work.authors.all())
        self.assertNotIn(work.id, [self.work_one.id, self.work_two.id])

    def test_change_edition_work_with_work(self):
        """ "test upgrade series command"""
        change_edition_work(self.edition.id, work_id=self.work_two.id)
        self.edition.refresh_from_db()
        self.assertEqual(self.edition.parent_work, self.work_two)
