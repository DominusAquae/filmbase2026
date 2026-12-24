from django.contrib import admin
from .models import (
    Country, Film, Person, Genre,
    Trailer, Character, TrailerSubtitle, Replica,
)
from django.core.exceptions import ValidationError
from django.forms.models import BaseInlineFormSet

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


# ---------- Inline-блоки ----------
# Inline — это способ редактировать связанные объекты
# прямо на странице «родителя», без перехода на отдельную форму.

class TrailerInline(admin.TabularInline):
    """Трейлеры на странице фильма."""
    model = Trailer
    extra = 0
    show_change_link = True
    fields = ("language", "file")

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        formfield = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == "language":
            formfield.widget.attrs["style"] = "width: 8em;"
        return formfield


class CharacterInline(admin.TabularInline):
    """Персонажи на странице фильма."""
    model = Character
    extra = 0
    fields = ("name", "actor", "voice_actor", "photo")
    autocomplete_fields = ("actor", "voice_actor")

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        formfield = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == "name":
            formfield.widget.attrs["style"] = "width: 12em;"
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
            formfield.widget.attrs["style"] = "width: 6em;"
        elif db_field.name == "label":
            formfield.widget.attrs["style"] = "width: 10em;"
        return formfield


class ReplicaInline(admin.TabularInline):
    model = Replica
    extra = 0
    fields = ("time_start", "time_end", "text", "character", "color", "font")
    formset = ReplicaInlineFormSet
    # autocomplete_fields = ("character",)  <- УБРАТЬ, если было:
    # autocomplete не умеет фильтровать queryset по фильму

    def get_formset(self, request, obj=None, **kwargs):
        self._parent_subtitle = obj
        return super().get_formset(request, obj, **kwargs)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "character":
            obj = getattr(self, "_parent_subtitle", None)
            if obj is not None and obj.trailer_id:
                kwargs["queryset"] = Character.objects.filter(
                    film_id=obj.trailer.film_id
                )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        formfield = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name in ("time_start", "time_end"):
            formfield.widget.attrs["style"] = "width: 6.5em;"
        elif db_field.name == "text":
            formfield.widget.attrs["style"] = "width: 18em;"
        elif db_field.name in ("color", "font"):
            formfield.widget.attrs["style"] = "width: 6em;"
        return formfield

# ---------- Админки ----------

@admin.register(Film)
class FilmAdmin(admin.ModelAdmin):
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
    autocomplete_fields = ("actor", "voice_actor")

    def get_readonly_fields(self, request, obj=None):
        ro = list(super().get_readonly_fields(request, obj))
        if obj and obj.replicas.exists():
            ro.append("film")
        return ro

@admin.register(Replica)
class ReplicaAdmin(admin.ModelAdmin):
    list_display = ("subtitle", "time_start", "time_end", "text", "character")
    list_filter = ("subtitle",)
    search_fields = ("text",)

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        if obj is not None and obj.subtitle_id:
            form.base_fields["character"].queryset = Character.objects.filter(
                film_id=obj.subtitle.trailer.film_id
            )
        return form

@admin.register(Person)
class PersonAdmin(admin.ModelAdmin):
    list_display = ("name", "origin_name", "birthday")
    search_fields = ("name", "origin_name")   # обязателен для autocomplete


@admin.register(Country)
class CountryAdmin(admin.ModelAdmin):
    list_display = ("name",)
    search_fields = ("name",)


@admin.register(Genre)
class GenreAdmin(admin.ModelAdmin):
    list_display = ("name",)
    search_fields = ("name",)