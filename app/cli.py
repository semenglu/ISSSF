import argparse, getpass
from sqlalchemy import select
from .db import build_engine, session_factory
from .models import Base, Role, User
from .security import hash_password


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('command',choices=['create-admin','init-test-db'])
    parser.add_argument('--login',default='admin')
    args=parser.parse_args()
    engine=build_engine()
    if args.command=='init-test-db':
        if engine.dialect.name!='sqlite':parser.error('Для PostgreSQL используйте alembic upgrade head')
        Base.metadata.create_all(engine)
    with session_factory(engine)() as db:
        for code,label in [('student','Студент'),('staff','Ответственный сотрудник'),('admin','Администратор')]:
            if not db.scalar(select(Role).where(Role.code==code)):db.add(Role(code=code,label=label))
        db.commit()
        if args.command=='create-admin':
            if db.scalar(select(User).where(User.login==args.login.lower())):parser.error('Логин уже существует')
            password=getpass.getpass('Пароль администратора (не менее 10 символов): ')
            if password!=getpass.getpass('Повторите пароль: '):parser.error('Пароли не совпадают')
            db.add(User(login=args.login.lower(),full_name='Администратор',password_hash=hash_password(password),role_id=db.scalar(select(Role.id).where(Role.code=='admin'))))
            db.commit()
    print('Готово')


if __name__=='__main__':main()
