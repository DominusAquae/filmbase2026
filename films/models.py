from django.db import models
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
import datetime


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
        on_delete=models.CASCADE,          # удалили фильм -> удалятся его трейлеры
        related_name="trailers",           # film.trailers.all()
        verbose_name="Фильм",
    )
    language = models.CharField("Язык", max_length=50)
    file = models.FileField(
        "Видеофайл",
        upload_to="trailers/",             # файлы попадут в MEDIA_ROOT/trailers/
    )

    class Meta:
        ordering = ["film", "language"]
        verbose_name = "Трейлер"
        verbose_name_plural = "Трейлеры"

    def __str__(self):
        return f"{self.film.name} — трейлер ({self.language})"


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
        related_name="subtitles",          # trailer.subtitles.all()
        verbose_name="Трейлер",
    )
    language = models.CharField("Язык", max_length=50)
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

    def __str__(self):
        return f"{self.trailer} — {self.label or self.language} ({self.format})"


class Replica(MyModel):
    """
    Одна реплика (строка) субтитров с таймкодами и оформлением.
    """
    subtitle = models.ForeignKey(
        TrailerSubtitle,
        on_delete=models.CASCADE,
        related_name="replicas",           # subtitle.replicas.all()
        verbose_name="Дорожка субтитров",
    )
    character = models.ForeignKey(
        Character,
        on_delete=models.SET_NULL,         # удалили персонажа -> реплика остаётся
        null=True,
        blank=True,
        related_name="replicas",           # character.replicas.all()
        verbose_name="Персонаж",
    )
    text = models.CharField("Текст реплики", max_length=1000)
    time_start = models.TimeField("Время начала")
    time_end = models.TimeField("Время окончания")
    color = models.CharField("Цвет", max_length=32, blank=True, null=True)
    font = models.CharField("Шрифт", max_length=100, blank=True, null=True)

    class Meta:
        ordering = ["subtitle", "time_start"]
        verbose_name = "Реплика"
        verbose_name_plural = "Реплики"

    def clean(self):
        """
        Валидация на уровне модели:
        конец реплики должен быть позже начала.
        Вызывается в админке/формах через full_clean().
        """
        super().clean()
        if self.time_start and self.time_end and self.time_start >= self.time_end:
            raise ValidationError({
                "time_end": "Время окончания должно быть позже времени начала."
            })

    def __str__(self):
        return f"[{self.time_start}–{self.time_end}] {self.text[:50]}"
