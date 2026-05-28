from flask import Flask, redirect, url_for
from flask_socketio import SocketIO
from flask_login import LoginManager
from dotenv import load_dotenv
import os

from models import db, User
from auth import auth_bp
from chat import chat_bp, init_socketio_events

# Загрузка переменных окружения
load_dotenv()

# Инициализация приложения
app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-key-change-in-production')
app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URL', 'sqlite:///bubnilka.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Инициализация расширений
db.init_app(app)
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='eventlet')

# Настройка Flask-Login
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'auth.login'
login_manager.login_message = 'Пожалуйста, войдите для доступа к этой странице'
login_manager.login_message_category = 'info'


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# Регистрация blueprints
app.register_blueprint(auth_bp, url_prefix='/auth')
app.register_blueprint(chat_bp, url_prefix='')


# Главная страница - редирект на чаты или логин
@app.route('/')
def index():
    from flask_login import current_user
    if current_user.is_authenticated:
        return redirect(url_for('chat.chats'))
    return redirect(url_for('auth.login'))


# Создание таблиц при первом запуске
with app.app_context():
    db.create_all()


# Инициализация SocketIO событий
init_socketio_events(socketio)


if __name__ == '__main__':
    print("=" * 50)
    print("🚀 Бубнилка запускается...")
    print("📍 Откройте http://localhost:5000 в браузере")
    print("=" * 50)
    socketio.run(app, debug=True, host='0.0.0.0', port=5000)
