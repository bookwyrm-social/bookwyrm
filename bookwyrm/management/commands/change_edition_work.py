"""Move an edition to a new or existing work"""

from django.core.management.base import BaseCommand
from django.db import transaction
from django.shortcuts import get_object_or_404

from bookwyrm.models import Edition, Work


@transaction.atomic
def change_edition_work(edition_id, work_id=None):
    """Change work on edition"""
    edition = get_object_or_404(Edition, id=edition_id)
    if work_id:
        work = get_object_or_404(Work, id=work_id)
    else:
        work = Work.objects.create(
            title=edition.title,
            description=edition.description,
        )
        work.authors.set(edition.authors.all())

    edition.parent_work = work
    edition.save(update_fields=["parent_work"], broadcast=False)


class Command(BaseCommand):
    """Run process according to flags"""

    help = "Amend faulty series data created due to bugs"

    def add_arguments(self, parser):
        parser.add_argument(
            "--edition-id",
            action="store_true",
            help="ID for the edition you want to modify",
        )

        parser.add_argument(
            "--work",
            action="store_true",
            help="ID for an existing work to assign to the editio",
        )

        parser.add_argument(
            "--new-work",
            action="store_true",
            help="Create a new work for this edition",
        )

    def handle(self, *args, **options):
        """run process according to flag"""

        if not options["edition-id"] or not isinstance(options["edition-id"], int):
            raise Exception("You must provide a valid edition id")
        elif options["work"] and options["new-work"]:
            raise Exception("Cannot use both a work id and new-work flag")
        elif not options["work"] and not options["new-work"]:
            raise Exception("Must specify work id or use the flag --new-work")

        change_edition_work(options["edition-id"], work=options["work"])
