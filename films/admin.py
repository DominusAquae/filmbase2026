from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.forms.models import BaseInlineFormSet

from .models import (
    Country, Film, Person, Genre,
    Trailer, Character, TrailerSubtitle, Replica,
)


# ============================================================
# ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ДЛЯ ВИДЖЕТОВ
# ============================================================

def _restrict_related_widget(formfield):
    """
    Убирает иконки '+', 'карандаш', 'крестик', 'глаз' у FK-селекта.
    1) Не даёт таблице разъехаться по ширине.
    2) Не даёт админу создать Person/Character в обход правил фильма.
    """
    widget = formfield.widget
    if hasattr(widget, "can_add_related"):
        widget.can_add_related = False
        widget.can_change_related = False
        widget.can_delete_related = False
        widget.can_view_related = False
    return formfield


def _set_widget_width(formfield, width="9em"):
    """Жёстко ограничивает ширину виджета, чтобы inline-таблица не вылезала."""
    formfield.widget.attrs["style"] = (
        f"width: {width}; max-width: {width}; box-sizing: border-box;"
    )
    return formfield


# ============================================================
# ФОРМСЕТ ДЛЯ РЕПЛИК (проверка пересечений по времени)
# ============================================================

class ReplicaInlineFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return

        intervals = []
        for form in self.forms:
            if not form.cleaned_data or form.cleaned_data.get("DELETE"):
                continue
            ts = form.cleaned_data.get("time_start")
            te = form.cleaned_data.get("time_end")
            if ts and te:
                intervals.append((ts, te))

        intervals.sort(key=lambda x: x[0])
        for i in range(1, len(intervals)):
            prev_start, prev_end = intervals[i - 1]
            cur_start, cur_end = intervals[i]
            if cur_start < prev_end:
                raise ValidationError(
                    "Реплики пересекаются по времени: "
                    f"{prev_start}–{prev_end} и {cur_start}–{cur_end}."
                )


# ============================================================
# ФОРМА ПЕРСОНАЖА В INLINE
# ============================================================

class CharacterInlineForm(forms.ModelForm):
    class Meta:
        model = Character
        fields = ("name", "actor", "voice_actor", "photo")

    def _post_clean(self):
        # Сообщаем модели Character.clean(), каких людей можно использовать
        # в этом POST (включая только что выбранных в Film.people).
        allowed = set(self.fields["actor"].queryset.values_list("pk", flat=True))
        allowed |= set(self.fields["voice_actor"].queryset.values_list("pk", flat=True))
        self.instance._extra_allowed_people_ids = allowed
        super()._post_clean()


# ============================================================
# INLINE-БЛОКИ
# ============================================================

class TrailerInline(admin.TabularInline):
    """Трейлеры на странице фильма."""
    model = Trailer
    extra = 0
    show_change_link = True
    fields = ("language", "file")

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        formfield = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == "language":
            _set_widget_width(formfield, "7em")
        elif db_field.name == "file":
            formfield.widget.attrs["style"] = "max-width: 100%;"
        return formfield


class CharacterInline(admin.TabularInline):
    """Персонажи на странице фильма."""
    model = Character
    form = CharacterInlineForm
    extra = 0
    fields = ("name", "actor", "voice_actor", "photo")

    def get_formset(self, request, obj=None, **kwargs):
        # 1. Берём актёров, уже сохранённых у фильма
        allowed_ids = set()
        if obj is not None:
            allowed_ids = set(obj.people.values_list("id", flat=True))

        # 2. Если в этом же POST админ добавил новых актёров в Film.people —
        #    учитываем их, пока M2M ещё не сохранён в БД
        if request.method == "POST":
            for raw_id in request.POST.getlist("people"):
                if str(raw_id).isdigit():
                    allowed_ids.add(int(raw_id))

        request._character_allowed_people_ids = allowed_ids
        return super().get_formset(request, obj, **kwargs)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name in ("actor", "voice_actor"):
            allowed_ids = getattr(request, "_character_allowed_people_ids", set())
            if allowed_ids:
                kwargs["queryset"] = Person.objects.filter(id__in=allowed_ids)
            else:
                kwargs["queryset"] = Person.objects.none()

            formfield = super().formfield_for_foreignkey(db_field, request, **kwargs)
            _restrict_related_widget(formfield)
            _set_widget_width(formfield, "9em")

            if not allowed_ids:
                formfield.help_text = (
                    "Сначала выберите актёров в поле «Актеры» фильма и сохраните фильм."
                )
            return formfield

        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        formfield = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == "name":
            _set_widget_width(formfield, "10em")
        elif db_field.name == "photo":
            _set_widget_width(formfield, "9em")
        return formfield


class TrailerSubtitleInline(admin.TabularInline):
    """Дорожки субтитров на странице трейлера."""
    model = TrailerSubtitle
    extra = 0
    show_change_link = True
    fields = ("language", "label", "format", "is_default", "is_active")

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        formfield = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == "language":
            _set_widget_width(formfield, "6em")
        elif db_field.name == "label":
            _set_widget_width(formfield, "10em")
        elif db_field.name == "format":
            _set_widget_width(formfield, "7em")
        return formfield


class ReplicaInlineForm(forms.ModelForm):
    class Meta:
        model = Replica
        fields = ("time_start", "time_end", "text", "character", "color", "font")

    def _post_clean(self):
        # Общую проверку пересечений делает ReplicaInlineFormSet
        self.instance._skip_overlap_check = True
        super()._post_clean()


class ReplicaInline(admin.TabularInline):
    """Реплики на странице дорожки субтитров."""
    model = Replica
    form = ReplicaInlineForm
    extra = 0
    formset = ReplicaInlineFormSet
    fields = ("time_start", "time_end", "text", "character", "color", "font")

    def get_formset(self, request, obj=None, **kwargs):
        # Храним родителя в request, а не в self (безопасно при параллельных запросах)
        request._replica_parent_subtitle = obj
        return super().get_formset(request, obj, **kwargs)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "character":
            obj = getattr(request, "_replica_parent_subtitle", None)
            if obj is not None and obj.trailer_id:
                kwargs["queryset"] = Character.objects.filter(
                    film_id=obj.trailer.film_id
                )
            else:
                kwargs["queryset"] = Character.objects.none()

            formfield = super().formfield_for_foreignkey(db_field, request, **kwargs)
            _restrict_related_widget(formfield)
            _set_widget_width(formfield, "9em")
            return formfield

        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        formfield = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name in ("time_start", "time_end"):
            _set_widget_width(formfield, "6em")
        elif db_field.name == "text":
            _set_widget_width(formfield, "15em")
        elif db_field.name == "color":
            _set_widget_width(formfield, "6em")
        elif db_field.name == "font":
            _set_widget_width(formfield, "6.5em")
        return formfield


# ============================================================
# ФОРМА ФИЛЬМА (запрет убирать используемых актёров)
# ============================================================

class FilmAdminForm(forms.ModelForm):
    class Meta:
        model = Film
        fields = "__all__"

    def clean(self):
        cleaned_data = super().clean()
        people = cleaned_data.get("people")

        if self.instance.pk and people is not None:
            old_ids = set(self.instance.people.values_list("id", flat=True))
            new_ids = {p.id for p in people}
            removed_ids = old_ids - new_ids

            if removed_ids:
                bad_actor = (
                    Character.objects
                    .filter(film=self.instance, actor_id__in=removed_ids)
                    .select_related("actor")
                    .first()
                )
                if bad_actor:
                    self.add_error(
                        "people",
                        f"Нельзя убрать из актёров {bad_actor.actor.name}: "
                        f"он указан актёром персонажа «{bad_actor.name}»."
                    )

                bad_voice = (
                    Character.objects
                    .filter(film=self.instance, voice_actor_id__in=removed_ids)
                    .select_related("voice_actor")
                    .first()
                )
                if bad_voice:
                    self.add_error(
                        "people",
                        f"Нельзя убрать из актёров {bad_voice.voice_actor.name}: "
                        f"он указан актёром озвучки персонажа «{bad_voice.name}»."
                    )

        return cleaned_data


# ============================================================
# АДМИНКИ
# ============================================================

@admin.register(Film)
class FilmAdmin(admin.ModelAdmin):
    form = FilmAdminForm
    list_display = ("name", "year", "country", "director")
    search_fields = ("name", "origin_name")
    list_filter = ("year", "country", "genres")
    inlines = [TrailerInline, CharacterInline]


@admin.register(Trailer)
class TrailerAdmin(admin.ModelAdmin):
    list_display = ("film", "language", "file")
    list_filter = ("language",)
    search_fields = ("film__name",)
    inlines = [TrailerSubtitleInline]

    def get_readonly_fields(self, request, obj=None):
        ro = list(super().get_readonly_fields(request, obj))
        if obj and obj.subtitles.filter(replicas__character__isnull=False).exists():
            ro.append("film")
        return ro


@admin.register(TrailerSubtitle)
class TrailerSubtitleAdmin(admin.ModelAdmin):
    list_display = ("trailer", "language", "label", "format",
                    "is_default", "is_active")
    list_filter = ("is_default", "is_active", "format", "language")
    search_fields = ("label", "language", "trailer__film__name")
    inlines = [ReplicaInline]

    def get_readonly_fields(self, request, obj=None):
        ro = list(super().get_readonly_fields(request, obj))
        if obj and obj.replicas.filter(character__isnull=False).exists():
            ro.append("trailer")
        return ro


@admin.register(Character)
class CharacterAdmin(admin.ModelAdmin):
    list_display = ("name", "film", "actor", "voice_actor")
    list_filter = ("film",)
    search_fields = ("name", "film__name", "actor__name")

    def get_readonly_fields(self, request, obj=None):
        ro = list(super().get_readonly_fields(request, obj))
        if obj and obj.replicas.exists():
            ro.append("film")
        return ro

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name in ("actor", "voice_actor"):
            film_id = None

            # При сохранении формы (POST) берём выбранный film из запроса
            if request.method == "POST":
                film_id = request.POST.get("film")

            # При редактировании существующего персонажа берём его film из БД
            if not film_id and request.resolver_match:
                obj_id = request.resolver_match.kwargs.get("object_id")
                if obj_id:
                    try:
                        film_id = Character.objects.get(pk=obj_id).film_id
                    except Character.DoesNotExist:
                        film_id = None

            if film_id:
                try:
                    film = Film.objects.get(pk=film_id)
                    kwargs["queryset"] = film.people.all()
                except (Film.DoesNotExist, ValueError):
                    kwargs["queryset"] = Person.objects.none()
            else:
                kwargs["queryset"] = Person.objects.none()

            formfield = super().formfield_for_foreignkey(db_field, request, **kwargs)
            _restrict_related_widget(formfield)

            if not kwargs["queryset"].exists():
                formfield.help_text = (
                    "Сначала добавьте актёров в поле «Актеры» фильма "
                    "и сохраните фильм."
                )
            return formfield

        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(Replica)
class ReplicaAdmin(admin.ModelAdmin):
    list_display = ("subtitle", "time_start", "time_end", "text", "character")
    list_filter = ("subtitle",)
    search_fields = ("text",)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "character":
            film_id = None

            if request.method == "POST":
                subtitle_id = request.POST.get("subtitle")
                if subtitle_id:
                    try:
                        film_id = (
                            TrailerSubtitle.objects.get(pk=subtitle_id)
                            .trailer.film_id
                        )
                    except (TrailerSubtitle.DoesNotExist, ValueError):
                        film_id = None

            if not film_id and request.resolver_match:
                obj_id = request.resolver_match.kwargs.get("object_id")
                if obj_id:
                    try:
                        film_id = (
                            Replica.objects.get(pk=obj_id)
                            .subtitle.trailer.film_id
                        )
                    except (Replica.DoesNotExist, ValueError):
                        film_id = None

            if film_id:
                kwargs["queryset"] = Character.objects.filter(film_id=film_id)
            else:
                kwargs["queryset"] = Character.objects.none()

            formfield = super().formfield_for_foreignkey(db_field, request, **kwargs)
            _restrict_related_widget(formfield)
            return formfield

        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(Person)
class PersonAdmin(admin.ModelAdmin):
    list_display = ("name", "origin_name", "birthday")
    search_fields = ("name", "origin_name")


@admin.register(Country)
class CountryAdmin(admin.ModelAdmin):
    list_display = ("name",)
    search_fields = ("name",)


@admin.register(Genre)
class GenreAdmin(admin.ModelAdmin):
    list_display = ("name",)
    search_fields = ("name",)