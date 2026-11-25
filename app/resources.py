from datetime import datetime, timezone
from urllib.parse import urlparse
from fastapi import HTTPException
from sqlalchemy import select, update, String, Text, Integer, Boolean, DateTime
from .models import RESOURCE_MODELS, RecordVersion, AuditEvent, Source, ScheduleEntry, now
from .security import require_write


def model_for(kind):
    if kind not in RESOURCE_MODELS:raise HTTPException(404,'Неизвестная категория')
    return RESOURCE_MODELS[kind]


def serialize(obj):
    return {c.name:(v.isoformat() if isinstance(v,datetime) else v) for c in obj.__table__.columns for v in [getattr(obj,c.name)]}


class ResourceService:
    def __init__(self,db,user):self.db,self.user=db,user

    def save(self,kind,data,record_id=None,expected_version=None):
        db=self.db;model=model_for(kind)
        require_write(db,self.user,kind)
        allowed={c.name:c for c in model.__table__.columns if c.name not in ('id','version','updated_at')}
        if set(data)-set(allowed):raise HTTPException(422,'Неизвестные или служебные поля')
        clean={}
        for name,value in data.items():
            c=allowed[name]
            if value is None:
                if not c.nullable:raise HTTPException(422,f'Поле {name} обязательно')
            elif isinstance(c.type,DateTime):
                try:
                    value=datetime.fromisoformat(value) if isinstance(value,str) else value
                    if not isinstance(value,datetime) or value.tzinfo is None:raise ValueError()
                    value=value.astimezone(timezone.utc)
                except (ValueError,TypeError):raise HTTPException(422,f'Неверное время {name}; укажите часовой пояс')
            elif isinstance(c.type,Boolean):
                if type(value) is not bool:raise HTTPException(422,f'Поле {name} должно быть логическим')
            elif isinstance(c.type,Integer):
                if type(value) is not int:raise HTTPException(422,f'Поле {name} должно быть целым')
            elif isinstance(c.type,(String,Text)):
                if not isinstance(value,str) or not value.strip():raise HTTPException(422,f'Заполните поле {name}')
                value=value.strip()
                if c.type.length and len(value)>c.type.length:raise HTTPException(422,f'Превышен размер {name}')
            clean[name]=value
        if kind=='sources' and 'url' in clean:
            u=urlparse(clean['url'])
            if u.scheme not in ('http','https') or not u.netloc:raise HTTPException(422,'Источник должен иметь адрес HTTP или HTTPS')
        old=db.get(model,record_id) if record_id else None
        if record_id and old is None:raise HTTPException(404,'Запись не найдена')
        merged=serialize(old) if old else {}
        merged.update(clean)
        if not old:
            for name,c in allowed.items():
                if name not in clean and not c.nullable and c.default is None and c.server_default is None:
                    raise HTTPException(422,f'Поле {name} обязательно')
        for name,c in allowed.items():
            if name in merged and merged[name] is not None and c.foreign_keys:
                target=next(iter(c.foreign_keys)).column.table.name
                other=db.get(RESOURCE_MODELS[target],merged[name])
                if not other:raise HTTPException(422,f'Не найдена связанная запись {name}')
                if merged.get('published',False) and not other.published:
                    raise HTTPException(422,f'Для публикации сначала опубликуйте {target}')
        if kind=='schedule_entries':
            start,end=(datetime.fromisoformat(v) if isinstance(v,str) else v for v in (merged['starts_at'],merged['ends_at']))
            start=start.replace(tzinfo=timezone.utc) if start.tzinfo is None else start
            end=end.replace(tzinfo=timezone.utc) if end.tzinfo is None else end
            if end<=start:raise HTTPException(422,'Окончание должно быть позже начала')
        if old:
            if expected_version is None:raise HTTPException(422,'Передайте текущую версию записи')
            result=db.execute(update(model).where(model.id==record_id,model.version==expected_version)
                              .values(**clean,version=expected_version+1,updated_at=now()).execution_options(synchronize_session=False))
            if result.rowcount!=1:raise HTTPException(409,'Запись уже изменена; обновите форму')
            db.expire(old);obj=old
        else:
            obj=model(**clean);db.add(obj);db.flush()
        snapshot=serialize(obj)
        db.add(RecordVersion(entity=kind,record_id=obj.id,version=obj.version,data_json=snapshot,actor_id=self.user.id))
        db.add(AuditEvent(actor_id=self.user.id,event='update' if old else 'create',entity=kind,record_id=obj.id))
        db.commit()
        return snapshot

    def list_for_edit(self,kind):
        require_write(self.db,self.user,kind)
        return [serialize(x) for x in self.db.scalars(select(model_for(kind)).order_by(model_for(kind).id).limit(200))]
