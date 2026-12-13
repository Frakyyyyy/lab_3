from django.urls import path
from . import views

urlpatterns = [
    path('', views.index, name='home'),
    path('about/', views.about, name='about'),
    path('contacts/', views.contacts, name='contacts'),
    path('accounts/register/', views.register, name='register'),
    path('accounts/login/', views.login_view, name='login'),
    path('accounts/logout/', views.logout_view, name='logout'),
    path('attendance/add/', views.add_attendance, name='attendance_add'),
    path('attendance/', views.attendance_list, name='attendance_list'),
    path('profile/', views.profile, name='profile'),
    path('my-attendance/', views.my_attendance, name='my_attendance'),
    path('student/attendance/', views.my_attendance, name='student_attendance'),
    path('attendance/stats/', views.attendance_stats, name='attendance_stats'),
    path('attendance/group-stats/', views.group_stats, name='group_stats'),
    path('attendance/absentees/', views.absentees, name='absentees'),
    path('teacher/', views.teacher_panel, name='teacher_panel'),
    path('teacher/groups/', views.teacher_groups, name='teacher_groups'),
    path('teacher/groups/<int:group_id>/students/', views.teacher_group_students, name='teacher_group_students'),
    path('teacher/lessons/', views.teacher_lessons, name='teacher_lessons'),
    path('teacher/lessons/<int:lesson_id>/attendance/', views.teacher_lesson_attendance, name='teacher_lesson_attendance'),
    path('teacher/lessons/<int:lesson_id>/attendance/add/', views.lesson_attendance_add, name='lesson_attendance_add'),
    path('teacher/attendance/report/', views.attendance_report, name='attendance_report'),
    path('teacher/attendance/export/', views.attendance_export_csv, name='attendance_export_csv'),
]
