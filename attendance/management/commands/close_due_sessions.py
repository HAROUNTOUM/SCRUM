from django.core.management.base import BaseCommand

from attendance.lifecycle import close_due_sessions


class Command(BaseCommand):
    help = "Close open sessions past their end and mark never-opened ones as missed (run every few minutes via cron)."

    def handle(self, *args, **options):
        closed, missed = close_due_sessions()
        self.stdout.write(f"{closed} séance(s) clôturée(s), {missed} non tenue(s).")
