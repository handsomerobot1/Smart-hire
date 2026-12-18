from django.core.management.base import BaseCommand, CommandError

from portal.nlp import train


class Command(BaseCommand):
    help = "Train the resume field classifier (synthetic practice data, or your own CSV)."

    def add_arguments(self, parser):
        parser.add_argument("--data", help="CSV of labelled resumes. Omit to use synthetic data.")
        parser.add_argument("--text-column", default="Resume_str")
        parser.add_argument("--label-column", default="Category")
        parser.add_argument("--per-field", type=int, default=150,
                            help="Synthetic resumes per field (default 150).")

    def handle(self, *args, **options):
        try:
            train.run(options["data"], options["text_column"], options["label_column"],
                      options["per_field"], out=self.stdout.write)
        except (OSError, ValueError, ImportError) as error:
            raise CommandError(str(error))
