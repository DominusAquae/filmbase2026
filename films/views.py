import re
from urllib.parse import quote

from dal import autocomplete
from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.db import transaction
from django.db.models import ProtectedError
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from .forms import (
    CountryForm, GenreForm, FilmForm, PersonForm,
    CharacterFormSet, TrailerFormSet,
    TrailerForm, TrailerSubtitleForm,
    TrailerSubtitleFormSetFactory, ReplicaFormSetFactory,
)
from .helpers import paginate
from .models import (
    Country, Film, Genre, Person,
    Trailer, Character, TrailerSubtitle, Replica,
)

def check_admin(user):
    return user.is_superuser


def country_list(request):
    countries = Country.objects.all()
    return render(request, 'films/country/list.html', {'countries': countries})


def country_detail(request, id):
    country = get_object_or_404(Country, id=id)
    films = Film.objects.filter(country=country)

    films = paginate(request, films)
    context = {'country': country, 'films': films,
               'is_paginated': films.has_other_pages()}
    return render(request, 'films/country/detail.html', context)


@user_passes_test(check_admin)
def country_create(request):
    if request.method == 'POST':
        form = CountryForm(request.POST)
        if form.is_valid():
            country = form.save()
            messages.success(request, 'Страна добавлена')
            return redirect('films:country_detail', id=country.id)
    else:
        form = CountryForm()
    return render(request, 'films/country/create.html', {'form': form})


@user_passes_test(check_admin)
def country_update(request, id):
    country = get_object_or_404(Country, id=id)
    if request.method == 'POST':
        form = CountryForm(request.POST, instance=country)
        if form.is_valid():
            form.save()
            messages.success(request, 'Страна изменена')
            return redirect('films:country_detail', id=country.id)
    else:
        form = CountryForm(instance=country)
    return render(request, 'films/country/update.html',
                  {'form': form})


@user_passes_test(check_admin)
def country_delete(request, id):
    country = get_object_or_404(Country, id=id)
    if request.method == 'POST':
        country.delete()
        messages.success(request, 'Страна удалена')
        return redirect('films:country_list')
    return render(request, 'films/country/delete.html',
                  {'country': country})


def genre_list(request):
    genres = Genre.objects.all()
    return render(request, 'films/genre/list.html', {'genres': genres})


def genre_detail(request, id):
    genre = get_object_or_404(Genre, id=id)
    films = Film.objects.filter(genres=genre)
    films = paginate(request, films)
    context = {'genre': genre, 'films': films,
               'is_paginated': films.has_other_pages()}
    return render(request, 'films/genre/detail.html', context)


@user_passes_test(check_admin)
def genre_create(request):
    if request.method == 'POST':
        form = GenreForm(request.POST)
        if form.is_valid():
            genre = form.save()
            messages.success(request, 'Жанр добавлен')
            return redirect('films:genre_detail', id=genre.id)
    else:
        form = GenreForm()
    return render(request, 'films/genre/create.html', {'form': form})


@user_passes_test(check_admin)
def genre_update(request, id):
    genre = get_object_or_404(Genre, id=id)
    if request.method == 'POST':
        form = GenreForm(request.POST, instance=genre)
        if form.is_valid():
            form.save()
            messages.success(request, 'Жанр изменён')
            return redirect('films:genre_detail', id=genre.id)
    else:
        form = GenreForm(instance=genre)
    return render(request, 'films/genre/update.html',
                  {'form': form})


@user_passes_test(check_admin)
def genre_delete(request, id):
    genre = get_object_or_404(Genre, id=id)
    if request.method == 'POST':
        genre.delete()
        messages.success(request, 'Жанр удалён')
        return redirect('films:genre_list')
    return render(request, 'films/genre/delete.html',
                  {'genre': genre})


def film_list(request):
    films = Film.objects.all()
    query = request.GET.get('query', '')
    if query:
        films = films.filter(name__icontains=query)
    films = paginate(request, films)
    context = {'films': films, 'query': query,
               'is_paginated': films.has_other_pages()}
    return render(request, 'films/film/list.html', context)


def film_detail(request, id):
    queryset = Film.objects.select_related(
        'country', 'director'
    ).prefetch_related(
        "genres", "people",
        "characters",
        "trailers__subtitles",   # заранее подгружаем трейлеры и их дорожки
    )
    film = get_object_or_404(queryset, id=id)
    return render(request, 'films/film/detail.html', {'film': film})


@user_passes_test(check_admin)
def film_create(request):
    if request.method == 'POST':
        form = FilmForm(request.POST, request.FILES)
        if form.is_valid():
            film = form.save()
            messages.success(request, 'Фильм добавлен')
            return redirect('films:film_detail', id=film.id)
    else:
        form = FilmForm()
    return render(request, 'films/film/create.html', {'form': form})


@user_passes_test(check_admin)
def film_update(request, id):
    film = get_object_or_404(Film, id=id)

    if request.method == "POST":
        form = FilmForm(request.POST, request.FILES, instance=film)
        form_valid = form.is_valid()

        # Берём актёров из уже очищенной формы, если она валидна.
        # Если форма невалидна — пробуем достать id из POST,
        # чтобы не потерять уже выбранных в персонажах людей.
        if form_valid:
            allowed_people = form.cleaned_data.get("people") or Person.objects.none()
        else:
            people_ids = request.POST.getlist("people")
            allowed_people = (
                Person.objects.filter(pk__in=people_ids)
                if people_ids else film.people.all()
            )

        char_formset = CharacterFormSet(
            request.POST, request.FILES,
            instance=film,
            prefix="characters",
            form_kwargs={"allowed_people": allowed_people},
        )
        trailer_formset = TrailerFormSet(
            request.POST, request.FILES,
            instance=film,
            prefix="trailers",
        )

        char_valid = char_formset.is_valid()
        trailer_valid = trailer_formset.is_valid()

        if form_valid and char_valid and trailer_valid:
            with transaction.atomic():
                form.save()
                char_formset.save()
                trailer_formset.save()
            messages.success(request, "Фильм изменён")
            return redirect("films:film_detail", id=film.id)

    else:
        form = FilmForm(instance=film)
        char_formset = CharacterFormSet(
            instance=film,
            prefix="characters",
            form_kwargs={"allowed_people": film.people.all()},
        )
        trailer_formset = TrailerFormSet(
            instance=film,
            prefix="trailers",
        )

    return render(
        request,
        "films/film/update.html",
        {
            "form": form,
            "char_formset": char_formset,
            "trailer_formset": trailer_formset,
            "film": film,
        },
    )


@user_passes_test(check_admin)
def film_delete(request, id):
    film = get_object_or_404(Film, id=id)
    if request.method == 'POST':
        try:
            film.delete()
        except ProtectedError:
            messages.error(
                request,
                "Нельзя удалить фильм: сначала удалите его трейлеры."
            )
            return redirect('films:film_detail', id=film.id)
        messages.success(request, 'Фильм удалён')
        return redirect('films:film_list')
    return render(request, 'films/film/delete.html', {'film': film})

def person_list(request):
    people = Person.objects.all()
    query = request.GET.get('query', '')
    if query:
        people = people.filter(name__icontains=query)
    people = paginate(request, people)
    context = {'people': people, 'query': query,
               'is_paginated': people.has_other_pages()}
    return render(request, 'films/person/list.html', context)


def person_detail(request, id):
    queryset = Person.objects.prefetch_related("film_set", "directed_films")
    person = get_object_or_404(queryset, id=id)
    return render(request, 'films/person/detail.html',
                  {'person': person})


@user_passes_test(check_admin)
def person_create(request):
    if request.method == 'POST':
        form = PersonForm(request.POST, request.FILES)
        if form.is_valid():
            person = form.save()
            messages.success(request, 'Персона добавлена')
            return redirect('films:person_detail', id=person.id)
    else:
        form = PersonForm()
    return render(request, 'films/person/create.html', {'form': form})


@user_passes_test(check_admin)
def person_update(request, id):
    person = get_object_or_404(Person, id=id)
    if request.method == 'POST':
        form = PersonForm(request.POST, request.FILES, instance=person)
        if form.is_valid():
            form.save()
            messages.success(request, 'Персона изменена')
            return redirect('films:person_detail', id=person.id)
    else:
        form = PersonForm(instance=person)
    return render(request, 'films/person/update.html',
                  {'form': form})


@user_passes_test(check_admin)
def person_delete(request, id):
    person = get_object_or_404(Person, id=id)
    if request.method == 'POST':
        person.delete()
        messages.success(request, 'Персона удалена')
        return redirect('films:person_list')
    return render(request, 'films/person/delete.html',
                  {'person': person})


class PersonAutocomplete(autocomplete.AlightQuerySetView):
    def get_queryset(self):
        people = Person.objects.all()
        if self.q:
            people = people.filter(name__istartswith=self.q)
        return people


class CountryAutocomplete(autocomplete.AlightQuerySetView):
    def get_queryset(self):
        countries = Country.objects.all()
        if self.q:
            countries = countries.filter(name__istartswith=self.q)
        return countries

def trailer_subtitle_file(request, subtitle_id):
    """
    Отдаёт субтитры для HTML5-плеера.
    По умолчанию всегда генерируем WebVTT (его требует тег <track>),
    даже если у дорожки в БД указан формат srt.
    При желании можно скачать SRT: ?download=srt
    """
    
    subtitle = get_object_or_404(
        TrailerSubtitle,
        pk=subtitle_id,
        is_active=True,
    )

    if request.GET.get("download") == "srt":
        content = subtitle.to_srt()
        content_type = "text/plain; charset=utf-8"
        ext = "srt"
    else:
        content = subtitle.to_vtt()
        content_type = "text/vtt; charset=utf-8"
        ext = "vtt"

    response = HttpResponse(content, content_type=content_type)
    response["Content-Disposition"] = (
        f'inline; filename="subtitle_{subtitle.pk}.{ext}"'
    )
    response = HttpResponse(content, content_type=content_type)
    response["Content-Disposition"] = (
        f'inline; filename="subtitle_{subtitle.pk}.{ext}"'
    )
    response["Cache-Control"] = "no-cache"
    return response

@user_passes_test(check_admin)
def trailer_update(request, id):
    trailer = get_object_or_404(
        Trailer.objects.select_related("film"),
        id=id,
    )

    if request.method == "POST":
        form = TrailerForm(request.POST, request.FILES, instance=trailer)
        subtitle_formset = TrailerSubtitleFormSetFactory(
            request.POST,
            instance=trailer,
            prefix="subtitles",
        )

        if form.is_valid() and subtitle_formset.is_valid():
            with transaction.atomic():
                form.save()
                subtitle_formset.save()
            messages.success(request, "Трейлер изменён")
            return redirect("films:trailer_update", id=trailer.id)
    else:
        form = TrailerForm(instance=trailer)
        subtitle_formset = TrailerSubtitleFormSetFactory(
            instance=trailer,
            prefix="subtitles",
        )
    
    return render(
        request,
        "films/trailer/update.html",
        {
            "form": form,
            "subtitle_formset": subtitle_formset,
            "trailer": trailer,
            "film": trailer.film,          # <-- добавили
        },
    )


@user_passes_test(check_admin)
def subtitle_update(request, id):
    subtitle = get_object_or_404(
        TrailerSubtitle.objects.select_related("trailer__film"),
        id=id,
    )
    film = subtitle.trailer.film

    if request.method == "POST":
        form = TrailerSubtitleForm(request.POST, instance=subtitle)
        replica_formset = ReplicaFormSetFactory(
            request.POST,
            instance=subtitle,
            prefix="replicas",
            form_kwargs={"allowed_characters": film.characters.all()},
        )

        if form.is_valid() and replica_formset.is_valid():
            with transaction.atomic():
                form.save()
                replica_formset.save()
            messages.success(request, "Дорожка субтитров изменена")
            return redirect("films:subtitle_update", id=subtitle.id)
    else:
        form = TrailerSubtitleForm(instance=subtitle)
        replica_formset = ReplicaFormSetFactory(
            instance=subtitle,
            prefix="replicas",
            form_kwargs={"allowed_characters": film.characters.all()},
        )

    return render(
        request,
        "films/subtitle/update.html",
        {
            "form": form,
            "replica_formset": replica_formset,
            "subtitle": subtitle,
            "trailer": subtitle.trailer,
            "film": film,
        },
    )
