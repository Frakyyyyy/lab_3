def menu(request):
    return {
        'menu_items': [
            {'url_name': 'home', 'title': 'Главная'},
            {'url_name': 'about', 'title': 'О системе'},
            {'url_name': 'contacts', 'title': 'Контакты'},
            {'url_name': 'register', 'title': 'Регистрация'},
            {'url_name': 'attendance_list', 'title': 'Посещаемость'},
            {'url_name': 'attendance_add', 'title': 'Отметить посещаемость', 'staff_only': True},
        ],
    }