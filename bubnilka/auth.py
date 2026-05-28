from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_user, logout_user, login_required, current_user
from models import db, User
import bcrypt

auth_bp = Blueprint('auth', __name__)


@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('chat.chats'))
    
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        display_name = request.form.get('display_name', '').strip()
        
        # Валидация
        if not email or not password or not display_name:
            flash('Все поля обязательны для заполнения', 'error')
            return render_template('register.html')
        
        if len(password) < 6:
            flash('Пароль должен быть не менее 6 символов', 'error')
            return render_template('register.html')
        
        # Проверка существующего email (параметризованный запрос через SQLAlchemy)
        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            flash('Пользователь с таким email уже существует', 'error')
            return render_template('register.html')
        
        # Хеширование пароля через bcrypt
        password_hash = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
        
        # Создание пользователя
        new_user = User(
            email=email,
            password_hash=password_hash,
            display_name=display_name
        )
        
        try:
            db.session.add(new_user)
            db.session.commit()
            login_user(new_user)
            flash('Регистрация успешна! Добро пожаловать в Бубнилку!', 'success')
            return redirect(url_for('chat.chats'))
        except Exception as e:
            db.session.rollback()
            flash('Произошла ошибка при регистрации', 'error')
            return render_template('register.html')
    
    return render_template('register.html')


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('chat.chats'))
    
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        
        if not email or not password:
            flash('Введите email и пароль', 'error')
            return render_template('login.html')
        
        # Поиск пользователя (параметризованный запрос)
        user = User.query.filter_by(email=email).first()
        
        if user and bcrypt.checkpw(password.encode('utf-8'), user.password_hash.encode('utf-8')):
            login_user(user)
            user.is_online = True
            db.session.commit()
            flash('Вы успешно вошли!', 'success')
            next_page = request.args.get('next')
            return redirect(next_page) if next_page else redirect(url_for('chat.chats'))
        else:
            flash('Неверный email или пароль', 'error')
            return render_template('login.html')
    
    return render_template('login.html')


@auth_bp.route('/logout')
@login_required
def logout():
    # Обновление статуса пользователя
    current_user.is_online = False
    db.session.commit()
    logout_user()
    flash('Вы вышли из системы', 'info')
    return redirect(url_for('auth.login'))
