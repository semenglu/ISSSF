import os
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker


def build_engine(url=None):
    url = url or os.environ.get('DATABASE_URL','postgresql+psycopg://isssf:isssf_local@localhost:5432/isssf')
    engine = create_engine(url, connect_args={'check_same_thread':False} if url.startswith('sqlite') else {})
    if engine.dialect.name == 'sqlite':
        @event.listens_for(engine,'connect')
        def fk_on(connection, _):
            connection.execute('PRAGMA foreign_keys=ON')
    return engine


def session_factory(engine):
    return sessionmaker(engine, expire_on_commit=False)
