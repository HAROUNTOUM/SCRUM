"""Session generation from the weekly timetable."""
from __future__ import annotations

import datetime as dt

from .models import Session, Slot


def generate_sessions(date_from: dt.date, date_to: dt.date, slots=None) -> int:
    """Create the missing sessions for every slot between two dates (inclusive).

    Idempotent: existing sessions (any status) are never touched or duplicated.
    Returns the number of sessions created.
    """
    if date_to < date_from:
        raise ValueError("date_to must not be before date_from")
    slots = list(slots if slots is not None else Slot.objects.all())
    created = 0
    day = date_from
    while day <= date_to:
        for slot in slots:
            if slot.weekday != day.weekday():
                continue
            _, was_created = Session.objects.get_or_create(
                slot=slot, date=day, start_time=slot.start_time,
                defaults={"end_time": slot.end_time},
            )
            created += int(was_created)
        day += dt.timedelta(days=1)
    return created
