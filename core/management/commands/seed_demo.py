"""Fill a development or showcase database with a believable demo, using the real scan engine."""
import datetime as dt
import random

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from academics.models import Group, Promo, Reader, Room, Section, Session, Slot, StudentProfile, Subject
from academics.services import generate_sessions
from accounts.models import Card, User
from core.models import SiteConfig
from attendance.lifecycle import close_session
from attendance.scanning import process_scan
from justifications.services import decide, eligible_absences, submit

FIRST = ["Sara", "Omar", "Lina", "Yacine", "Amel", "Karim", "Nadia", "Walid", "Meriem", "Anis", "Ines", "Riad"]
LAST = ["Benali", "Khelifi", "Mansouri", "Haddad", "Bouzid", "Cherif", "Slimani", "Ouali", "Messaoud", "Taleb", "Brahimi", "Amrani"]


class Command(BaseCommand):
    help = "Create simulated data (development, or a showcase server with DJANGO_DEMO_ACCESS=1)."

    def add_arguments(self, parser):
        parser.add_argument("--password", default="demo-pass-123", help="Password given to every demo account (DEBUG only).")
        parser.add_argument("--if-empty", action="store_true", help="Do nothing when the database already has data.")

    @transaction.atomic
    def handle(self, *args, **options):
        if not (settings.DEBUG or settings.DEMO_ACCESS):
            raise CommandError("seed_demo refuses to run without DJANGO_DEBUG=1 or DJANGO_DEMO_ACCESS=1.")
        if Promo.objects.exists() or User.objects.filter(role__in=("teacher", "student")).exists():
            if options["if_empty"]:
                self.stdout.write("Base déjà remplie : aucune donnée de démonstration ajoutée.")
                return
            raise CommandError("The database already holds data: demo data not added.")
        # On a showcase server the accounts have no password at all: only the demo buttons open them.
        pwd = options["password"] if settings.DEBUG else None
        rng = random.Random(7)

        demo_admin = User.objects.create_user("demo_admin", password=pwd, role="admin", first_name="Amina", last_name="Rahmani", email="demo.admin2@estin.dz")
        if settings.DEBUG and not User.objects.filter(username="admin").exists():
            User.objects.create_user("admin", password=pwd, role="admin", first_name="Admin", last_name="Établissement", email="demo.admin@estin.dz", is_staff=True, is_superuser=True)
        config = SiteConfig.load()
        config.institution_name = "École supérieure en sciences et technologies de l'informatique et du numérique"
        config.academic_year, config.s1_start = "2026/2027", dt.date(2026, 9, 20)
        config.s2_start, config.year_end = dt.date(2027, 2, 1), dt.date(2027, 7, 15)
        config.alert_emails = settings.DEBUG  # simulated addresses: never send real e-mails
        config.save()
        for order, name in enumerate(("1CP", "2CP"), start=1):
            Promo.objects.create(name=name, order=order)
        promo = Promo.objects.create(name="1CS", order=3)
        section = Section.objects.create(promo=promo, name="Section A")
        groups = [Group.objects.create(promo=promo, section=section, name=n) for n in ("G1", "G2")]
        subjects = [Subject.objects.create(code=c, name=n) for c, n in (("ALG", "Algorithmique"), ("BDD", "Bases de données"), ("RES", "Réseaux"))]
        rooms = [Room.objects.create(name=n) for n in ("Salle A1", "Salle B2")]
        readers = [Reader.objects.create(name=f"Lecteur {r.name}", room=r) for r in rooms]
        teachers = []
        for i, (fn, ln) in enumerate((("Samir", "Belkacem"), ("Hania", "Djebbar"), ("Mourad", "Zerrouki"))):
            t = User.objects.create_user(f"prof{i + 1}", password=pwd, role="teacher", first_name=fn, last_name=ln, email=f"demo.prof{i + 1}@estin.dz")
            Card.objects.create(uid=f"T{i + 1:04d}", user=t)
            teachers.append(t)

        students = []
        for i in range(12):
            u = User.objects.create_user(f"etu{i + 1}", password=pwd, role="student", first_name=FIRST[i], last_name=LAST[i], email=f"demo.etu{i + 1}@estin.dz")
            StudentProfile.objects.create(user=u, group=groups[i % 2], matricule=f"2024{i + 1:04d}")
            Card.objects.create(uid=f"S{i + 1:04d}", user=u)
            students.append(u)

        monday_slots = [(0, dt.time(8), dt.time(10)), (2, dt.time(10), dt.time(12)), (3, dt.time(14), dt.time(16))]
        for gi, g in enumerate(groups):
            for si, (wd, start, end) in enumerate(monday_slots):
                Slot.objects.create(group=g, subject=subjects[si], teacher=teachers[si], room=rooms[gi], weekday=wd, start_time=start, end_time=end)

        # The demo teacher has a class every working day, so "Mes séances" is rarely empty.
        for wd in (6, 1, 2, 3):
            Slot.objects.create(group=groups[0], subject=subjects[0], teacher=teachers[0], room=rooms[0], weekday=wd, start_time=dt.time(8), end_time=dt.time(10))

        today = timezone.localdate()
        generate_sessions(today - dt.timedelta(days=28), today + dt.timedelta(days=60))
        propensity = {s.pk: rng.choice([0.05, 0.1, 0.25, 0.5]) for s in students}
        propensity[students[0].pk] = 0.4  # the demo student has absences to show
        past = Session.objects.filter(date__lt=today).select_related("slot").order_by("date", "start_time")
        for session in past:
            reader = next(r for r in readers if r.room_id == session.slot.room_id)
            opened = session.start_dt - dt.timedelta(minutes=3)
            teacher_uid = Card.objects.get(user=session.slot.teacher).uid
            process_scan(reader.token, teacher_uid, now=opened)
            for s in User.objects.filter(student__group=session.slot.group):
                if rng.random() > propensity[s.pk]:
                    late = dt.timedelta(minutes=rng.choice([1, 2, 3, 20]))
                    process_scan(reader.token, Card.objects.get(user=s).uid, now=session.start_dt + late)
            close_session(session, now=session.end_dt)
        self._add_justifications(students, demo_admin)
        access = f"mot de passe : {pwd}" if pwd else "sans mot de passe, via les boutons de démonstration"
        self.stdout.write(self.style.SUCCESS(
            f"Demo prête : comptes demo_admin / prof1..3 / etu1..12 ({access}). "
            f"{past.count()} séances passées simulées."
        ))

    def _add_justifications(self, students, admin) -> None:
        """One request per outcome; the demo student's stays pending."""
        outcomes = iter((None, True, False))
        for student in students:
            absence = eligible_absences(student).order_by("-session__date").first()
            if absence is None:
                continue
            try:
                accept = next(outcomes)
            except StopIteration:
                return
            request = submit(student, [absence.pk], "Rendez-vous médical (donnée simulée).")
            if accept is not None:
                decide(request, admin, accept, "" if accept else "Merci de joindre un certificat médical.")
