from flask import Blueprint, render_template, request, jsonify, abort
from flask_login import login_required, current_user
from flask_socketio import emit, join_room, leave_room
from models import db, User, Chat, ChatParticipant, Message
from datetime import datetime

chat_bp = Blueprint('chat', __name__)


def get_or_create_chat(user1_id, user2_id):
    """Найти или создать чат между двумя пользователями"""
    # Ищем чат, где оба пользователя участвуют
    existing_chat = (
        Chat.query
        .join(ChatParticipant)
        .filter(ChatParticipant.user_id.in_([user1_id, user2_id]))
        .group_by(Chat.id)
        .having(db.func.count(ChatParticipant.user_id) == 2)
        .first()
    )
    
    if existing_chat:
        return existing_chat
    
    # Создаем новый чат
    new_chat = Chat()
    db.session.add(new_chat)
    db.session.flush()  # Получаем ID
    
    # Добавляем участников
    participant1 = ChatParticipant(chat_id=new_chat.id, user_id=user1_id)
    participant2 = ChatParticipant(chat_id=new_chat.id, user_id=user2_id)
    db.session.add(participant1)
    db.session.add(participant2)
    db.session.commit()
    
    return new_chat


@chat_bp.route('/chats')
@login_required
def chats():
    """Главная страница чатов"""
    return render_template('chat.html')


@chat_bp.route('/api/chats', methods=['GET'])
@login_required
def get_chats():
    """Получить список чатов текущего пользователя"""
    chats = (
        Chat.query
        .join(ChatParticipant)
        .filter(ChatParticipant.user_id == current_user.id)
        .order_by(Chat.created_at.desc())
        .all()
    )
    
    result = []
    for chat in chats:
        # Находим другого участника
        other_participant = (
            ChatParticipant.query
            .filter(
                ChatParticipant.chat_id == chat.id,
                ChatParticipant.user_id != current_user.id
            )
            .first()
        )
        
        if other_participant:
            other_user = other_participant.user
            
            # Получаем последнее сообщение
            last_message = (
                Message.query
                .filter_by(chat_id=chat.id)
                .order_by(Message.sent_at.desc())
                .first()
            )
            
            result.append({
                'chat': chat.to_dict(),
                'other_user': other_user.to_dict(),
                'last_message': last_message.to_dict() if last_message else None
            })
    
    return jsonify(result)


@chat_bp.route('/api/chats/create', methods=['POST'])
@login_required
def create_chat():
    """Создать новый чат с пользователем по email"""
    data = request.get_json()
    email = data.get('email', '').strip().lower()
    
    if not email:
        return jsonify({'error': 'Email обязателен'}), 400
    
    if email == current_user.email:
        return jsonify({'error': 'Нельзя создать чат с самим собой'}), 400
    
    # Ищем пользователя
    other_user = User.query.filter_by(email=email).first()
    if not other_user:
        return jsonify({'error': 'Пользователь не найден'}), 404
    
    # Получаем или создаем чат
    chat = get_or_create_chat(current_user.id, other_user.id)
    
    return jsonify({'chat': chat.to_dict(), 'other_user': other_user.to_dict()})


@chat_bp.route('/api/messages/<int:chat_id>', methods=['GET'])
@login_required
def get_messages(chat_id):
    """Получить сообщения чата"""
    # Проверяем, что пользователь участвует в чате
    participant = ChatParticipant.query.filter_by(
        chat_id=chat_id,
        user_id=current_user.id
    ).first()
    
    if not participant:
        abort(403)
    
    messages = (
        Message.query
        .filter_by(chat_id=chat_id)
        .order_by(Message.sent_at.asc())
        .all()
    )
    
    return jsonify([msg.to_dict() for msg in messages])


# SocketIO события
def init_socketio_events(socketio):
    @socketio.on('join')
    def on_join(data):
        """Пользователь входит в комнату чата"""
        if not current_user.is_authenticated:
            return
        
        chat_id = data.get('chat_id')
        if not chat_id:
            return
        
        # Проверяем участие в чате
        participant = ChatParticipant.query.filter_by(
            chat_id=chat_id,
            user_id=current_user.id
        ).first()
        
        if participant:
            room_name = f'chat_{chat_id}'
            join_room(room_name)
            
            # Уведомляем других участников
            emit('user_joined', {
                'user_id': current_user.id,
                'user': current_user.to_dict()
            }, room=room_name, include_self=False)
    
    @socketio.on('leave')
    def on_leave(data):
        """Пользователь покидает комнату чата"""
        if not current_user.is_authenticated:
            return
        
        chat_id = data.get('chat_id')
        if chat_id:
            room_name = f'chat_{chat_id}'
            leave_room(room_name)
    
    @socketio.on('send_message')
    def on_send_message(data):
        """Отправка сообщения"""
        if not current_user.is_authenticated:
            return
        
        chat_id = data.get('chat_id')
        text = data.get('text', '').strip()
        
        if not chat_id or not text:
            return
        
        # Проверяем участие в чате
        participant = ChatParticipant.query.filter_by(
            chat_id=chat_id,
            user_id=current_user.id
        ).first()
        
        if not participant:
            return
        
        # Сохраняем сообщение в БД
        message = Message(
            chat_id=chat_id,
            sender_id=current_user.id,
            text=text
        )
        db.session.add(message)
        db.session.commit()
        
        # Отправляем всем участникам чата
        room_name = f'chat_{chat_id}'
        emit('new_message', message.to_dict(), room=room_name)
    
    @socketio.on('typing')
    def on_typing(data):
        """Индикатор печати"""
        if not current_user.is_authenticated:
            return
        
        chat_id = data.get('chat_id')
        is_typing = data.get('is_typing', False)
        
        if chat_id:
            room_name = f'chat_{chat_id}'
            emit('user_typing', {
                'user_id': current_user.id,
                'user': current_user.to_dict(),
                'is_typing': is_typing
            }, room=room_name, include_self=False)
    
    @socketio.on('connect')
    def on_connect():
        """Пользователь подключился"""
        if current_user.is_authenticated:
            current_user.is_online = True
            current_user.last_seen = datetime.utcnow()
            db.session.commit()
    
    @socketio.on('disconnect')
    def on_disconnect():
        """Пользователь отключился"""
        if current_user.is_authenticated:
            current_user.is_online = False
            current_user.last_seen = datetime.utcnow()
            db.session.commit()
    
    @socketio.on('user_status')
    def on_user_status(data):
        """Обновление статуса пользователя"""
        if current_user.is_authenticated:
            is_online = data.get('is_online', False)
            current_user.is_online = is_online
            current_user.last_seen = datetime.utcnow()
            db.session.commit()
