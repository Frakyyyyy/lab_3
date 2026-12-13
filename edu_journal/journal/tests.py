import csv
import io

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from .forms import LessonAttendanceForm
from .models import (
    Attendance,
    AttendanceStatus,
    Group,
    Lesson,
    Period,
    Student,
    Subject,
    Teacher,
    User,
)
from .views import _safe_csv_cell


class Lab3BaseTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.teacher_user = User.objects.create_user(
            username='teacher1', password='test-pass-123'
        )
        cls.other_teacher_user = User.objects.create_user(
            username='teacher2', password='test-pass-123'
        )
        cls.student_user = User.objects.create_user(
            username='student1', password='test-pass-123'
        )
        cls.other_student_user = User.objects.create_user(
            username='student2', password='test-pass-123'
        )

        cls.teacher = Teacher.objects.create(
            name='Преподаватель 1', user_profile=cls.teacher_user
        )
        cls.other_teacher = Teacher.objects.create(
            name='Преподаватель 2', user_profile=cls.other_teacher_user
        )
        cls.group = Group.objects.create(name='Группа А')
        cls.other_group = Group.objects.create(name='Группа Б')
        cls.student = Student.objects.create(
            name='Студент А', group=cls.group, user_profile=cls.student_user
        )
        cls.other_student = Student.objects.create(
            name='Студент Б', group=cls.other_group,
            user_profile=cls.other_student_user,
        )
        cls.subject = Subject.objects.create(name='Математика')
        cls.other_subject = Subject.objects.create(name='Физика')
        cls.period = Period.objects.create(name='Осенний семестр')
        cls.other_period = Period.objects.create(name='Весенний семестр')
        cls.teacher.subjects.add(cls.subject)
        cls.other_teacher.subjects.add(cls.other_subject)
        cls.lesson = Lesson.objects.create(
            group=cls.group,
            subject=cls.subject,
            teacher=cls.teacher,
            period=cls.period,
            date='2026-12-01',
        )
        cls.other_lesson = Lesson.objects.create(
            group=cls.other_group,
            subject=cls.other_subject,
            teacher=cls.other_teacher,
            period=cls.other_period,
            date='2026-12-02',
        )
        cls.status = AttendanceStatus.objects.create(
            name='Уважительная причина', short_name='УП'
        )
        cls.own_record = Attendance.objects.create(
            student=cls.student,
            lesson=cls.lesson,
            date=cls.lesson.date,
            present=False,
            status=cls.status,
        )
        cls.foreign_record = Attendance.objects.create(
            student=cls.other_student,
            lesson=cls.other_lesson,
            date=cls.other_lesson.date,
            present=False,
        )


class Lab3AccessTests(Lab3BaseTestCase):
    def test_guest_is_redirected_from_role_pages(self):
        for route in (
            'student_attendance',
            'teacher_lessons',
            'attendance_export_csv',
        ):
            with self.subTest(route=route):
                response = self.client.get(reverse(route))
                self.assertEqual(response.status_code, 302)

    def test_student_sees_only_own_attendance(self):
        self.client.force_login(self.student_user)
        response = self.client.get(reverse('student_attendance'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context['page_obj'].object_list), [self.own_record])
        self.assertContains(response, 'Математика')
        self.assertNotContains(response, 'Физика')

    def test_student_cannot_open_teacher_pages(self):
        self.client.force_login(self.student_user)
        response = self.client.get(reverse('teacher_lessons'))
        self.assertEqual(response.status_code, 403)

    def test_teacher_cannot_open_student_page(self):
        self.client.force_login(self.teacher_user)
        response = self.client.get(reverse('student_attendance'))
        self.assertEqual(response.status_code, 403)

    def test_staff_without_teacher_profile_is_not_treated_as_teacher(self):
        staff_user = User.objects.create_user(
            username='staff_without_teacher',
            password='test-pass-123',
            is_staff=True,
        )
        self.client.force_login(staff_user)
        response = self.client.get(reverse('teacher_groups'))
        self.assertEqual(response.status_code, 403)

    def test_teacher_cannot_open_foreign_group_or_lesson(self):
        self.client.force_login(self.teacher_user)
        response = self.client.get(
            reverse('teacher_group_students', args=[self.other_group.pk])
        )
        self.assertEqual(response.status_code, 404)
        response = self.client.get(
            reverse('teacher_lesson_attendance', args=[self.other_lesson.pk])
        )
        self.assertEqual(response.status_code, 404)
        response = self.client.get(
            reverse('lesson_attendance_add', args=[self.other_lesson.pk])
        )
        self.assertEqual(response.status_code, 404)

    def test_teacher_pages_are_scoped_to_own_records(self):
        self.client.force_login(self.teacher_user)
        for route in ('attendance_stats', 'group_stats', 'absentees'):
            response = self.client.get(reverse(route))
            self.assertEqual(response.status_code, 200)
            self.assertNotContains(response, 'Группа Б')
            self.assertNotContains(response, 'Студент Б')

        response = self.client.get(reverse('teacher_lessons'))
        self.assertContains(response, 'Математика')
        self.assertNotContains(response, 'Физика')

        response = self.client.get(reverse('attendance_list'))
        self.assertEqual(list(response.context['page_obj'].object_list), [self.own_record])
        self.assertContains(response, 'Математика')
        self.assertNotContains(response, 'Физика')


class Lab3LessonAttendanceTests(Lab3BaseTestCase):
    def test_lesson_form_limits_students_to_lesson_group(self):
        form = LessonAttendanceForm(lesson=self.lesson)
        allowed_ids = set(
            form.fields['student'].queryset.values_list('pk', flat=True)
        )
        self.assertEqual(allowed_ids, {self.student.pk})

    def test_create_attendance_uses_lesson_date_and_group(self):
        self.client.force_login(self.teacher_user)
        second_student = Student.objects.create(
            name='Студент В', group=self.group,
            user_profile=User.objects.create_user(
                username='student3', password='test-pass-123'
            ),
        )
        response = self.client.post(
            reverse('lesson_attendance_add', args=[self.lesson.pk]),
            {'student': second_student.pk, 'present': 'on', 'status': self.status.pk},
        )
        self.assertEqual(response.status_code, 302)
        record = Attendance.objects.get(student=second_student, lesson=self.lesson)
        self.assertEqual(record.date.isoformat(), str(self.lesson.date))
        self.assertEqual(record.changed_by, self.teacher_user)
        history_entry = record.history.first()
        self.assertIsNotNone(history_entry)
        self.assertEqual(history_entry.history_user, self.teacher_user)

    def test_duplicate_attendance_for_same_lesson_is_rejected(self):
        form = LessonAttendanceForm(
            data={'student': self.student.pk, 'present': 'on'},
            lesson=self.lesson,
        )
        self.assertFalse(form.is_valid())
        self.assertIn('student', form.errors)

        self.client.force_login(self.teacher_user)
        response = self.client.post(
            reverse('lesson_attendance_add', args=[self.lesson.pk]),
            {'student': self.student.pk, 'present': 'on'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            Attendance.objects.filter(lesson=self.lesson, student=self.student).count(),
            1,
        )

    def test_student_can_have_two_lessons_on_same_day(self):
        second_lesson = Lesson.objects.create(
            group=self.group,
            subject=self.subject,
            teacher=self.teacher,
            date=self.lesson.date,
            topic='Второе занятие',
        )
        record = Attendance(
            student=self.student,
            lesson=second_lesson,
            date=second_lesson.date,
            present=True,
        )
        record.full_clean()
        record.save()
        self.assertEqual(
            Attendance.objects.filter(
                student=self.student, date=self.lesson.date
            ).count(),
            2,
        )

    def test_attendance_date_and_group_are_validated(self):
        wrong_date = Attendance(
            student=self.student, lesson=self.lesson,
            date='2026-12-03', present=True,
        )
        with self.assertRaises(ValidationError):
            wrong_date.full_clean()
        wrong_group = Attendance(
            student=self.other_student, lesson=self.lesson,
            date=self.lesson.date, present=True,
        )
        with self.assertRaises(ValidationError):
            wrong_group.full_clean()

    def test_legacy_attendance_without_lesson_is_allowed(self):
        old_record = Attendance.objects.create(
            student=self.student, date='2025-09-01', present=False
        )
        self.assertIsNone(old_record.lesson)
        self.client.force_login(self.student_user)
        response = self.client.get(reverse('student_attendance'))
        self.assertContains(response, 'Архивная запись')


class Lab3FilterAndReportTests(Lab3BaseTestCase):
    def test_subject_and_period_filters_work_and_pagination_keeps_them(self):
        for day in range(2, 18):
            Lesson.objects.create(
                group=self.group,
                subject=self.subject,
                teacher=self.teacher,
                period=self.period,
                date=f'2026-12-{day:02d}',
            )
        self.client.force_login(self.teacher_user)
        response = self.client.get(reverse('teacher_lessons'), {
            'subject': self.subject.pk,
            'period': self.period.pk,
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['page_obj'].paginator.count, 17)
        self.assertContains(
            response,
            f'subject={self.subject.pk}&amp;period={self.period.pk}&amp;page=2',
            html=False,
        )

    def test_filter_rejects_subject_not_taught_by_current_teacher(self):
        self.client.force_login(self.teacher_user)
        response = self.client.get(reverse('teacher_lessons'), {
            'subject': self.other_subject.pk,
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['page_obj'].paginator.count, 0)

    def test_absence_report_counts_attendance_records_once(self):
        second_lesson = Lesson.objects.create(
            group=self.group,
            subject=self.subject,
            teacher=self.teacher,
            date='2026-12-03',
        )
        Attendance.objects.create(
            student=self.student, lesson=second_lesson,
            date=second_lesson.date, present=False,
        )
        self.client.force_login(self.teacher_user)
        response = self.client.get(reverse('attendance_report'))
        self.assertEqual(response.status_code, 200)
        rows = list(response.context['rows'])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['absences'], 2)
        self.assertEqual(rows[0]['lesson__subject__name'], 'Математика')
        self.assertEqual(rows[0]['lesson__group__name'], 'Группа А')


class Lab3CsvExportTests(Lab3BaseTestCase):
    def test_csv_formula_prefix_is_escaped(self):
        for value in (
            '=1+1', '+SUM(A1:A2)', '-2+3', '@cmd',
            '\t=1+1', '  =1+1', '\ufeff=1+1',
        ):
            self.assertTrue(_safe_csv_cell(value).startswith("'"))
        self.assertEqual(_safe_csv_cell('Обычный текст'), 'Обычный текст')

    def test_csv_contains_only_current_teacher_records(self):
        self.client.force_login(self.teacher_user)
        response = self.client.get(reverse('attendance_export_csv'))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8-sig')
        self.assertIn('Студент А', content)
        self.assertNotIn('Студент Б', content)
        self.assertEqual(response['Content-Type'].split(';')[0], 'text/csv')

    def test_csv_writer_produces_valid_rows(self):
        self.client.force_login(self.teacher_user)
        response = self.client.get(reverse('attendance_export_csv'))
        rows = list(csv.reader(io.StringIO(response.content.decode('utf-8-sig'))))
        self.assertEqual(rows[0][0], 'Студент')
        self.assertEqual(len(rows), 2)
