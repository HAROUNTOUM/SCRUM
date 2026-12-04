"""Generic list / create / edit / delete screens driven by the registry, plus the Paramètres page."""
from __future__ import annotations

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import ProtectedError
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from academics.models import Reader, _new_token
from accounts.permissions import admin_required
from core.models import SiteConfig
from core.services import DEFAULT_SETTINGS, audit, get_setting, set_setting
from reports.forms import SettingsForm

from .forms import SiteConfigForm
from .people import PersonForm, allowed_domain
from .registry import BY_SLUG, ENTITIES, Cell, Entity

PAGE_SIZE = 30


def _entity(request: HttpRequest, slug: str) -> Entity:
    entity = BY_SLUG.get(slug)
    if entity is None:
        raise Http404
    if not entity.visible_to(request.user):
        raise PermissionDenied
    return entity


def _form(entity: Entity, request: HttpRequest, instance=None):
    kwargs = {"instance": instance}
    if issubclass(entity.form, PersonForm):
        kwargs["actor"] = request.user
    return entity.form(request.POST or None, **kwargs)


@admin_required
def index(request: HttpRequest) -> HttpResponse:
    sections: dict[str, list[dict]] = {}
    for e in ENTITIES:
        if e.visible_to(request.user):
            sections.setdefault(e.group, []).append({"entity": e, "count": e.queryset().count()})
    return render(request, "donnees/index.html", {"nav": "data", "sections": sections})


@admin_required
def entity_list(request: HttpRequest, slug: str) -> HttpResponse:
    entity = _entity(request, slug)
    qs = entity.queryset()
    query = request.GET.get("q", "").strip()
    if query and entity.search:
        qs = qs.filter(entity.search_q(query)).distinct()
    active_filters = []
    for flt in entity.filters:
        value = request.GET.get(flt.param, "")
        if value.isdigit():
            qs = qs.filter(**{flt.lookup: int(value)})
        active_filters.append({"filter": flt, "value": value, "choices": flt.choices()})
    page = Paginator(qs, PAGE_SIZE).get_page(request.GET.get("page"))
    rows = [
        (obj, [c if isinstance(c, Cell) else Cell("" if c is None else str(c)) for c in (fn(obj) for _, fn in entity.columns)])
        for obj in page.object_list
    ]
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "donnees/list.html", {
        "nav": "data", "entity": entity, "rows": rows, "page": page, "q": query,
        "filters": active_filters, "query": params.urlencode(),
    })


@admin_required
def entity_create(request: HttpRequest, slug: str) -> HttpResponse:
    entity = _entity(request, slug)
    form = _form(entity, request)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        if not isinstance(form, PersonForm):
            audit(request.user, "data_created", f"{slug}:{obj.pk}", "", str(obj))
        messages.success(request, f"« {obj} » a été créé.")
        return redirect("data_list", slug=slug)
    return render(request, "donnees/form.html", {"nav": "data", "entity": entity, "form": form, "obj": None})


@admin_required
def entity_edit(request: HttpRequest, slug: str, pk: int) -> HttpResponse:
    entity = _entity(request, slug)
    obj = get_object_or_404(entity.queryset(), pk=pk)
    form = _form(entity, request, instance=obj)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        if not isinstance(form, PersonForm):
            audit(request.user, "data_updated", f"{slug}:{obj.pk}", "", str(obj))
        messages.success(request, f"« {obj} » a été enregistré.")
        return redirect("data_list", slug=slug)
    return render(request, "donnees/form.html", {
        "nav": "data", "entity": entity, "form": form, "obj": obj,
        "reader_token": obj.token if isinstance(obj, Reader) else None,
    })


@admin_required
def entity_delete(request: HttpRequest, slug: str, pk: int) -> HttpResponse:
    entity = _entity(request, slug)
    if not entity.can_delete:
        raise PermissionDenied
    obj = get_object_or_404(entity.queryset(), pk=pk)
    if request.method == "POST":
        label = str(obj)
        try:
            obj.delete()
        except ProtectedError:
            messages.error(request, f"« {label} » est utilisé ailleurs (historique, groupes, créneaux…) et ne peut pas être supprimé.")
            return redirect("data_edit", slug=slug, pk=pk)
        audit(request.user, "data_deleted", f"{slug}:{pk}", label, "")
        messages.success(request, f"« {label} » a été supprimé.")
        return redirect("data_list", slug=slug)
    return render(request, "donnees/confirm_delete.html", {"nav": "data", "entity": entity, "obj": obj})


@admin_required
@require_POST
def reader_rotate(request: HttpRequest, pk: int) -> HttpResponse:
    reader = get_object_or_404(Reader, pk=pk)
    reader.token = _new_token()
    reader.save(update_fields=["token"])
    audit(request.user, "reader_token_rotated", f"lecteurs:{pk}", "", reader.name)
    messages.success(request, "Nouveau jeton généré : mettez à jour la configuration du lecteur.")
    return redirect("data_edit", slug="lecteurs", pk=pk)


@admin_required
def parametres(request: HttpRequest) -> HttpResponse:
    config = SiteConfig.load()
    initial = {key: get_setting(key) for key in DEFAULT_SETTINGS}
    config_form = SiteConfigForm(request.POST or None, instance=config, prefix="etab")
    rules_form = SettingsForm(request.POST or None, initial=initial, prefix="regles")
    if request.method == "POST":
        if config_form.is_valid() and rules_form.is_valid():
            config_form.save()
            for key, value in rules_form.cleaned_data.items():
                set_setting(key, value)
            audit(request.user, "settings_updated", "parametres", "", "")
            messages.success(request, "Paramètres enregistrés.")
            return redirect("parametres")
        messages.error(request, "Certains paramètres sont invalides : corrigez les champs signalés.")
    from django.conf import settings as dj

    return render(request, "donnees/parametres.html", {
        "nav": "settings", "config_form": config_form, "rules_form": rules_form,
        "google_domain": allowed_domain(), "google_ready": bool(dj.GOOGLE_CLIENT_ID and dj.GOOGLE_CLIENT_SECRET),
        "password_login": dj.PASSWORD_LOGIN_ENABLED,
    })
