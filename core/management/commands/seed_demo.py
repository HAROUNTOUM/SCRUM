"""Fill a development database with a believable demo, using the real scan engine."""
import datetime as dt
import random

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from academics.models import Group, Promo, Reader, Room, Section, Session, Slot, StudentProfile, Subject
from academics.services import generate_sessions
from accounts.models import Card, User
from core.models import SiteConfig
from attendance.lifecycle import close_session
from attendance.scanning import process_scan

FIRST = ["Sara", "Omar", "Lina", "Yacine", "Amel", "Karim", "Nadia", "Walid", "Meriem", "Anis", "Ines", "Riad"]
LAST = ["Benali", "Khelifi", "Mansouri", "Haddad", "Bouzid", "Cherif", "Slimani", "Ouali", "Messaoud", "Taleb", "Brahimi", "Amrani"]


class Command(BaseCommand):
    help = "Create demo data (development only)."

    def add_arguments(self, parser):
        parser.add_argument("--password", default="demo-pass-123", help="Password given to every demo account.")

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_demo refuses to run with DJANGO_DEBUG=0.")
        if User.objects.filter(username="admin").exists():
            raise CommandError("Demo data already present (user 'admin' exists).")
        pwd = options["password"]
        rng = random.Random(7)

        User.objects.create_user("admin", password=pwd, role="admin", first_name="Admin", last_name="Établissement", email="demo.admin@estin.dz", is_staff=True, is_superuser=True)
        config = SiteConfig.load()
        config.institution_name = "École supérieure en sciences et technologies de l'informatique et du numérique"
        config.academic_year, config.s1_start = "2026/2027", dt.date(2026, 9, 20)
        config.s2_start, config.year_end = dt.date(2027, 2, 1), dt.date(2027, 7, 15)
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

        today = timezone.localdate()
        generate_sessions(today - dt.timedelta(days=28), today + dt.timedelta(days=7))
        propensity = {s.pk: rng.choice([0.05, 0.1, 0.25, 0.5]) for s in students}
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
        self.stdout.write(self.style.SUCCESS(
            f"Demo prête : comptes admin / prof1..3 / etu1..12 (mot de passe : {pwd}). "
            f"{past.count()} séances passées simulées."
        ))
