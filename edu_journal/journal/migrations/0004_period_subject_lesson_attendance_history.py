"""Добавляет учебные сущности, историю и новые ограничения посещаемости.

Существующие профили без user_profile получают отдельные неактивные учётные
записи. Это позволяет сохранить строки и безопасно сделать OneToOneField
обязательным без общего default для нескольких профилей.
"""

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone
import simple_history.models


def _create_missing_profile_users(apps, schema_editor):
    User = apps.get_model(*settings.AUTH_USER_MODEL.split('.'))
    Student = apps.get_model('journal', 'Student')
    Teacher = apps.get_model('journal', 'Teacher')
    database = schema_editor.connection.alias

    def create_user_for(profile, prefix):
        base_username = f'{prefix}_{profile.pk}'
        username = base_username
        suffix = 1
        while User.objects.using(database).filter(username=username).exists():
            username = f'{base_username}_{suffix}'
            suffix += 1

        user = User.objects.using(database).create(
            username=username,
            first_name=(getattr(profile, 'name', '') or username)[:150],
            password=make_password(None),
            is_active=False,
            is_staff=False,
            is_superuser=False,
        )
        profile.user_profile_id = user.pk
        profile.save(using=database, update_fields=['user_profile'])

    for profile in Student.objects.using(database).filter(user_profile__isnull=True).iterator():
        create_user_for(profile, 'student_legacy')

    for profile in Teacher.objects.using(database).filter(user_profile__isnull=True).iterator():
        create_user_for(profile, 'teacher_legacy')


def _reverse_profile_users(apps, schema_editor):
    # Созданные учётные записи могут быть изменены администратором после миграции.
    # Поэтому обратная миграция намеренно не удаляет их и не рискует потерять данные.
    pass


def _history_fk(to, verbose_name):
    return models.ForeignKey(
        blank=True,
        db_constraint=False,
        null=True,
        on_delete=django.db.models.deletion.DO_NOTHING,
        related_name='+',
        to=to,
        verbose_name=verbose_name,
    )


def _history_char(max_length, verbose_name, *, blank=False, null=False, db_index=False):
    kwargs = {'max_length': max_length, 'verbose_name': verbose_name}
    if blank:
        kwargs['blank'] = True
    if null:
        kwargs['null'] = True
    if db_index:
        kwargs['db_index'] = True
    return models.CharField(**kwargs)


def _history_date(verbose_name, *, blank=False, null=False):
    kwargs = {'verbose_name': verbose_name}
    if blank:
        kwargs['blank'] = True
    if null:
        kwargs['null'] = True
    return models.DateField(**kwargs)


def _history_boolean(verbose_name, default):
    return models.BooleanField(default=default, verbose_name=verbose_name)


def _history_datetime(verbose_name, *, blank=False, null=False, default=None, editable=True):
    kwargs = {'verbose_name': verbose_name}
    if blank:
        kwargs['blank'] = True
    if null:
        kwargs['null'] = True
    if default is not None:
        kwargs['default'] = default
    if not editable:
        kwargs['editable'] = False
    return models.DateTimeField(**kwargs)


def _historical_fields(fields):
    """Build the standard nullable snapshot columns used by simple-history."""
    return [
        ('id', models.BigIntegerField(
            auto_created=True, blank=True, db_index=True, verbose_name='ID'
        )),
        *fields,
        ('history_id', models.AutoField(primary_key=True, serialize=False)),
        ('history_date', models.DateTimeField(db_index=True)),
        ('history_change_reason', models.CharField(max_length=100, null=True)),
        ('history_type', models.CharField(
            choices=[('+', 'Created'), ('~', 'Changed'), ('-', 'Deleted')],
            max_length=1,
        )),
        ('history_user', models.ForeignKey(
            null=True,
            on_delete=django.db.models.deletion.SET_NULL,
            related_name='+',
            to=settings.AUTH_USER_MODEL,
        )),
    ]


def _historical_model(name, verbose_name, verbose_name_plural, fields):
    return migrations.CreateModel(
        name=name,
        fields=_historical_fields(fields),
        options={
            'verbose_name': verbose_name,
            'verbose_name_plural': verbose_name_plural,
            'ordering': ('-history_date', '-history_id'),
            'get_latest_by': ('history_date', 'history_id'),
        },
        bases=(simple_history.models.HistoricalChanges, models.Model),
    )


class Migration(migrations.Migration):
    dependencies = [
        ('journal', '0003_teacher_and_model_verbose_names'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Period',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=200, unique=True, verbose_name='Название периода')),
                ('date_start', models.DateField(blank=True, null=True, verbose_name='Начало')),
                ('date_end', models.DateField(blank=True, null=True, verbose_name='Окончание')),
                ('term', models.CharField(blank=True, max_length=2, verbose_name='Номер семестра')),
            ],
            options={
                'verbose_name': 'Учебный период',
                'verbose_name_plural': 'Учебные периоды',
                'ordering': ['-date_start', 'name'],
            },
        ),
        migrations.CreateModel(
            name='Subject',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=200, unique=True, verbose_name='Название дисциплины')),
            ],
            options={
                'verbose_name': 'Дисциплина',
                'verbose_name_plural': 'Дисциплины',
                'ordering': ['name'],
            },
        ),
        migrations.CreateModel(
            name='LessonType',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=100, unique=True, verbose_name='Тип занятия')),
            ],
            options={
                'verbose_name': 'Тип занятия',
                'verbose_name_plural': 'Типы занятий',
            },
        ),
        migrations.CreateModel(
            name='AttendanceStatus',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=100, unique=True, verbose_name='Статус')),
                ('short_name', models.CharField(max_length=30, verbose_name='Краткое название')),
            ],
            options={
                'verbose_name': 'Статус посещаемости',
                'verbose_name_plural': 'Статусы посещаемости',
                'ordering': ['name'],
            },
        ),
        migrations.AddField(
            model_name='group', name='id_group',
            field=models.CharField(blank=True, max_length=100, null=True, unique=True, verbose_name='Код группы'),
        ),
        migrations.AddField(
            model_name='group', name='year_priem',
            field=models.CharField(blank=True, max_length=4, verbose_name='Год приёма'),
        ),
        migrations.AddField(
            model_name='group', name='study_form',
            field=models.CharField(blank=True, max_length=100, verbose_name='Форма обучения'),
        ),
        migrations.AddField(
            model_name='group', name='level',
            field=models.CharField(blank=True, max_length=100, verbose_name='Уровень'),
        ),
        migrations.AddField(
            model_name='group', name='faculty',
            field=models.CharField(blank=True, max_length=200, verbose_name='Факультет'),
        ),
        migrations.AddField(
            model_name='group', name='department',
            field=models.CharField(blank=True, max_length=200, verbose_name='Подразделение'),
        ),
        migrations.AddField(
            model_name='group', name='term_number',
            field=models.CharField(blank=True, max_length=2, verbose_name='Учебный период'),
        ),
        migrations.AddField(
            model_name='group', name='semestr',
            field=models.CharField(blank=True, max_length=10, verbose_name='Семестр'),
        ),
        migrations.AddField(
            model_name='group', name='status',
            field=models.BooleanField(default=True, verbose_name='Активная группа'),
        ),
        migrations.AddField(
            model_name='student', name='last_name',
            field=models.CharField(blank=True, max_length=100, verbose_name='Фамилия'),
        ),
        migrations.AddField(
            model_name='student', name='first_name',
            field=models.CharField(blank=True, max_length=100, verbose_name='Имя'),
        ),
        migrations.AddField(
            model_name='student', name='second_name',
            field=models.CharField(blank=True, max_length=100, verbose_name='Отчество'),
        ),
        migrations.AddField(
            model_name='student', name='student_id',
            field=models.CharField(blank=True, max_length=100, verbose_name='Идентификатор студента'),
        ),
        migrations.AddField(
            model_name='student', name='id_record_book',
            field=models.CharField(blank=True, max_length=100, verbose_name='Номер зачётной книжки'),
        ),
        migrations.AddField(
            model_name='student', name='starosta',
            field=models.BooleanField(default=False, verbose_name='Староста'),
        ),
        migrations.AddField(
            model_name='student', name='expelled',
            field=models.BooleanField(default=False, verbose_name='Отчислен'),
        ),
        migrations.AddField(
            model_name='student', name='status',
            field=models.CharField(blank=True, max_length=100, verbose_name='Статус обучения'),
        ),
        migrations.AlterField(
            model_name='student', name='group',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='journal.group', verbose_name='Группа'),
        ),
        migrations.AddField(
            model_name='teacher', name='last_name',
            field=models.CharField(blank=True, max_length=100, verbose_name='Фамилия'),
        ),
        migrations.AddField(
            model_name='teacher', name='first_name',
            field=models.CharField(blank=True, max_length=100, verbose_name='Имя'),
        ),
        migrations.AddField(
            model_name='teacher', name='second_name',
            field=models.CharField(blank=True, max_length=100, verbose_name='Отчество'),
        ),
        migrations.AddField(
            model_name='teacher', name='id_teacher',
            field=models.CharField(blank=True, max_length=100, null=True, unique=True, verbose_name='Идентификатор преподавателя'),
        ),
        migrations.AddField(
            model_name='teacher', name='academic_degree',
            field=models.CharField(blank=True, max_length=200, verbose_name='Учёная степень'),
        ),
        migrations.AddField(
            model_name='teacher', name='position',
            field=models.CharField(blank=True, max_length=200, verbose_name='Должность'),
        ),
        migrations.AddField(
            model_name='teacher', name='status',
            field=models.BooleanField(default=True, verbose_name='Действующий'),
        ),
        migrations.AddField(
            model_name='teacher', name='subjects',
            field=models.ManyToManyField(blank=True, related_name='teachers', to='journal.subject', verbose_name='Дисциплины'),
        ),
        migrations.CreateModel(
            name='Lesson',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('id_lesson', models.CharField(blank=True, max_length=100, null=True, unique=True, verbose_name='ID из расписания')),
                ('topic', models.CharField(blank=True, max_length=200, verbose_name='Тема занятия')),
                ('date', models.DateField(verbose_name='Дата занятия')),
                ('status', models.BooleanField(default=False, verbose_name='Проведено')),
                ('time_create', models.DateTimeField(auto_now_add=True, verbose_name='Создано')),
                ('time_update', models.DateTimeField(auto_now=True, verbose_name='Изменено')),
                ('changed_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='modified_lessons', to=settings.AUTH_USER_MODEL, verbose_name='Последнее изменение')),
                ('group', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='lessons', to='journal.group', verbose_name='Группа')),
                ('lesson_type', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to='journal.lessontype', verbose_name='Тип')),
                ('period', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to='journal.period', verbose_name='Период')),
                ('subject', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='lessons', to='journal.subject', verbose_name='Дисциплина')),
                ('teacher', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='lessons', to='journal.teacher', verbose_name='Преподаватель')),
            ],
            options={
                'verbose_name': 'Занятие',
                'verbose_name_plural': 'Занятия',
                'ordering': ['-date', 'pk'],
            },
        ),
        migrations.AddField(
            model_name='attendance', name='lesson',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='attendance_records', to='journal.lesson', verbose_name='Занятие'),
        ),
        migrations.AddField(
            model_name='attendance', name='status',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to='journal.attendancestatus', verbose_name='Уточнённый статус'),
        ),
        migrations.AddField(
            model_name='attendance', name='time_create',
            field=models.DateTimeField(default=django.utils.timezone.now, editable=False, verbose_name='Создано'),
        ),
        migrations.AddField(
            model_name='attendance', name='time_update',
            field=models.DateTimeField(auto_now=True, blank=True, null=True, verbose_name='Изменено'),
        ),
        migrations.AddField(
            model_name='attendance', name='changed_by',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='modified_attendance', to=settings.AUTH_USER_MODEL, verbose_name='Последнее изменение'),
        ),
        migrations.AlterField(
            model_name='attendance', name='student',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='journal.student', verbose_name='Студент'),
        ),
        migrations.RunPython(_create_missing_profile_users, _reverse_profile_users),
        migrations.AlterField(
            model_name='student', name='user_profile',
            field=models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name='student_profile', to=settings.AUTH_USER_MODEL, verbose_name='Учётная запись'),
        ),
        migrations.AlterField(
            model_name='teacher', name='user_profile',
            field=models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name='teacher_profile', to=settings.AUTH_USER_MODEL, verbose_name='Учётная запись'),
        ),
        migrations.RemoveConstraint(
            model_name='attendance', name='unique_student_attendance_date',
        ),
        migrations.AddConstraint(
            model_name='attendance',
            constraint=models.UniqueConstraint(
                condition=models.Q(('lesson__isnull', True)),
                fields=('student', 'date'),
                name='unique_legacy_student_date',
            ),
        ),
        migrations.AddConstraint(
            model_name='attendance',
            constraint=models.UniqueConstraint(
                condition=models.Q(('lesson__isnull', False)),
                fields=('student', 'lesson'),
                name='unique_student_lesson',
            ),
        ),
        migrations.AlterModelOptions(
            name='group',
            options={
                'ordering': ['name'],
                'verbose_name': 'Группа',
                'verbose_name_plural': 'Группы',
            },
        ),
        migrations.AlterModelOptions(
            name='student',
            options={
                'ordering': ['name', 'pk'],
                'verbose_name': 'Студент',
                'verbose_name_plural': 'Студенты',
            },
        ),
        migrations.AlterModelOptions(
            name='teacher',
            options={
                'ordering': ['name', 'pk'],
                'verbose_name': 'Преподаватель',
                'verbose_name_plural': 'Преподаватели',
            },
        ),
        migrations.AlterModelOptions(
            name='attendance',
            options={
                'ordering': ['-date', 'student__name'],
                'verbose_name': 'Посещаемость',
                'verbose_name_plural': 'Посещаемость',
            },
        ),
        _historical_model(
            'HistoricalPeriod', 'historical Учебный период', 'historical Учебные периоды', [
                ('name', _history_char(200, 'Название периода', db_index=True)),
                ('date_start', _history_date('Начало', blank=True, null=True)),
                ('date_end', _history_date('Окончание', blank=True, null=True)),
                ('term', _history_char(2, 'Номер семестра', blank=True)),
            ]
        ),
        _historical_model(
            'HistoricalGroup', 'historical Группа', 'historical Группы', [
                ('name', _history_char(50, 'Название группы')),
                ('course', models.PositiveSmallIntegerField(blank=True, null=True, verbose_name='Курс')),
                ('id_group', _history_char(100, 'Код группы', blank=True, null=True, db_index=True)),
                ('year_priem', _history_char(4, 'Год приёма', blank=True)),
                ('study_form', _history_char(100, 'Форма обучения', blank=True)),
                ('level', _history_char(100, 'Уровень', blank=True)),
                ('faculty', _history_char(200, 'Факультет', blank=True)),
                ('department', _history_char(200, 'Подразделение', blank=True)),
                ('term_number', _history_char(2, 'Учебный период', blank=True)),
                ('semestr', _history_char(10, 'Семестр', blank=True)),
                ('status', _history_boolean('Активная группа', True)),
            ]
        ),
        _historical_model(
            'HistoricalSubject', 'historical Дисциплина', 'historical Дисциплины', [
                ('name', _history_char(200, 'Название дисциплины', db_index=True)),
            ]
        ),
        _historical_model(
            'HistoricalStudent', 'historical Студент', 'historical Студенты', [
                ('name', _history_char(100, 'ФИО студента')),
                ('birth_date', _history_date('Дата рождения', blank=True, null=True)),
                ('group', _history_fk('journal.group', 'Группа')),
                ('user_profile', _history_fk(settings.AUTH_USER_MODEL, 'Учётная запись')),
                ('last_name', _history_char(100, 'Фамилия', blank=True)),
                ('first_name', _history_char(100, 'Имя', blank=True)),
                ('second_name', _history_char(100, 'Отчество', blank=True)),
                ('student_id', _history_char(100, 'Идентификатор студента', blank=True)),
                ('id_record_book', _history_char(100, 'Номер зачётной книжки', blank=True)),
                ('starosta', _history_boolean('Староста', False)),
                ('expelled', _history_boolean('Отчислен', False)),
                ('status', _history_char(100, 'Статус обучения', blank=True)),
            ]
        ),
        _historical_model(
            'HistoricalTeacher', 'historical Преподаватель', 'historical Преподаватели', [
                ('name', _history_char(100, 'ФИО преподавателя')),
                ('user_profile', _history_fk(settings.AUTH_USER_MODEL, 'Учётная запись')),
                ('last_name', _history_char(100, 'Фамилия', blank=True)),
                ('first_name', _history_char(100, 'Имя', blank=True)),
                ('second_name', _history_char(100, 'Отчество', blank=True)),
                ('id_teacher', _history_char(100, 'Идентификатор преподавателя', blank=True, null=True, db_index=True)),
                ('academic_degree', _history_char(200, 'Учёная степень', blank=True)),
                ('position', _history_char(200, 'Должность', blank=True)),
                ('status', _history_boolean('Действующий', True)),
            ]
        ),
        _historical_model(
            'HistoricalLessonType', 'historical Тип занятия', 'historical Типы занятий', [
                ('name', _history_char(100, 'Тип занятия', db_index=True)),
            ]
        ),
        _historical_model(
            'HistoricalLesson', 'historical Занятие', 'historical Занятия', [
                ('id_lesson', _history_char(100, 'ID из расписания', blank=True, null=True, db_index=True)),
                ('group', _history_fk('journal.group', 'Группа')),
                ('subject', _history_fk('journal.subject', 'Дисциплина')),
                ('teacher', _history_fk('journal.teacher', 'Преподаватель')),
                ('lesson_type', _history_fk('journal.lessontype', 'Тип')),
                ('period', _history_fk('journal.period', 'Период')),
                ('topic', _history_char(200, 'Тема занятия', blank=True)),
                ('date', _history_date('Дата занятия')),
                ('status', _history_boolean('Проведено', False)),
                ('time_create', _history_datetime('Создано', blank=True, editable=False)),
                ('time_update', _history_datetime('Изменено', blank=True, editable=False)),
                ('changed_by', _history_fk(settings.AUTH_USER_MODEL, 'Последнее изменение')),
            ]
        ),
        _historical_model(
            'HistoricalAttendanceStatus', 'historical Статус посещаемости', 'historical Статусы посещаемости', [
                ('name', _history_char(100, 'Статус', db_index=True)),
                ('short_name', _history_char(30, 'Краткое название')),
            ]
        ),
        _historical_model(
            'HistoricalAttendance', 'historical Посещаемость', 'historical Посещаемость', [
                ('student', _history_fk('journal.student', 'Студент')),
                ('date', _history_date('Дата занятия')),
                ('present', _history_boolean('Присутствовал', True)),
                ('lesson', _history_fk('journal.lesson', 'Занятие')),
                ('status', _history_fk('journal.attendancestatus', 'Уточнённый статус')),
                ('time_create', _history_datetime('Создано', default=django.utils.timezone.now, editable=False)),
                ('time_update', _history_datetime('Изменено', blank=True, null=True, editable=False)),
                ('changed_by', _history_fk(settings.AUTH_USER_MODEL, 'Последнее изменение')),
            ]
        ),
    ]
