from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from simple_history.admin import SimpleHistoryAdmin
from .models import (Attendance, Group, Student, Teacher, User,
                     Period, Subject, LessonType, Lesson, AttendanceStatus)

admin.site.register(User, UserAdmin)


class StudentInline(admin.TabularInline):
    model = Student
    extra = 1


@admin.register(Group)
class GroupAdmin(SimpleHistoryAdmin):
    list_display = ('id', 'name', 'course', 'status')
    list_display_links = ('id', 'name')
    search_fields = ('name', 'id_group')
    inlines = (StudentInline,)


@admin.register(Student)
class StudentAdmin(SimpleHistoryAdmin):
    list_display = ('id', 'name', 'group', 'user_profile')
    search_fields = ('name', 'group__name', 'user_profile__username')
    list_filter = ('group', 'expelled', 'starosta')


@admin.register(Attendance)
class AttendanceAdmin(SimpleHistoryAdmin):
    list_display = ('id', 'student', 'date', 'lesson', 'present', 'status', 'changed_by')
    list_filter = ('present', 'student__group', 'date', 'status')
    search_fields = ('student__name',)
    ordering = ('-date', '-id')
    autocomplete_fields = ('student',)

    def save_model(self, request, obj, form, change):
        obj.changed_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(Teacher)
class TeacherAdmin(SimpleHistoryAdmin):
    list_display = ('id', 'name', 'user_profile', 'status')
    search_fields = ('name', 'user_profile__username')
    filter_horizontal = ('subjects',)


class LessonAdmin(SimpleHistoryAdmin):
    list_display = ('date', 'subject', 'group', 'teacher', 'status')
    list_filter = ('date', 'status', 'subject')
    search_fields = ('group__name', 'subject__name', 'teacher__name')
    list_select_related = ('group', 'subject', 'teacher')

    def save_model(self, request, obj, form, change):
        obj.changed_by = request.user
        super().save_model(request, obj, form, change)


admin.site.register(Period, SimpleHistoryAdmin)
admin.site.register(Subject, SimpleHistoryAdmin)
admin.site.register(LessonType, SimpleHistoryAdmin)
admin.site.register(AttendanceStatus, SimpleHistoryAdmin)
admin.site.register(Lesson, LessonAdmin)

admin.site.site_header = 'Электронный журнал - Администрирование'
admin.site.index_title = 'Административная панель'
admin.site.site_title = 'ЭЖ Админ'
