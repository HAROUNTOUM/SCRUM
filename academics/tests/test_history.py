import datetime as dt

from django.core.exceptions import ValidationError
from django.db.models import ProtectedError
from django.test import TestCase

from academics.models import Group, Session, Slot
from academics.services import generate_sessions
from attendance.lifecycle import close_session
from attendance.scanning import process_scan
from attendance.stats import student_stats
from core.testing import MONDAY, at, make_user, make_world, make_group


class SlotHistoryTests(TestCase):
    def setUp(self):
        self.w = make_world(n_students=1)

    def close_the_session(self):
        process_scan(self.w.reader.token, "T0001", now=at(8))
        close_session(self.w.session, now=at(10))

    def test_slot_with_history_cannot_be_edited(self):
        self.close_the_session()
        slot = Slot.objects.get(pk=self.w.slot.pk)
        slot.teacher = make_user("prof2", "teacher")
        with self.assertRaises(ValidationError):
            slot.save()
        slot.refresh_from_db()
        self.assertEqual(slot.teacher_id, self.w.teacher.pk)

    def test_unchanged_slot_with_history_can_still_be_saved(self):
        self.close_the_session()
        slot = Slot.objects.get(pk=self.w.slot.pk)
        slot.save()  # no change in locked fields

    def test_editing_a_slot_with_only_scheduled_sessions_regenerates_cleanly(self):
        generate_sessions(MONDAY, MONDAY + dt.timedelta(days=14))
        self.assertEqual(Session.objects.count(), 3)
        slot = Slot.objects.get(pk=self.w.slot.pk)
        slot.start_time, slot.end_time = dt.time(11), dt.time(13)
        slot.save()
        self.assertEqual(Session.objects.count(), 0)  # old, never-opened ones are dropped
        generate_sessions(MONDAY, MONDAY + dt.timedelta(days=14))
        self.assertEqual(set(Session.objects.values_list("start_time", flat=True)), {dt.time(11)})
        self.assertEqual(Session.objects.count(), 3)  # no doubled sessions

    def test_makeup_sessions_survive_slot_edit(self):
        Session.objects.update(is_makeup=True)
        slot = Slot.objects.get(pk=self.w.slot.pk)
        slot.start_time, slot.end_time = dt.time(11), dt.time(13)
        slot.save()
        self.assertEqual(Session.objects.count(), 1)

    def test_slot_must_end_after_it_starts(self):
        slot = Slot(group=self.w.group, subject=self.w.subject, teacher=self.w.teacher, room=self.w.room,
                    weekday=1, start_time=dt.time(23), end_time=dt.time(1))
        with self.assertRaises(ValidationError):
            slot.save()

    def test_history_cannot_be_deleted_by_cascade(self):
        with self.assertRaises(ProtectedError):
            self.w.slot.delete()
        with self.assertRaises(ProtectedError):
            Group.objects.get(pk=self.w.group.pk).delete()


class StatsAfterGroupChangeTests(TestCase):
    def test_held_follows_the_students_own_rows(self):
        w = make_world(n_students=1)
        process_scan(w.reader.token, "T0001", now=at(8))
        close_session(w.session, now=at(10))
        student = w.students[0]
        student.student.group = make_group("G2")
        student.student.save()
        (row,) = student_stats(student)
        self.assertEqual((row.held, row.unjustified), (1, 1))
