from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError

from .models import (
    Attendance,
    AttendanceStatus,
    Group,
    Lesson,
    Period,
    Student,
    Subject,
)

User = get_user_model()


class RegisterForm(UserCreationForm):
    email = forms.EmailField(label='Электронная почта', required=True)
    group = forms.ModelChoiceField(
        queryset=Group.objects.filter(status=True).order_by('name'),
        label='Учебная группа',
        required=False,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'email', 'group', 'password1', 'password2')
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if not isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault('class', 'form-control')


class AttendanceForm(forms.ModelForm):
    """Форма для старых отметок, у которых ещё нет связи с Lesson."""

    class Meta:
        model = Attendance
        fields = ('student', 'date', 'present')
        widgets = {
            'student': forms.Select(attrs={'class': 'form-select'}),
            'date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'present': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, teacher=None, **kwargs):
        super().__init__(*args, **kwargs)
        if teacher is not None:
            self.fields['student'].queryset = (
                Student.objects.filter(group__lessons__teacher=teacher)
                .distinct()
                .order_by('name', 'pk')
            )


class PeriodForm(forms.Form):
    start = forms.DateField(
        label='Дата начала',
        required=True,
        widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
    )
    end = forms.DateField(
        label='Дата окончания',
        required=True,
        widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
    )

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get('start')
        end = cleaned.get('end')
        if start and end and start > end:
            raise ValidationError('Дата начала не может быть позже даты окончания.')
        return cleaned


class LessonFilterForm(forms.Form):
    subject = forms.ModelChoiceField(
        queryset=Subject.objects.none(),
        required=False,
        label='Дисциплина',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    period = forms.ModelChoiceField(
        queryset=Period.objects.none(),
        required=False,
        label='Учебный период',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    def __init__(self, *args, teacher=None, **kwargs):
        super().__init__(*args, **kwargs)
        if teacher is not None:
            lessons = Lesson.objects.filter(teacher=teacher)
            self.fields['subject'].queryset = Subject.objects.filter(
                lessons__in=lessons
            ).distinct().order_by('name')
            self.fields['period'].queryset = Period.objects.filter(lesson__in=lessons).distinct().order_by('-date_start', 'name')


class LessonAttendanceForm(forms.ModelForm):
    class Meta:
        model = Attendance
        fields = ('student', 'present', 'status')
        widgets = {
            'student': forms.Select(attrs={'class': 'form-select'}),
            'present': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, *args, lesson, **kwargs):
        super().__init__(*args, **kwargs)
        self.lesson = lesson
        self.fields['student'].queryset = Student.objects.filter(
            group=lesson.group
        ).order_by('name', 'pk')
        self.fields['status'].queryset = AttendanceStatus.objects.all().order_by('name')
        self.fields['status'].required = False

    def clean(self):
        cleaned = super().clean()
        student = cleaned.get('student')
        if student:
            existing = Attendance.objects.filter(
                lesson=self.lesson,
                student=student,
            )
            if self.instance.pk:
                existing = existing.exclude(pk=self.instance.pk)
            if existing.exists():
                self.add_error(
                    'student',
                    'Для этого студента отметка по занятию уже существует.',
                )
        return cleaned
