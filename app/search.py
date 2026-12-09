import re
import unicodedata
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from sqlalchemy import select, text
from fastapi import HTTPException
from .models import (RESOURCE_MODELS, Source, Department, Teacher, Room,
                     StudyGroup, Subject, ScheduleEntry, Material)
from .security import role_code

MSK=ZoneInfo('Europe/Moscow')
STOP={'как','какой','какая','какие','где','когда','что','это','есть','про','мне','покажи','расскажи','пожалуйста','для','или','при','его','она','они','чем','чтобы','найди'}


DEPENDENCIES={'teachers':(('departments','department_id'),),
              'schedule_entries':(('study_groups','group_id'),('subjects','subject_id'),('teachers','teacher_id'),('rooms','room_id'))}

def terms(q):
    if len(q)>2000:raise HTTPException(422,'Запрос должен содержать не более 2000 символов')
    normalized=unicodedata.normalize('NFKC',q).casefold()
    return list(dict.fromkeys(t for t in re.findall(r'[а-яёa-z0-9]+',normalized) if len(t)>=2 and t not in STOP))


class SearchService:
    def __init__(self,db,user):self.db,self.user=db,user

    def accessible(self,kind,obj):
        if not obj or not obj.published:return False
        if kind=='sources':return True
        source=self.db.get(Source,obj.source_id)
        if not source or not source.published:return False
        if kind=='materials' and obj.visibility=='staff' and role_code(self.db,self.user)=='student':return False
        return all(self.accessible(k,self.db.get(RESOURCE_MODELS[k],getattr(obj,f))) for k,f in DEPENDENCIES.get(kind,()))

    def context_versions(self,kind,obj):
        # Snapshot every source and related record used to build the evidence.
        versions={(kind,obj.id,obj.version)}
        links=[] if kind=='sources' else [('sources',obj.source_id)]
        links.extend((k,getattr(obj,f)) for k,f in DEPENDENCIES.get(kind,()))
        for related_kind,related_id in links:
            related=self.db.get(RESOURCE_MODELS[related_kind],related_id)
            versions.update(map(tuple,self.context_versions(related_kind,related)))
        return [list(v) for v in sorted(versions)]

    def evidence(self,kind,obj,score=1):
        source=obj if kind=='sources' else self.db.get(Source,obj.source_id)
        if kind=='materials':title,excerpt=obj.title,obj.body[:2000]
        elif kind=='schedule_entries':
            group=self.db.get(StudyGroup,obj.group_id);subject=self.db.get(Subject,obj.subject_id)
            teacher=self.db.get(Teacher,obj.teacher_id);room=self.db.get(Room,obj.room_id)
            start=obj.starts_at.replace(tzinfo=timezone.utc) if obj.starts_at.tzinfo is None else obj.starts_at
            end=obj.ends_at.replace(tzinfo=timezone.utc) if obj.ends_at.tzinfo is None else obj.ends_at
            title=f'{group.name}: {subject.name}'
            excerpt=f'{start.astimezone(MSK):%d.%m.%Y %H:%M}–{end.astimezone(MSK):%H:%M}; {teacher.full_name}; корпус {room.building}, аудитория {room.number}'
        else:
            title=getattr(obj,'name',None) or getattr(obj,'full_name',None) or getattr(obj,'title',None) or f'{obj.building}, аудитория {obj.number}'
            if kind=='teachers':excerpt=f'{title}; {obj.position or "должность не указана"}; {self.db.get(Department,obj.department_id).name}'
            else:excerpt=title
        return {'entity':kind,'id':obj.id,'version':obj.version,'title':title,'excerpt':excerpt,
                'source_id':source.id,'source_title':source.title,'url':source.url,'score':float(score),
                'context_versions':self.context_versions(kind,obj)}

    def options(self,category,after_id=0,limit=50):
        if category not in ('study_groups','teachers','rooms','departments'):
            raise HTTPException(422,'Категория не поддерживает выбор фильтра')
        if after_id<0 or not 1<=limit<=100:raise HTTPException(422,'Недопустимые параметры страницы')
        model=RESOURCE_MODELS[category]
        stmt=select(model).where(model.published.is_(True),model.id>after_id).order_by(model.id)
        items=[]
        for obj in self.db.scalars(stmt):
            if self.accessible(category,obj):items.append(self.evidence(category,obj))
            if len(items)>limit:break
        return {'items':items[:limit],'next_cursor':items[limit-1]['id'] if len(items)>limit else None}

    def run(self,q='',category=None,group_id=None,on_date=None,teacher_id=None,room_id=None,department_id=None,limit=20):
        if not 1<=limit<=100:raise HTTPException(422,'Недопустимый размер выдачи')
        tokens=terms(q)
        if any(v is not None and v<1 for v in (group_id,teacher_id,room_id,department_id)):
            raise HTTPException(422,'Идентификаторы фильтров должны быть положительными')
        if q.strip() and not tokens:return []
        if category=='schedule_entries':
            if not group_id or not on_date:raise HTTPException(422,'Для расписания укажите группу и дату')
            if not isinstance(on_date,date):on_date=date.fromisoformat(on_date)
            begin=datetime.combine(on_date,time.min,MSK).astimezone(timezone.utc)
            end=begin+timedelta(days=1)
            stmt=select(ScheduleEntry).where(ScheduleEntry.published.is_(True),ScheduleEntry.group_id==group_id,
                                            ScheduleEntry.starts_at>=begin,ScheduleEntry.starts_at<end)
            for field,value in [('teacher_id',teacher_id),('room_id',room_id)]:
                if value is not None:stmt=stmt.where(getattr(ScheduleEntry,field)==value)
            items=[self.evidence(category,o) for o in self.db.scalars(stmt.order_by(ScheduleEntry.starts_at,ScheduleEntry.id))
                   if self.accessible(category,o)]
            if tokens:items=[e for e in items if any(t in (e['title']+' '+e['excerpt']).casefold() for t in tokens)]
            return items[:limit]
        kinds=[category] if category else ['materials','teachers','departments','rooms','study_groups','subjects']
        if any(k not in RESOURCE_MODELS for k in kinds):raise HTTPException(422,'Неизвестная категория')
        result=[]
        for kind in kinds:
            model=RESOURCE_MODELS[kind]
            if kind=='materials' and tokens and self.db.bind.dialect.name=='postgresql':
                rows=self.db.execute(text("""
                    SELECT id, ts_rank_cd(to_tsvector('russian', title || ' ' || body),
                          websearch_to_tsquery('russian', :q)) AS rank
                    FROM materials WHERE published = true
                    AND to_tsvector('russian', title || ' ' || body) @@ websearch_to_tsquery('russian', :q)
                    ORDER BY rank DESC, id LIMIT :n
                """),{'q':' OR '.join(tokens),'n':100})
                candidates=[(self.db.get(Material,r.id),r.rank) for r in rows]
            else:
                stmt=select(model).where(model.published.is_(True))
                if kind=='teachers' and department_id:stmt=stmt.where(Teacher.department_id==department_id)
                candidates=[(o,None) for o in self.db.scalars(stmt.order_by(model.id))]
            for obj,rank in candidates:
                if not self.accessible(kind,obj):continue
                item=self.evidence(kind,obj)
                if tokens and rank is None:
                    hay=(item['title']+' '+item['excerpt']).lower()
                    rank=sum(t in hay for t in tokens)/len(tokens)
                    if rank==0:continue
                item['score']=float(rank if rank is not None else 1)
                result.append(item)
        return sorted(result,key=lambda v:(-v['score'],v['entity'],v['id']))[:limit]
