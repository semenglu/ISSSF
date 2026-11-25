import hashlib, hmac, secrets
from datetime import timedelta, timezone
from fastapi import HTTPException
from sqlalchemy import select, delete
from .models import User, Role, UserScope, Session, AuditEvent, now, CATEGORIES


def hash_password(password):
    if not 10 <= len(password) <= 128:
        raise HTTPException(422,'Пароль должен содержать от 10 до 128 символов')
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(),salt=salt,n=16384,r=8,p=1).hex()
    return f'scrypt${salt.hex()}${digest}'


def verify_password(password, encoded):
    try:
        if len(password)>128:return False
        _, salt, expected = encoded.split('$')
        actual = hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex()
        return hmac.compare_digest(actual,expected)
    except (ValueError,TypeError):
        return False


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def role_code(db, user):
    return db.get(Role,user.role_id).code


def current_user(db, token):
    session = db.get(Session, token_hash(token))
    if not session:raise HTTPException(401,'Сессия недействительна')
    expiry = session.expires_at.replace(tzinfo=timezone.utc) if session.expires_at.tzinfo is None else session.expires_at
    user = db.get(User,session.user_id)
    if expiry <= now() or not user or user.blocked:
        raise HTTPException(401,'Требуется повторный вход')
    return user


def login(db, login_name, password):
    user=db.scalar(select(User).where(User.login==login_name.strip().lower()))
    if not user or user.blocked or not verify_password(password,user.password_hash):
        raise HTTPException(401,'Неверные учётные данные')
    token=secrets.token_urlsafe(32)
    db.add(Session(token_hash=token_hash(token),user_id=user.id,expires_at=now()+timedelta(hours=8)))
    db.add(AuditEvent(actor_id=user.id,event='login',entity='users',record_id=user.id))
    db.commit()
    return token


def require_write(db,user,kind):
    role=role_code(db,user)
    if role=='admin':return
    if role=='staff' and db.get(UserScope, (user.id,kind)):return
    raise HTTPException(403,'Нет полномочий для изменения этой категории')


def require_admin(db,user):
    if role_code(db,user)!='admin':raise HTTPException(403,'Требуется роль администратора')


def save_user(db,actor,data,user_id=None):
    require_admin(db,actor)
    if data['role'] not in ('student','staff','admin') or any(v not in CATEGORIES for v in data['scopes']):
        raise HTTPException(422,'Недопустимая роль или категория полномочий')
    login_name=data['login'].strip().lower()
    if not login_name or len(login_name)>80 or not data['full_name'].strip():raise HTTPException(422,'Заполните логин и имя')
    user=db.get(User,user_id) if user_id else None
    if user_id and not user:raise HTTPException(404,'Пользователь не найден')
    # Prevent accidental loss of the only usable administrator.
    if user and role_code(db,user)=='admin' and (data['blocked'] or data['role']!='admin'):
        others=db.scalar(select(User.id).join(Role).where(Role.code=='admin',User.blocked.is_(False),User.id!=user.id))
        if not others:raise HTTPException(409,'Нельзя отключить последнего администратора')
    if not user:
        user=User(login=login_name,full_name=data['full_name'],password_hash=hash_password(data['password'] or ''),role_id=1)
        db.add(user)
    elif data['password']:
        user.password_hash=hash_password(data['password'])
    user.login=login_name;user.full_name=data['full_name'].strip();user.blocked=data['blocked']
    user.role_id=db.scalar(select(Role.id).where(Role.code==data['role']))
    db.flush()
    db.execute(delete(UserScope).where(UserScope.user_id==user.id))
    if data['role']=='staff':
        db.add_all(UserScope(user_id=user.id,category=c) for c in set(data['scopes']))
    db.execute(delete(Session).where(Session.user_id==user.id))
    db.add(AuditEvent(actor_id=actor.id,event='user_changed',entity='users',record_id=user.id))
    db.commit()
    return {'id':user.id,'login':user.login,'role':data['role'],'blocked':user.blocked}
