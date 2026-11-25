from datetime import datetime, timezone
from sqlalchemy import (Boolean, CheckConstraint, DateTime, ForeignKey, Index,
                        Integer, JSON, String, Text, UniqueConstraint, text)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now():
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


def col(type_, label, *args, **kwargs):
    return mapped_column(type_, *args, info={'label': label}, **kwargs)


class Versioned:
    id: Mapped[int] = col(Integer, 'Идентификатор', primary_key=True)
    version: Mapped[int] = col(Integer, 'Версия записи', default=1, server_default='1')
    published: Mapped[bool] = col(Boolean, 'Публикация', default=False, server_default=text('false'))
    updated_at: Mapped[datetime] = col(DateTime(timezone=True), 'Время изменения', default=now)


class Role(Base):
    __tablename__ = 'roles'
    id: Mapped[int] = col(Integer, 'Идентификатор роли', primary_key=True)
    code: Mapped[str] = col(String(20), 'Код роли', unique=True)
    label: Mapped[str] = col(String(100), 'Наименование роли')
    __table_args__ = (CheckConstraint("code IN ('student','staff','admin')", name='ck_role'),)


class User(Base):
    __tablename__ = 'users'
    id: Mapped[int] = col(Integer, 'Идентификатор пользователя', primary_key=True)
    login: Mapped[str] = col(String(80), 'Логин в нижнем регистре', unique=True)
    full_name: Mapped[str] = col(String(200), 'Отображаемое имя')
    password_hash: Mapped[str] = col(String(256), 'Хеш пароля с солью')
    role_id: Mapped[int] = col(Integer, 'Роль', ForeignKey('roles.id'))
    blocked: Mapped[bool] = col(Boolean, 'Блокировка', default=False, server_default=text('false'))


CATEGORIES = ('sources','departments','teachers','rooms','study_groups','subjects','schedule_entries','materials')


class UserScope(Base):
    __tablename__ = 'user_scopes'
    user_id: Mapped[int] = col(Integer, 'Ответственный сотрудник', ForeignKey('users.id'), primary_key=True)
    category: Mapped[str] = col(String(24), 'Разрешённая категория', primary_key=True)
    __table_args__ = (CheckConstraint('category IN ('+','.join(repr(v) for v in CATEGORIES)+')', name='ck_scope'),)


class Session(Base):
    __tablename__ = 'sessions'
    token_hash: Mapped[str] = col(String(64), 'SHA256 токена сессии', primary_key=True)
    user_id: Mapped[int] = col(Integer, 'Владелец сессии', ForeignKey('users.id'), index=True)
    created_at: Mapped[datetime] = col(DateTime(timezone=True), 'Создание сессии', default=now)
    expires_at: Mapped[datetime] = col(DateTime(timezone=True), 'Окончание сессии')


class Source(Versioned, Base):
    __tablename__ = 'sources'
    title: Mapped[str] = col(String(250), 'Название источника')
    url: Mapped[str] = col(String(2048), 'Адрес источника', unique=True)
    checked_at: Mapped[datetime | None] = col(DateTime(timezone=True), 'Дата сверки сотрудником', nullable=True)


class Department(Versioned, Base):
    __tablename__ = 'departments'
    code: Mapped[str] = col(String(40), 'Код кафедры', unique=True)
    name: Mapped[str] = col(String(250), 'Название кафедры')
    source_id: Mapped[int] = col(Integer, 'Источник', ForeignKey('sources.id'))


class Teacher(Versioned, Base):
    __tablename__ = 'teachers'
    full_name: Mapped[str] = col(String(200), 'ФИО преподавателя')
    position: Mapped[str | None] = col(String(150), 'Должность', nullable=True)
    department_id: Mapped[int] = col(Integer, 'Кафедра', ForeignKey('departments.id'))
    source_id: Mapped[int] = col(Integer, 'Источник', ForeignKey('sources.id'))


class Room(Versioned, Base):
    __tablename__ = 'rooms'
    building: Mapped[str] = col(String(100), 'Корпус')
    number: Mapped[str] = col(String(30), 'Номер аудитории')
    capacity: Mapped[int | None] = col(Integer, 'Вместимость', nullable=True)
    source_id: Mapped[int] = col(Integer, 'Источник', ForeignKey('sources.id'))
    __table_args__ = (UniqueConstraint('building','number',name='uq_room'),
                      CheckConstraint('capacity IS NULL OR capacity > 0', name='ck_room_capacity'))


class StudyGroup(Versioned, Base):
    __tablename__ = 'study_groups'
    name: Mapped[str] = col(String(40), 'Название группы', unique=True)
    source_id: Mapped[int] = col(Integer, 'Источник', ForeignKey('sources.id'))


class Subject(Versioned, Base):
    __tablename__ = 'subjects'
    name: Mapped[str] = col(String(250), 'Название дисциплины', unique=True)
    source_id: Mapped[int] = col(Integer, 'Источник', ForeignKey('sources.id'))


class ScheduleEntry(Versioned, Base):
    __tablename__ = 'schedule_entries'
    group_id: Mapped[int] = col(Integer, 'Учебная группа', ForeignKey('study_groups.id'))
    subject_id: Mapped[int] = col(Integer, 'Дисциплина', ForeignKey('subjects.id'))
    teacher_id: Mapped[int] = col(Integer, 'Преподаватель', ForeignKey('teachers.id'))
    room_id: Mapped[int] = col(Integer, 'Аудитория', ForeignKey('rooms.id'))
    starts_at: Mapped[datetime] = col(DateTime(timezone=True), 'Начало занятия')
    ends_at: Mapped[datetime] = col(DateTime(timezone=True), 'Окончание занятия')
    source_id: Mapped[int] = col(Integer, 'Источник', ForeignKey('sources.id'))
    __table_args__ = (CheckConstraint('ends_at > starts_at', name='ck_lesson_time'),
                      UniqueConstraint('group_id','subject_id','teacher_id','room_id','starts_at',name='uq_lesson'),
                      Index('ix_lesson_group_time','group_id','starts_at'))


class Material(Versioned, Base):
    __tablename__ = 'materials'
    title: Mapped[str] = col(String(250), 'Название материала')
    category: Mapped[str] = col(String(20), 'Категория справочная или историческая')
    body: Mapped[str] = col(Text, 'Текст материала')
    source_id: Mapped[int] = col(Integer, 'Источник', ForeignKey('sources.id'))
    visibility: Mapped[str] = col(String(20), 'Доступ студентам или сотрудникам', default='all', server_default='all')
    __table_args__ = (CheckConstraint("category IN ('reference','history')",name='ck_material_category'),
                      CheckConstraint("visibility IN ('all','staff')",name='ck_visibility'),
                      UniqueConstraint('source_id','title',name='uq_material'))


class RecordVersion(Base):
    __tablename__ = 'record_versions'
    id: Mapped[int] = col(Integer, 'Идентификатор версии', primary_key=True)
    entity: Mapped[str] = col(String(24), 'Имя таблицы ресурса')
    record_id: Mapped[int] = col(Integer, 'Ключ записи ресурса')
    version: Mapped[int] = col(Integer, 'Номер версии')
    data_json: Mapped[dict] = col(JSON, 'Снимок реквизитов записи')
    actor_id: Mapped[int] = col(Integer, 'Автор', ForeignKey('users.id'))
    changed_at: Mapped[datetime] = col(DateTime(timezone=True), 'Время изменения', default=now)
    __table_args__ = (UniqueConstraint('entity','record_id','version',name='uq_record_version'),)


class AuditEvent(Base):
    __tablename__ = 'audit_events'
    id: Mapped[int] = col(Integer, 'Идентификатор события', primary_key=True)
    actor_id: Mapped[int | None] = col(Integer, 'Пользователь', ForeignKey('users.id'), nullable=True)
    event: Mapped[str] = col(String(40), 'Тип события')
    entity: Mapped[str] = col(String(24), 'Объект события')
    record_id: Mapped[int | None] = col(Integer, 'Ключ объекта', nullable=True)
    created_at: Mapped[datetime] = col(DateTime(timezone=True), 'Время события', default=now)
    details: Mapped[str | None] = col(String(500), 'Техническое описание без секретов', nullable=True)


class AgentRequest(Base):
    __tablename__ = 'agent_requests'
    id: Mapped[int] = col(Integer, 'Идентификатор обращения', primary_key=True)
    user_id: Mapped[int] = col(Integer, 'Автор вопроса', ForeignKey('users.id'))
    question: Mapped[str] = col(Text, 'Вопрос пользователя')
    status: Mapped[str] = col(String(20), 'Состояние обработки')
    answer: Mapped[str] = col(Text, 'Ответ или пояснение ограничения')
    created_at: Mapped[datetime] = col(DateTime(timezone=True), 'Время обращения', default=now)
    __table_args__ = (CheckConstraint("status IN ('answered','clarify','insufficient','unavailable','conflict')",name='ck_agent_status'),)


class AgentCitation(Base):
    __tablename__ = 'agent_citations'
    request_id: Mapped[int] = col(Integer, 'Обращение', ForeignKey('agent_requests.id'), primary_key=True)
    ordinal: Mapped[int] = col(Integer, 'Номер ссылки', primary_key=True)
    entity: Mapped[str] = col(String(24), 'Таблица найденной записи')
    record_id: Mapped[int] = col(Integer, 'Ключ найденной записи')
    record_version: Mapped[int] = col(Integer, 'Версия на момент ответа')
    source_id: Mapped[int] = col(Integer, 'Источник', ForeignKey('sources.id'))
    excerpt: Mapped[str] = col(Text, 'Снимок использованного фрагмента')


RESOURCE_MODELS = {c.__tablename__: c for c in (Source,Department,Teacher,Room,StudyGroup,Subject,ScheduleEntry,Material)}
