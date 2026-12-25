from django import forms
from django.db.models import Q
from django.forms import inlineformset_factory
from dal import autocomplete
from django.core.exceptions import ValidationError
from django.forms.models import BaseInlineFormSet


from .models import (
    Country, Genre, Film, Character, Trailer, Person,
    TrailerSubtitle, Replica,
)


class CharacterForm(forms.ModelForm):
    class Meta:
        model = Character
        fields = ("name", "actor", "voice_actor", "photo")

    def __init__(self, *args, **kwargs):
        allowed_people = kwargs.pop("allowed_people", None)
        super().__init__(*args, **kwargs)
        qs = allowed_people if allowed_people is not None else Person.objects.none()
        self.fields["actor"].queryset = qs
        self.fields["voice_actor"].queryset = qs

    def _post_clean(self):
        # Сообщаем Character.clean(), каких людей можно использовать
        # (включая выбранных в этом же POST в поле Film.people)
        allowed = set()
        for field_name in ("actor", "voice_actor"):
            qs = self.fields[field_name].queryset
            if qs is not None:
                allowed |= set(qs.values_list("pk", flat=True))
        self.instance._extra_allowed_people_ids = allowed
        super()._post_clean()


class TrailerForm(forms.ModelForm):
    class Meta:
        model = Trailer
        fields = ("language", "file")


CharacterFormSet = inlineformset_factory(
    Film, Character,
    form=CharacterForm,
    extra=1,          # одна пустая строка для добавления нового персонажа
    can_delete=True,
)

TrailerFormSet = inlineformset_factory(
    Film, Trailer,
    form=TrailerForm,
    extra=1,          # одна пустая строка для добавления нового трейлера
    can_delete=True,
)


class CountryForm(forms.ModelForm):
    class Meta:
        model = Country
        fields = ["name"]


class GenreForm(forms.ModelForm):
    class Meta:
        model = Genre
        fields = ["name"]


class FilmForm(forms.ModelForm):
    class Meta:
        model = Film
        fields = [
            "name", "origin_name", "slogan", "length", "year", "cover",
            "description", "country", "genres", "director", "people",
        ]
        widgets = {
            "people": autocomplete.ModelAlightMultiple(
                url="films:person_autocomplete"),
            "director": autocomplete.ModelAlight(
                url="films:person_autocomplete"),
            "country": autocomplete.ModelAlight(
                url="films:country_autocomplete"),
        }

    def clean(self):
        cleaned = super().clean()
        people = cleaned.get("people")

        # Нельзя убрать из «Актеры» человека, который уже указан
        # актёром или актёром озвучки у какого-то персонажа этого фильма
        if self.instance.pk and people is not None:
            old_ids = set(self.instance.people.values_list("id", flat=True))
            new_ids = {p.id for p in people}
            removed_ids = old_ids - new_ids

            if removed_ids:
                bad = (
                    Character.objects
                    .filter(film=self.instance)
                    .filter(Q(actor_id__in=removed_ids) |
                            Q(voice_actor_id__in=removed_ids))
                    .select_related("actor", "voice_actor")
                    .first()
                )
                if bad:
                    person = bad.actor or bad.voice_actor
                    self.add_error(
                        "people",
                        f"Нельзя убрать из актёров {person.name}: "
                        f"он указан в персонаже «{bad.name}».",
                    )

        return cleaned


class PersonForm(forms.ModelForm):
    class Meta:
        model = Person
        fields = ["name", "origin_name", "birthday", "photo"]
        widgets = {
            "birthday": forms.DateInput(
                attrs={"type": "date"}, format="%Y-%m-%d"),
        }

# ============================================================
# СУБТИТРЫ И РЕПЛИКИ
# ============================================================

class TrailerSubtitleForm(forms.ModelForm):
    class Meta:
        model = TrailerSubtitle
        fields = ("language", "label", "format", "is_default", "is_active")
        widgets = {
            "language": forms.TextInput(attrs={"class": "form-control"}),
            "label": forms.TextInput(attrs={"class": "form-control"}),
            "format": forms.Select(attrs={"class": "form-select"}),
            "is_default": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

class TrailerSubtitleFormSet(BaseInlineFormSet):
    """Проверяет, что на один язык в трейлере только одна 'по умолчанию'."""

    def clean(self):
        super().clean()
        if any(self.errors):
            return

        defaults_by_lang = {}
        for form in self.forms:
            if not form.cleaned_data or form.cleaned_data.get("DELETE"):
                continue
            lang = form.cleaned_data.get("language")
            if form.cleaned_data.get("is_default"):
                if lang in defaults_by_lang:
                    raise ValidationError(
                        f"Для языка «{lang}» уже выбрана дорожка по умолчанию. "
                        "Оставьте галочку только у одной."
                    )
                defaults_by_lang[lang] = True


TrailerSubtitleFormSetFactory = inlineformset_factory(
    Trailer, TrailerSubtitle,
    form=TrailerSubtitleForm,
    formset=TrailerSubtitleFormSet,
    extra=1,
    can_delete=True,
)


class ReplicaForm(forms.ModelForm):
    class Meta:
        model = Replica
        fields = ("time_start", "time_end", "text", "character", "color", "font")
        widgets = {
            "time_start": forms.TimeInput(
                attrs={"type": "time", "step": "1", "class": "form-control"},
                format="%H:%M:%S",
            ),
            "time_end": forms.TimeInput(
                attrs={"type": "time", "step": "1", "class": "form-control"},
                format="%H:%M:%S",
            ),
            "text": forms.Textarea(
                attrs={"class": "form-control", "rows": 2},
            ),
            "color": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "#FFFFFF"},
            ),
            "font": forms.Select(attrs={"class": "form-select"}),
        }

    def __init__(self, *args, **kwargs):
        allowed_characters = kwargs.pop("allowed_characters", None)
        super().__init__(*args, **kwargs)
        self.fields["character"].queryset = (
            allowed_characters if allowed_characters is not None
            else Character.objects.none()
        )
        self.fields["character"].widget.attrs.update({"class": "form-select"})

    def _post_clean(self):
        # Общую проверку пересечений делает ReplicaFormSet
        self.instance._skip_overlap_check = True
        super()._post_clean()

class ReplicaFormSet(BaseInlineFormSet):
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


ReplicaFormSetFactory = inlineformset_factory(
    TrailerSubtitle, Replica,
    form=ReplicaForm,
    formset=ReplicaFormSet,
    extra=1,
    can_delete=True,
)