from pathlib import Path
import logging
from datetime import date
from fastapi import FastAPI, Depends, HTTPException, Request, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy import select, delete
from .db import build_engine, session_factory
from .models import User, Session, Role, UserScope, RecordVersion, AuditEvent
from .security import current_user, login, token_hash, require_admin, save_user, role_code
from .resources import ResourceService
from .search import SearchService
from .agent import AgentService


class LoginIn(BaseModel):
    login:str=Field(min_length=1,max_length=80)
    password:str=Field(min_length=1,max_length=128)


class RecordIn(BaseModel):
    data:dict
    expected_version:int|None=Field(default=None,ge=1)


class AskIn(BaseModel):
    question:str=Field(min_length=1,max_length=2000)
    group_id:int|None=None
    on_date:date|None=None


class UserIn(BaseModel):
    login:str=Field(min_length=1,max_length=80)
    full_name:str=Field(min_length=1,max_length=200)
    password:str|None=Field(default=None,max_length=128)
    role:str='student'
    blocked:bool=False
    scopes:list[str]=Field(default_factory=list)


def create_app(engine=None):
    app=FastAPI(title='ISSSF',description='Информационная система сопровождения студентов ФКТиПМ КубГУ',version='0.3.0')
    app.state.engine=engine or build_engine()
    factory=session_factory(app.state.engine)
    bearer=HTTPBearer()

    def db_session():
        with factory() as db:
            try:yield db
            except Exception:
                db.rollback();raise

    def user(db=Depends(db_session),credentials:HTTPAuthorizationCredentials=Depends(bearer)):
        return current_user(db,credentials.credentials)

    @app.exception_handler(IntegrityError)
    async def integrity_error(request,exc):
        logging.getLogger('isssf').warning('Database constraint rejected %s %s',request.method,request.url.path)
        return JSONResponse(status_code=409,content={'detail':'Нарушена уникальность, связь или ограничение данных'})

    @app.exception_handler(Exception)
    async def unexpected(request,exc):
        logging.getLogger('isssf').error('Internal error %s %s %s',request.method,request.url.path,type(exc).__name__)
        return JSONResponse(status_code=500,content={'detail':'Ошибка сервера; повторите операцию позже'})

    @app.get('/',include_in_schema=False)
    def index():return FileResponse(Path(__file__).with_name('index.html'))

    @app.post('/api/login')
    def sign_in(data:LoginIn,db=Depends(db_session)):
        return {'access_token':login(db,data.login,data.password),'token_type':'bearer'}

    @app.post('/api/logout')
    def sign_out(db=Depends(db_session),u=Depends(user),credentials:HTTPAuthorizationCredentials=Depends(bearer)):
        db.execute(delete(Session).where(Session.token_hash==token_hash(credentials.credentials)))
        db.add(AuditEvent(actor_id=u.id,event='logout',entity='users',record_id=u.id));db.commit()
        return {'status':'ok'}

    @app.get('/api/me')
    def me(db=Depends(db_session),u=Depends(user)):
        return {'id':u.id,'login':u.login,'name':u.full_name,'role':role_code(db,u),
                'scopes':list(db.scalars(select(UserScope.category).where(UserScope.user_id==u.id)))}

    @app.get('/api/metadata')
    def metadata(db=Depends(db_session),u=Depends(user)):
        from .models import RESOURCE_MODELS
        return {kind:[{'name':c.name,'label':c.info['label'],'type':str(c.type),'nullable':c.nullable,
                       'foreign':next(iter(c.foreign_keys)).column.table.name if c.foreign_keys else None}
                      for c in model.__table__.columns if c.name not in ('id','version','updated_at')]
                for kind,model in RESOURCE_MODELS.items()}

    @app.get('/api/options/{category}')
    def options(category:str,after_id:int=Query(default=0,ge=0),limit:int=Query(default=50,ge=1,le=100),
                db=Depends(db_session),u=Depends(user)):
        return SearchService(db,u).options(category,after_id,limit)

    @app.get('/api/search')
    def search(q:str='',category:str|None=None,group_id:int|None=None,on_date:date|None=None,
               teacher_id:int|None=None,room_id:int|None=None,department_id:int|None=None,db=Depends(db_session),u=Depends(user)):
        return SearchService(db,u).run(q,category,group_id,on_date,teacher_id,room_id,department_id)

    @app.post('/api/agent')
    def ask(data:AskIn,db=Depends(db_session),u=Depends(user)):
        if not data.question.strip():raise HTTPException(422,'Введите вопрос')
        return AgentService(db,u).ask(data.question,data.group_id,data.on_date)

    @app.get('/api/resources/{kind}')
    def resources(kind:str,db=Depends(db_session),u=Depends(user)):
        return ResourceService(db,u).list_for_edit(kind)

    @app.post('/api/resources/{kind}')
    def add_resource(kind:str,data:RecordIn,db=Depends(db_session),u=Depends(user)):
        return ResourceService(db,u).save(kind,data.data)

    @app.put('/api/resources/{kind}/{record_id}')
    def update_resource(kind:str,record_id:int,data:RecordIn,db=Depends(db_session),u=Depends(user)):
        return ResourceService(db,u).save(kind,data.data,record_id,data.expected_version)

    @app.get('/api/versions/{kind}/{record_id}')
    def versions(kind:str,record_id:int,db=Depends(db_session),u=Depends(user)):
        from .security import require_write
        require_write(db,u,kind)
        return [{'version':v.version,'data':v.data_json,'changed_at':v.changed_at} for v in db.scalars(select(RecordVersion).where(RecordVersion.entity==kind,RecordVersion.record_id==record_id).order_by(RecordVersion.version))]

    @app.get('/api/users')
    def users(db=Depends(db_session),u=Depends(user)):
        require_admin(db,u)
        return [{'id':v.id,'login':v.login,'full_name':v.full_name,'role':role_code(db,v),'blocked':v.blocked,
                 'scopes':list(db.scalars(select(UserScope.category).where(UserScope.user_id==v.id)))} for v in db.scalars(select(User).order_by(User.id))]

    @app.post('/api/users')
    def add_user(data:UserIn,db=Depends(db_session),u=Depends(user)):return save_user(db,u,data.model_dump())

    @app.put('/api/users/{user_id}')
    def update_user(user_id:int,data:UserIn,db=Depends(db_session),u=Depends(user)):return save_user(db,u,data.model_dump(),user_id)

    @app.get('/api/audit')
    def audit(db=Depends(db_session),u=Depends(user)):
        require_admin(db,u)
        return [{'id':a.id,'event':a.event,'entity':a.entity,'record_id':a.record_id,'created_at':a.created_at} for a in db.scalars(select(AuditEvent).order_by(AuditEvent.id.desc()).limit(100))]

    return app


app=create_app()
