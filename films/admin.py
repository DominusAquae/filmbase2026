from django.contrib import admin
from .models import (
    Country, Film, Person, Genre,
    Trailer, Character, TrailerSubtitle, Replica,
)


# ---------- Inline-блоки ----------
# Inline — это способ редактировать связанные объекты
# прямо на странице «родителя», без перехода на отдельную форму.

class TrailerInline(admin.TabularInline):
    """Трейлеры на странице фильма."""
    model = Trailer
    extra = 0                 # не показывать пустые формы заранее
    show_change_link = True   # ссылка «перейти к трейлеру» (там субтитры)


class CharacterInline(admin.TabularInline):
    """Персонажи на странице фильма."""
    model = Character
    extra = 0
    fields = ("name", "actor", "voice_actor", "photo")


class TrailerSubtitleInline(admin.TabularInline):
    """Дорожки субтитров на странице трейлера."""
    model = TrailerSubtitle
    extra = 0
    show_change_link = True   # ссылка «перейти к дорожке» (там реплики)


class ReplicaInline(admin.TabularInline):
    """Реплики на странице дорожки субтитров."""
    model = Replica
    extra = 0
    fields = ("time_start", "time_end", "text", "character", "color", "font")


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


@admin.register(TrailerSubtitle)
class TrailerSubtitleAdmin(admin.ModelAdmin):
    list_display = ("trailer", "language", "label", "format",
                    "is_default", "is_active")
    list_filter = ("is_default", "is_active", "format", "language")
    search_fields = ("label", "language", "trailer__film__name")
    inlines = [ReplicaInline]


@admin.register(Character)
class CharacterAdmin(admin.ModelAdmin):
    list_display = ("name", "film", "actor", "voice_actor")
    list_filter = ("film",)
    search_fields = ("name", "film__name", "actor__name")
    # Поскольку Person — часто большая таблица,
    # заменяем обычный выпадающий список на autocomplete-поиск.
    autocomplete_fields = ("actor", "voice_actor")


@admin.register(Replica)
class ReplicaAdmin(admin.ModelAdmin):
    list_display = ("subtitle", "time_start", "time_end", "text", "character")
    list_filter = ("subtitle",)
    search_fields = ("text",)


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