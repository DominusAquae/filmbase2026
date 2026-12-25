import datetime
import html
import re

from django.core.exceptions import ValidationError
from django.core.validators import (
    MinValueValidator,
    RegexValidator,
    FileExtensionValidator,
)
from django.db import models
from django.db.models import Q

# Любой HEX-цвет: #RGB (3 символа) или #RRGGBB (6 символов)
HEX_COLOR_VALIDATOR = RegexValidator(
    regex=r"^#([0-9A-Fa-f]{3}|[0-9A-Fa-f]{6})$",
    message="Цвет должен быть в формате #RGB или #RRGGBB (например, #FF0000).",
)

# Список шрифтов.
# По умолчанию — только системные (generic) семейства, они работают всегда.
# Если подключите веб-шрифт на сайте (через @font-face в base.html),
# просто добавьте сюда пару ("ИмяШрифта", "Отображаемое имя").
FONT_CHOICES = [
    ("", "По умолчанию"),
    ("sans-serif", "Без засечек (sans-serif)"),
    ("serif", "С засечками (serif)"),
    ("monospace", "Моноширинный (monospace)"),
    ("cursive", "Рукописный (cursive)"),
]

LANGUAGE_CODE_VALIDATOR = RegexValidator(
    regex=r"^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,4})?$",
    message="Укажите код языка (ru, en, ru-RU). Название — в поле «Название дорожки».",
)

VIDEO_FILE_VALIDATOR = FileExtensionValidator(
    allowed_extensions=["mp4", "webm", "ogv"],
    message="Видеофайл должен быть в формате: %(allowed_extensions)s.",
)


class MyModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Country(MyModel):
    name = models.CharField("Название", max_length=200, unique=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Страна"
        verbose_name_plural = "Страны"

    def __str__(self):
        return self.name


class Genre(MyModel):
    name = models.CharField("Название", max_length=200, unique=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Жанр"
        verbose_name_plural = "Жанры"

    def __str__(self):
        return self.name


def validate_not_future(value):
    if value > datetime.date.today():
        raise ValidationError("Дата рождения не может быть в будущем.")


class Person(MyModel):
    name = models.CharField("Имя", max_length=400)
    origin_name = models.CharField("Имя в оригинале", max_length=400,
                                   blank=True, null=True)
    birthday = models.DateField("Дата рождения", blank=True, null=True,
                                validators=[validate_not_future])
    photo = models.ImageField(
        "Фото", upload_to='photos/', blank=True, null=True)
    kinopoisk_id = models.PositiveIntegerField(
        "Kinopoisk ID", blank=True, null=True)

    def age(self):
        if not self.birthday:
            return None
        today = datetime.date.today()
        return today.year - self.birthday.year \
            - ((today.month, today.day) < (self.birthday.month,
                                           self.birthday.day))

    class Meta:
        ordering = ["name"]
        verbose_name = "Персона"
        verbose_name_plural = "Персоны"

    def __str__(self):
        return self.name


class Film(MyModel):
    name = models.CharField("Имя", max_length=1024)
    origin_name = models.CharField(
        "Название (в оригинале)", max_length=1024, blank=True, null=True)
    slogan = models.CharField("Девиз", max_length=2048, blank=True, null=True)
    country = models.ForeignKey(
        Country, on_delete=models.CASCADE, verbose_name="Страна")
    genres = models.ManyToManyField(Genre, verbose_name="Жанр")
    director = models.ForeignKey(
        Person, on_delete=models.CASCADE, verbose_name="Режиссер",
        related_name="directed_films")
    length = models.PositiveIntegerField(
        "Продолжительность", blank=True, null=True)
    year = models.PositiveIntegerField("Год выпуска", blank=True, null=True,
                                       validators=[MinValueValidator(
                                           limit_value=1885)])
    cover = models.ImageField(
        "Постер", upload_to='covers/', blank=True, null=True)
    description = models.TextField("Описание", blank=True, null=True)
    people = models.ManyToManyField(Person, verbose_name="Актеры")
    kinopoisk_id = models.PositiveIntegerField(
        "Kinopoisk ID", blank=True, null=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Фильм"
        verbose_name_plural = "Фильмы"

    def __str__(self):
        return self.name


class Trailer(MyModel):
    """
    Трейлер фильма.
    У одного фильма может быть много трейлеров (разные языки, версии).
    """    
    film = models.ForeignKey(
        Film,
        on_delete=models.PROTECT,   # фильм с трейлерами удалить нельзя
        related_name="trailers",
        verbose_name="Фильм",
    )
    language = models.CharField(
        "Язык (код)",
        max_length=50,
        validators=[LANGUAGE_CODE_VALIDATOR],
        help_text="Код языка: ru, en, ru-RU.",
    )
    file = models.FileField(
        "Видеофайл",
        upload_to="trailers/",
        validators=[VIDEO_FILE_VALIDATOR],
        help_text="Форматы: mp4, webm, ogv.",
    )

    class Meta:
        ordering = ["film", "language"]
        verbose_name = "Трейлер"
        verbose_name_plural = "Трейлеры"

    def __str__(self):
        return f"{self.film.name} — трейлер ({self.language})"

    def clean(self):
        super().clean()
        if not self.pk or not self.film_id:
            return
        bad = (
            Replica.objects
            .filter(subtitle__trailer=self, character__isnull=False)
            .exclude(character__film_id=self.film_id)
        )
        if bad.exists():
            raise ValidationError({
                "film": "Нельзя перенести трейлер в другой фильм: "
                        "в его субтитрах есть реплики персонажей из прежнего фильма."
            })

class Character(MyModel):
    """
    Персонаж фильма.
    Связывает фильм, имя персонажа, актёра и (опционально) актёра озвучки.
    Реплики субтитров потом можно привязать к конкретному персонажу.
    """
    film = models.ForeignKey(
        Film,
        on_delete=models.CASCADE,
        related_name="characters",         # film.characters.all()
        verbose_name="Фильм",
    )
    name = models.CharField("Имя персонажа", max_length=200)
    photo = models.ImageField(
        "Фото персонажа",
        upload_to="characters/",
        blank=True,
        null=True,
    )
    actor = models.ForeignKey(
        Person,
        on_delete=models.SET_NULL,         # удалили персону -> персонаж остаётся, но без актёра
        null=True,
        blank=True,
        related_name="played_characters",  # person.played_characters.all()
        verbose_name="Актёр",
    )
    voice_actor = models.ForeignKey(
        Person,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="voiced_characters",  # person.voiced_characters.all()
        verbose_name="Актёр озвучки",
    )

    class Meta:
        ordering = ["film", "name"]
        verbose_name = "Персонаж"
        verbose_name_plural = "Персонажи"

    def __str__(self):
        return f"{self.name} ({self.film.name})"

    def clean(self):
        super().clean()

        # 1. Актёр и актёр озвучки должны быть в списке «Актеры» этого фильма
        if self.film_id:
            allowed_ids = set(self.film.people.values_list("id", flat=True))
            # Учитываем актёров, выбранных в этой же форме (POST)
            allowed_ids |= set(getattr(self, "_extra_allowed_people_ids", set()))

            if self.actor_id and self.actor_id not in allowed_ids:
                raise ValidationError({
                    "actor": "Можно выбрать только актёра из поля «Актеры» этого фильма."
                })
            if self.voice_actor_id and self.voice_actor_id not in allowed_ids:
                raise ValidationError({
                    "voice_actor": "Можно выбрать только актёра озвучки из поля «Актеры» этого фильма."
                })

        # 2. Нельзя переносить персонажа в другой фильм, если у него есть реплики
        if self.pk and self.film_id:
            bad = (
                Replica.objects
                .filter(character=self)
                .exclude(subtitle__trailer__film_id=self.film_id)
            )
            if bad.exists():
                raise ValidationError({
                    "film": "Нельзя перенести персонажа в другой фильм: "
                            "он используется в репликах трейлеров прежнего фильма."
                })
                    

class TrailerSubtitle(MyModel):
    """
    Дорожка субтитров к конкретному трейлеру.
    Один трейлер может иметь несколько дорожек: RU, EN, для слабослышащих и т.д.
    """
    FORMAT_CHOICES = [
        ("srt", "SRT"),
        ("vtt", "WebVTT"),
        ("ass", "ASS/SSA"),
    ]

    trailer = models.ForeignKey(
        Trailer,
        on_delete=models.CASCADE,
        related_name="subtitles",
        verbose_name="Трейлер",
    )
    language = models.CharField(
        "Язык (код)",
        max_length=50,
        validators=[LANGUAGE_CODE_VALIDATOR],
        help_text="Код языка: ru, en, ru-RU.",
    )
    label = models.CharField("Название дорожки", max_length=200, blank=True)
    format = models.CharField(
        "Формат",
        max_length=10,
        choices=FORMAT_CHOICES,
        default="srt",
    )
    is_default = models.BooleanField("По умолчанию", default=False)
    is_active = models.BooleanField("Активна", default=True)

    class Meta:
        ordering = ["trailer", "-is_default", "language"]
        verbose_name = "Дорожка субтитров"
        verbose_name_plural = "Дорожки субтитров"
        constraints = [
            models.UniqueConstraint(
                fields=["trailer", "language"],
                condition=Q(is_default=True),
                name="uniq_default_subtitle_per_trailer_language",
            ),
        ]

    def save(self, *args, **kwargs):
        # Если эта дорожка стала «по умолчанию»,
        # снимаем флаг у остальных дорожек этого же трейлера и языка.
        if self.is_default:
            TrailerSubtitle.objects.filter(
                trailer=self.trailer,
                language=self.language,
                is_default=True,
            ).exclude(pk=self.pk).update(is_default=False)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.trailer} — {self.label or self.language} ({self.format})"

    def clean(self):
        super().clean()

        if self.is_default and not self.is_active:
            raise ValidationError({
                "is_default": "Дорожка по умолчанию должна быть активна."
            })

        if self.pk and self.trailer_id:
            bad = (
                Replica.objects
                .filter(subtitle=self, character__isnull=False)
                .exclude(character__film_id=self.trailer.film_id)
            )
            if bad.exists():
                raise ValidationError({
                    "trailer": "Нельзя привязать дорожку к трейлеру другого фильма: "
                               "в репликах есть персонажи прежнего фильма."
                })

    def _format_time(self, value, separator=","):
        """
        Превращает datetime.time в строку таймкода.
        SRT использует запятую: 00:01:23,450
        WebVTT использует точку: 00:01:23.450
        """
        milliseconds = value.microsecond // 1000
        return (
            f"{value.hour:02d}:{value.minute:02d}:{value.second:02d}"
            f"{separator}{milliseconds:03d}"
        )

    def to_srt(self):
        """Сгенерировать содержимое файла .srt из реплик."""
        lines = []
        replicas = self.replicas.select_related("character").order_by("time_start")
        for index, replica in enumerate(replicas, start=1):
            start = self._format_time(replica.time_start, ",")
            end = self._format_time(replica.time_end, ",")
            lines.append(str(index))
            lines.append(f"{start} --> {end}")
            # Если указан персонаж — выводим его имя отдельной строкой
            if replica.character:
                lines.append(replica.character.name)
            lines.append(replica.text)
            lines.append("")
        return "\n".join(lines)

    @staticmethod
    def _color_class(color):
        """CSS-класс для цвета: #FF0000 -> c_FF0000"""
        return "c_" + color.lstrip("#").upper()

    @staticmethod
    def _font_class(font):
        """Безопасный CSS-класс для шрифта."""
        import re
        safe = re.sub(r"[^A-Za-z0-9_-]", "_", font)
        return "f_" + safe

    @staticmethod
    def _font_css(font):
        """CSS-значение font-family."""
        generic = {"sans-serif", "serif", "monospace", "cursive", "fantasy"}
        if font in generic:
            return font
        return f"'{font}', sans-serif"

    def to_vtt(self):
        """
        Сгенерировать содержимое .vtt (WebVTT) из реплик
        с учётом color, font и имени персонажа.
        """
        replicas = list(
            self.replicas.select_related("character").order_by("time_start")
        )
        lines = ["WEBVTT", ""]

        # 1. Собираем CSS-правила ::cue
        styles = [
            "::cue(.voice) { color: #AAAAAA; font-style: italic; }",
        ]
        seen = set()
        for replica in replicas:
            if replica.color:
                cls = self._color_class(replica.color)
                if cls not in seen:
                    seen.add(cls)
                    styles.append(f"::cue(.{cls}) {{ color: {replica.color}; }}")
            if replica.font:
                cls = self._font_class(replica.font)
                if cls not in seen:
                    seen.add(cls)
                    styles.append(
                        f"::cue(.{cls}) {{ font-family: {self._font_css(replica.font)}; }}"
                    )

        lines.append("STYLE")
        lines.extend(styles)
        lines.append("")

        # 2. Сами реплики
        for replica in replicas:
            start = self._format_time(replica.time_start, ".")
            end = self._format_time(replica.time_end, ".")
            lines.append(f"{start} --> {end}")

            # Имя персонажа — отдельной строкой, если указан
            if replica.character:
                name = html.escape(replica.character.name, quote=False)
                lines.append(f"<c.voice>{name}</c>")

            text = html.escape(replica.text, quote=False)
            classes = []
            if replica.color:
                classes.append(self._color_class(replica.color))
            if replica.font:
                classes.append(self._font_class(replica.font))
            if classes:
                text = f"<c.{'.'.join(classes)}>{text}</c>"

            lines.append(text)
            lines.append("")

        return "\n".join(lines)

class Replica(MyModel):
    """
    Одна реплика (строка) субтитров с таймкодами и оформлением.
    """
    subtitle = models.ForeignKey(
        TrailerSubtitle,
        on_delete=models.CASCADE,
        related_name="replicas",
        verbose_name="Дорожка субтитров",
    )
    character = models.ForeignKey(
        Character,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="replicas",
        verbose_name="Персонаж",
    )
    text = models.CharField("Текст реплики", max_length=1000)
    time_start = models.TimeField("Время начала")
    time_end = models.TimeField("Время окончания")

    # Цвет: любой HEX (#RGB или #RRGGBB), проверяется валидатором
    color = models.CharField(
        "Цвет",
        max_length=7,
        blank=True,
        default="",
        validators=[HEX_COLOR_VALIDATOR],
        help_text="HEX-цвет, например #FF0000. Пусто — по умолчанию.",
    )

    # Шрифт: только из списка разрешённых
    font = models.CharField(
        "Шрифт",
        max_length=50,
        choices=FONT_CHOICES,
        blank=True,
        default="",
    )

    class Meta:
        ordering = ["subtitle", "time_start"]
        verbose_name = "Реплика"
        verbose_name_plural = "Реплики"

    @staticmethod
    def _normalize_hex(color):
        """#abc -> #AABBCC, чтобы классы не дублировались."""
        if not color:
            return ""
        c = color.strip()
        if len(c) == 4:  # #RGB -> #RRGGBB
            c = "#" + "".join(ch * 2 for ch in c[1:])
        return c.upper()

    def clean(self):
        super().clean()

        # 1. Время окончания позже начала
        if self.time_start and self.time_end and self.time_start >= self.time_end:
            raise ValidationError({
                "time_end": "Время окончания должно быть позже времени начала."
            })

        # 2. Персонаж из того же фильма, что и трейлер
        if self.character and self.subtitle and self.subtitle.trailer:
            if self.character.film_id != self.subtitle.trailer.film_id:
                raise ValidationError({
                    "character": "Персонаж должен относиться к тому же фильму, что и трейлер."
                })

        # 3. Нормализация цвета (#abc -> #AABBCC)
        if self.color:
            self.color = self._normalize_hex(self.color)

        # 4. Текст не пустой и не из пробелов
        if self.text is not None and not self.text.strip():
            raise ValidationError({
                "text": "Текст реплики не может быть пустым."
            })

        # 5. Пересечение по времени с другими репликами этой дорожки
        if (
            self.subtitle_id
            and self.time_start
            and self.time_end
            and not getattr(self, "_skip_overlap_check", False)
        ):
            qs = Replica.objects.filter(subtitle_id=self.subtitle_id)
            if self.pk:
                qs = qs.exclude(pk=self.pk)
            conflict = (
                qs.filter(
                    time_start__lt=self.time_end,
                    time_end__gt=self.time_start,
                )
                .order_by("time_start")
                .first()
            )
            if conflict:
                raise ValidationError({
                    "time_start": f"Пересекается по времени с репликой #{conflict.pk} "
                                  f"({conflict.time_start}–{conflict.time_end})."
                })
