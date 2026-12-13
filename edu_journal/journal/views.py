import csv

from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from .decorators import student_required, teacher_required
from .forms import (
    AttendanceForm,
    LessonAttendanceForm,
    LessonFilterForm,
    PeriodForm,
    RegisterForm,
)
from .models import Attendance, Group, Lesson, Student


def index(request):
    return render(request, 'journal/index.html', {
        'welcome': 'Добро пожаловать в систему!',
    })


def about(request):
    return render(request, 'journal/about.html')


def contacts(request):
    return render(request, 'journal/contacts.html')


def register(request):
    if request.user.is_authenticated:
        return redirect('home')
    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                user = form.save()
                group = form.cleaned_data.get('group')
                if group:
                    Student.objects.create(
                        name=user.get_full_name() or user.username,
                        group=group,
                        user_profile=user,
                    )
            login(request, user)
            return redirect('home')
    else:
        form = RegisterForm()
    return render(request, 'journal/register.html', {'form': form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect('home')
    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
    else:
        form = AuthenticationForm(request)
    for field in form.fields.values():
        field.widget.attrs.setdefault('class', 'form-control')
    if request.method == 'POST' and form.is_valid():
        login(request, form.get_user())
        return redirect('home')
    return render(request, 'journal/login.html', {'form': form})


def logout_view(request):
    if request.method == 'POST':
        logout(request)
    return redirect('home')


@teacher_required
def add_attendance(request):
    """Совместимость со старой формой отметок без Lesson."""
    teacher = request.user.teacher_profile
    if request.method == 'POST':
        form = AttendanceForm(request.POST, teacher=teacher)
        if form.is_valid():
            record = form.save(commit=False)
            record.lesson = None
            record.changed_by = request.user
            try:
                record.full_clean()
                record.save()
            except ValidationError as error:
                form.add_error(None, error)
            else:
                return redirect('attendance_list')
    else:
        form = AttendanceForm(teacher=teacher)
    return render(request, 'journal/add_attendance.html', {'form': form})


@teacher_required
def attendance_list(request):
    teacher = request.user.teacher_profile
    # Архивные строки без Lesson не имеют признака принадлежности преподавателю,
    # поэтому в персональном списке не показываются.
    records = (
        Attendance.objects.filter(lesson__teacher=teacher)
        .select_related('student', 'student__group', 'lesson', 'status')
        .order_by('-date', '-pk')
    )
    page_obj = Paginator(records, 20).get_page(request.GET.get('page'))
    return render(request, 'journal/attendance_list.html', {
        'page_obj': page_obj,
        'records': page_obj,
    })


@login_required
def profile(request):
    if request.user.is_teacher() or not request.user.is_student():
        raise PermissionDenied
    return render(request, 'journal/profile.html', {
        'student': request.user.student_profile,
    })


@student_required
def my_attendance(request):
    records = (
        Attendance.objects.filter(student__user_profile=request.user)
        .select_related('lesson__subject', 'status')
        .order_by('-date', '-pk')
    )
    page_obj = Paginator(records, 15).get_page(request.GET.get('page'))
    return render(request, 'journal/student_attendance.html', {
        'page_obj': page_obj,
    })


@teacher_required
def attendance_stats(request):
    teacher = request.user.teacher_profile
    filter_params = request.GET.copy()
    filter_params.pop('page', None)
    has_filter = bool(filter_params)
    form = PeriodForm(filter_params if has_filter else None)

    if has_filter and not form.is_valid():
        return render(request, 'journal/stats.html', {
            'rows': [],
            'form': form,
        })

    teacher_attendance = Q(attendance__lesson__teacher=teacher)
    if has_filter:
        teacher_attendance &= Q(attendance__date__range=(
            form.cleaned_data['start'],
            form.cleaned_data['end'],
        ))

    students = (
        Student.objects.filter(group__lessons__teacher=teacher)
        .distinct()
        .select_related('group')
        .annotate(
            total=Count('attendance', filter=teacher_attendance, distinct=True),
            attended=Count(
                'attendance',
                filter=teacher_attendance & Q(attendance__present=True),
                distinct=True,
            ),
            absences=Count(
                'attendance',
                filter=teacher_attendance & Q(attendance__present=False),
                distinct=True,
            ),
        )
        .order_by('-absences', 'name', 'pk')
    )
    rows = [
        {
            'student': student,
            'total': student.total,
            'attended': student.attended,
            'absences': student.absences,
            'percent': round(student.attended * 100 / student.total, 1)
            if student.total else None,
        }
        for student in students
    ]
    return render(request, 'journal/stats.html', {
        'rows': rows,
        'form': form,
    })


@teacher_required
def group_stats(request):
    teacher = request.user.teacher_profile
    groups = (
        Group.objects.filter(lessons__teacher=teacher)
        .distinct()
        .annotate(
            student_count=Count('student', distinct=True),
            present_count=Count(
                'student__attendance',
                filter=Q(
                    student__attendance__lesson__teacher=teacher,
                    student__attendance__present=True,
                ),
                distinct=True,
            ),
        )
        .order_by('name', 'pk')
    )
    return render(request, 'journal/group_stats.html', {'groups': groups})


@teacher_required
def absentees(request):
    teacher = request.user.teacher_profile
    students = (
        Student.objects.filter(group__lessons__teacher=teacher)
        .distinct()
        .annotate(absences=Count(
            'attendance',
            filter=Q(
                attendance__lesson__teacher=teacher,
                attendance__present=False,
            ),
            distinct=True,
        ))
        .filter(absences__gt=5)
        .order_by('-absences', 'name', 'pk')
    )
    return render(request, 'journal/absentees.html', {'students': students})


@teacher_required
def teacher_panel(request):
    return redirect('teacher_groups')


@teacher_required
def teacher_groups(request):
    teacher = request.user.teacher_profile
    groups = (
        Group.objects.filter(lessons__teacher=teacher)
        .distinct()
        .order_by('name', 'pk')
    )
    page_obj = Paginator(groups, 10).get_page(request.GET.get('page'))
    return render(request, 'journal/teacher_groups.html', {
        'page_obj': page_obj,
    })


@teacher_required
def teacher_group_students(request, group_id):
    teacher = request.user.teacher_profile
    allowed_groups = Group.objects.filter(lessons__teacher=teacher).distinct()
    group = get_object_or_404(allowed_groups, pk=group_id)
    students = (
        Student.objects.filter(group=group)
        .select_related('user_profile')
        .order_by('name', 'pk')
    )
    page_obj = Paginator(students, 20).get_page(request.GET.get('page'))
    return render(request, 'journal/teacher_group_students.html', {
        'group': group,
        'page_obj': page_obj,
    })


@teacher_required
def teacher_lessons(request):
    teacher = request.user.teacher_profile
    form = LessonFilterForm(
        request.GET if request.GET else None,
        teacher=teacher,
    )
    lessons = (
        Lesson.objects.filter(teacher=teacher)
        .select_related('group', 'subject', 'lesson_type', 'period')
    )
    if form.is_bound:
        if form.is_valid():
            if form.cleaned_data.get('subject'):
                lessons = lessons.filter(subject=form.cleaned_data['subject'])
            if form.cleaned_data.get('period'):
                lessons = lessons.filter(period=form.cleaned_data['period'])
        else:
            lessons = lessons.none()

    page_obj = Paginator(lessons.order_by('-date', 'pk'), 15).get_page(
        request.GET.get('page')
    )
    query_params = request.GET.copy()
    query_params.pop('page', None)
    return render(request, 'journal/teacher_lessons.html', {
        'page_obj': page_obj,
        'form': form,
        'query_params': query_params.urlencode(),
    })


@teacher_required
def teacher_lesson_attendance(request, lesson_id):
    lesson = get_object_or_404(
        Lesson.objects.select_related('group', 'subject'),
        pk=lesson_id,
        teacher=request.user.teacher_profile,
    )
    records = (
        Attendance.objects.filter(lesson=lesson)
        .select_related('student', 'status')
        .order_by('student__name', 'pk')
    )
    page_obj = Paginator(records, 30).get_page(request.GET.get('page'))
    return render(request, 'journal/teacher_lesson_attendance.html', {
        'lesson': lesson,
        'page_obj': page_obj,
    })


@teacher_required
def lesson_attendance_add(request, lesson_id):
    lesson = get_object_or_404(
        Lesson.objects.select_related('group', 'subject'),
        pk=lesson_id,
        teacher=request.user.teacher_profile,
    )
    if request.method == 'POST':
        form = LessonAttendanceForm(request.POST, lesson=lesson)
        if form.is_valid():
            record = form.save(commit=False)
            record.lesson = lesson
            record.date = lesson.date
            record.changed_by = request.user
            try:
                with transaction.atomic():
                    record.full_clean()
                    record.save()
            except ValidationError as error:
                form.add_error(None, error)
            except IntegrityError:
                form.add_error(
                    None,
                    'Отметка для этого студента и занятия уже существует. '
                    'Обновите страницу и проверьте список.',
                )
            else:
                return redirect('teacher_lesson_attendance', lesson_id=lesson.pk)
    else:
        form = LessonAttendanceForm(lesson=lesson)
    return render(request, 'journal/lesson_attendance_add.html', {
        'form': form,
        'lesson': lesson,
    })


@teacher_required
def attendance_report(request):
    teacher = request.user.teacher_profile
    rows = (
        Attendance.objects.filter(
            lesson__teacher=teacher,
            present=False,
        )
        .values('lesson__subject__name', 'lesson__group__name')
        .annotate(absences=Count('pk', distinct=True))
        .order_by(
            '-absences',
            'lesson__subject__name',
            'lesson__group__name',
        )
    )
    return render(request, 'journal/attendance_report.html', {'rows': rows})


def _safe_csv_cell(value):
    """Защита CSV от формул, начинающихся с =, +, - или @."""
    value = '' if value is None else str(value)
    probe = value.lstrip('\ufeff').lstrip()
    if probe.startswith(('=', '+', '-', '@')):
        return "'" + value
    return value


@teacher_required
def attendance_export_csv(request):
    teacher = request.user.teacher_profile
    records = (
        Attendance.objects.filter(lesson__teacher=teacher)
        .select_related('student', 'student__group', 'lesson__subject')
        .order_by('date', 'student__name', 'pk')
    )
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="attendance.csv"'
    response.write('\ufeff')
    writer = csv.writer(response, quoting=csv.QUOTE_ALL)
    writer.writerow([
        'Студент',
        'Группа',
        'Дисциплина',
        'Дата',
        'Присутствовал',
    ])
    for record in records:
        writer.writerow([
            _safe_csv_cell(record.student.name),
            _safe_csv_cell(record.student.group.name),
            _safe_csv_cell(record.lesson.subject.name),
            record.date.strftime('%d.%m.%Y'),
            'Да' if record.present else 'Нет',
        ])
    return response
