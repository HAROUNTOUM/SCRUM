"""Declarative description of every manageable entity: one entry = one list/create/edit screen."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from django.db.models import Q, QuerySet

from academics.models import Group, Promo, Reader, Room, Section, Slot, Subject
from accounts.models import User

from . import forms as f
from . import people


@dataclass(frozen=True)
class Cell:
    text: str
    tone: str = ""  # chip colour: ok / bad / info / off


@dataclass(frozen=True)
class ListFilter:
    param: str
    label: str
    choices: Callable[[], list[tuple[str, str]]]
    lookup: str


@dataclass(frozen=True)
class Entity:
    slug: str
    label: str            # singular, e.g. "un étudiant"
    plural: str           # page title
    group: str            # section on the index page
    queryset: Callable[[], QuerySet]
    form: type
    columns: list[tuple[str, Callable[[object], object]]]
    search: list[str] = field(default_factory=list)
    filters: list[ListFilter] = field(default_factory=list)
    can_delete: bool = True
    superuser_only: bool = False
    hint: str = ""

    def visible_to(self, user) -> bool:
        return user.is_superuser or not self.superuser_only

    def search_q(self, text: str) -> Q:
        q = Q()
        for name in self.search:
            q |= Q(**{f"{name}__icontains": text})
        return q


def _active(obj) -> Cell:
    return Cell("Actif", "ok") if obj.is_active else Cell("Désactivé", "off")


def _card(user) -> Cell:
    card = next((c for c in user.cards.all() if c.active), None)
    return Cell(card.uid, "info") if card else Cell("Aucune carte", "bad")


def _promo_choices() -> list[tuple[str, str]]:
    return [(str(p.pk), p.name) for p in Promo.objects.all()]


def _group_choices() -> list[tuple[str, str]]:
    return [(str(g.pk), str(g)) for g in Group.objects.select_related("promo", "section")]


def _people(role: str) -> Callable[[], QuerySet]:
    def qs() -> QuerySet:
        base = User.objects.filter(role=role).prefetch_related("cards").order_by("last_name", "first_name")
        return base.select_related("student__group__promo", "student__group__section") if role == User.Role.STUDENT else base
    return qs


ENTITIES: list[Entity] = [
    Entity(
        "promos", "une promo", "Promos", "Organisation pédagogique",
        lambda: Promo.objects.all(), f.PromoForm,
        [("Promo", lambda o: o.name), ("Ordre", lambda o: o.order),
         ("Sections", lambda o: o.sections.count()), ("Groupes", lambda o: o.groups.count())],
        search=["name"], hint="Niveau le plus haut : 1CP, 2CP, 1CS…",
    ),
    Entity(
        "sections", "une section", "Sections", "Organisation pédagogique",
        lambda: Section.objects.select_related("promo"), f.SectionForm,
        [("Promo", lambda o: o.promo.name), ("Section", lambda o: o.name), ("Groupes", lambda o: o.groups.count())],
        search=["name", "promo__name"],
        filters=[ListFilter("promo", "Promo", _promo_choices, "promo_id")],
        hint="Facultatif : niveau entre la promo et le groupe.",
    ),
    Entity(
        "groupes", "un groupe", "Groupes", "Organisation pédagogique",
        lambda: Group.objects.select_related("promo", "section"), f.GroupForm,
        [("Promo", lambda o: o.promo.name), ("Section", lambda o: o.section.name if o.section_id else "—"),
         ("Groupe", lambda o: o.name), ("Étudiants", lambda o: o.students.count())],
        search=["name", "promo__name", "section__name"],
        filters=[ListFilter("promo", "Promo", _promo_choices, "promo_id")],
    ),
    Entity(
        "matieres", "une matière", "Matières", "Organisation pédagogique",
        lambda: Subject.objects.all(), f.SubjectForm,
        [("Code", lambda o: o.code), ("Intitulé", lambda o: o.name)],
        search=["code", "name"],
    ),
    Entity(
        "emploi-du-temps", "un créneau", "Emploi du temps", "Organisation pédagogique",
        lambda: Slot.objects.select_related("group__promo", "group__section", "subject", "teacher", "room"), f.SlotForm,
        [("Jour", lambda o: o.get_weekday_display()), ("Horaire", lambda o: f"{o.start_time:%H:%M}–{o.end_time:%H:%M}"),
         ("Groupe", lambda o: str(o.group)), ("Matière", lambda o: o.subject.name),
         ("Enseignant", lambda o: o.teacher.display_name), ("Salle", lambda o: o.room.name)],
        search=["subject__name", "group__name", "teacher__last_name", "room__name"],
        filters=[ListFilter("groupe", "Groupe", _group_choices, "group_id"),
                 ListFilter("promo", "Promo", _promo_choices, "group__promo_id")],
        hint="Créneaux hebdomadaires ; générez ensuite les séances depuis la page Séances.",
    ),
    Entity(
        "etudiants", "un étudiant", "Étudiants", "Personnes",
        _people(User.Role.STUDENT), people.StudentForm,
        [("Nom", lambda o: o.display_name), ("Matricule", lambda o: o.student.matricule if hasattr(o, "student") else "—"),
         ("Groupe", lambda o: str(o.student.group) if hasattr(o, "student") else "—"),
         ("E-mail", lambda o: o.email), ("Carte", _card), ("État", _active)],
        search=["last_name", "first_name", "email", "student__matricule"],
        filters=[ListFilter("promo", "Promo", _promo_choices, "student__group__promo_id"),
                 ListFilter("groupe", "Groupe", _group_choices, "student__group_id")],
        can_delete=False, hint="Un étudiant se désactive (son historique d'assiduité est conservé).",
    ),
    Entity(
        "enseignants", "un enseignant", "Enseignants", "Personnes",
        _people(User.Role.TEACHER), people.TeacherForm,
        [("Nom", lambda o: o.display_name), ("E-mail", lambda o: o.email), ("Carte", _card), ("État", _active)],
        search=["last_name", "first_name", "email"], can_delete=False,
    ),
    Entity(
        "administrateurs", "un administrateur", "Administrateurs", "Personnes",
        _people(User.Role.ADMIN), people.AdminAccountForm,
        [("Nom", lambda o: o.display_name), ("E-mail", lambda o: o.email), ("État", _active)],
        search=["last_name", "first_name", "email"], can_delete=False, superuser_only=True,
        hint="Réservé au super-administrateur.",
    ),
    Entity(
        "salles", "une salle", "Salles", "Équipement",
        lambda: Room.objects.all(), f.RoomForm,
        [("Salle", lambda o: o.name), ("Lecteurs", lambda o: o.readers.count())],
        search=["name"],
    ),
    Entity(
        "lecteurs", "un lecteur", "Lecteurs RFID", "Équipement",
        lambda: Reader.objects.select_related("room"), f.ReaderForm,
        [("Lecteur", lambda o: o.name), ("Salle", lambda o: o.room.name),
         ("État", lambda o: Cell("Actif", "ok") if o.active else Cell("Désactivé", "off"))],
        search=["name", "room__name"],
        hint="Le jeton d'un lecteur s'affiche sur sa fiche ; il se régénère en un clic.",
    ),
]

BY_SLUG: dict[str, Entity] = {e.slug: e for e in ENTITIES}
