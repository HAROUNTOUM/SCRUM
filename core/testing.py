"""Factories shared by the test suites (and the demo seed command)."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from django.utils import timezone

from academics.models import Group, Promo, Reader, Room, Session, Slot, StudentProfile, Subject
from accounts.models import Card, User

MONDAY = dt.date(2026, 3, 2)


def at(hour: int, minute: int = 0, day: dt.date = MONDAY) -> dt.datetime:
    return timezone.make_aware(dt.datetime.combine(day, dt.time(hour, minute)))


def make_group(name: str, promo: str = "L3") -> Group:
    return Group.objects.create(promo=Promo.objects.get_or_create(name=promo)[0], name=name)


def make_user(username: str, role: str, **extra) -> User:
    return User.objects.create_user(
        username=username, password="pass-12345-xyz", role=role,
        first_name=extra.pop("first_name", username.title()), last_name=extra.pop("last_name", "Test"),
        email=extra.pop("email", f"{username}@estin.dz"), **extra,
    )


def make_student(username: str, group: Group, uid: str | None = None) -> User:
    user = make_user(username, User.Role.STUDENT)
    StudentProfile.objects.create(user=user, group=group, matricule=f"M-{username}")
    if uid:
        Card.objects.create(uid=uid, user=user)
    return user


@dataclass
class World:
    group: Group
    subject: Subject
    room: Room
    reader: Reader
    teacher: User
    slot: Slot
    session: Session
    students: list[User] = field(default_factory=list)
    admin: User | None = None


def make_world(n_students: int = 3, start: dt.time = dt.time(8), end: dt.time = dt.time(10)) -> World:
    group = make_group("G1")
    subject = Subject.objects.create(code="MATH", name="Mathématiques")
    room = Room.objects.create(name="A1")
    reader = Reader.objects.create(name="Lecteur A1", room=room)
    teacher = make_user("prof", User.Role.TEACHER)
    Card.objects.create(uid="T0001", user=teacher)
    admin = make_user("boss", User.Role.ADMIN)
    slot = Slot.objects.create(
        group=group, subject=subject, teacher=teacher, room=room,
        weekday=MONDAY.weekday(), start_time=start, end_time=end,
    )
    session = Session.objects.create(slot=slot, date=MONDAY, start_time=start, end_time=end)
    students = [make_student(f"s{i}", group, uid=f"S000{i}") for i in range(1, n_students + 1)]
    return World(group, subject, room, reader, teacher, slot, session, students, admin)
