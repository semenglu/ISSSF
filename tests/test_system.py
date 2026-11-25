import os
os.environ.setdefault('DATABASE_URL','sqlite://')
import pytest
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient
from sqlalchemy import select, func
from app.models import Base, Role, User, Source, Department, Teacher, Room, StudyGroup, Subject, Material, ScheduleEntry, RecordVersion, Session, AgentCitation, UserScope
from app.db import build_engine,session_factory
from app.security import hash_password
from app.main import create_app
from app.agent import AgentService


@pytest.fixture()
def system(tmp_path):
    engine=build_engine('sqlite:///'+str(tmp_path/'test.sqlite'))
    Base.metadata.create_all(engine)
    factory=session_factory(engine)
    with factory() as db:
        for i,code in enumerate(('student','staff','admin'),1):db.add(Role(id=i,code=code,label=code))
        db.flush()
        for i,role in enumerate((1,2,3),1):db.add(User(id=i,login=('student','staff','admin')[i-1],full_name='Учебная учётная запись',password_hash=hash_password('TestPass1234!'),role_id=role))
        db.flush();db.add(UserScope(user_id=2,category='materials'))
        db.add(Source(id=1,title='Учебный источник',url='https://example.org/isssf-demo',published=True));db.flush()
        db.add(Department(id=1,code='DEMO',name='Учебная кафедра',source_id=1,published=True));db.flush()
        for obj in [Teacher(id=1,full_name='Учебный преподаватель',department_id=1,source_id=1,published=True),Room(id=1,building='Учебный корпус',number='101',source_id=1,published=True),StudyGroup(id=1,name='DEMO-1',source_id=1,published=True),Subject(id=1,name='Учебная дисциплина',source_id=1,published=True)]:db.add(obj)
        db.add(Material(id=1,title='История учебного подразделения',category='history',body='Учебный текст для проверки поиска истории.',source_id=1,published=True,visibility='all'))
        db.add(Material(id=2,title='Закрытая история',category='history',body='Секретный учебный материал.',source_id=1,published=True,visibility='staff'))
        db.add(Material(id=3,title='Черновая история',category='history',body='Черновик учебного материала.',source_id=1,published=False,visibility='all'))
        db.flush();db.add(ScheduleEntry(id=1,group_id=1,subject_id=1,teacher_id=1,room_id=1,starts_at=datetime(2026,11,25,6,tzinfo=timezone.utc),ends_at=datetime(2026,11,25,7,30,tzinfo=timezone.utc),source_id=1,published=True))
        db.commit()
    client=TestClient(create_app(engine))
    tokens={}
    for name in ('student','staff','admin'):
        r=client.post('/api/login',json={'login':name,'password':'TestPass1234!'})
        assert r.status_code==200,r.text
        tokens[name]={'Authorization':'Bearer '+r.json()['access_token']}
    yield client,factory,tokens
    engine.dispose()


def test_login_logout_and_wrong_password(system):
    c,f,t=system
    assert c.post('/api/login',json={'login':'student','password':'bad'}).status_code==401
    assert c.get('/api/me',headers=t['student']).status_code==200
    assert c.post('/api/logout',headers=t['student']).status_code==200
    assert c.get('/api/me',headers=t['student']).status_code==401


def test_access_and_staff_scope(system):
    c,f,t=system
    assert c.get('/api/resources/materials',headers=t['student']).status_code==403
    assert c.get('/api/resources/materials',headers=t['staff']).status_code==200
    assert c.get('/api/resources/rooms',headers=t['staff']).status_code==403
    assert c.get('/api/users',headers=t['staff']).status_code==403


def test_save_version_and_stale_update(system):
    c,f,t=system
    data={'title':'Учебная справка','category':'reference','body':'Проверочный материал','source_id':1,'published':True}
    r=c.post('/api/resources/materials',headers=t['staff'],json={'data':data});assert r.status_code==200,r.text
    i=r.json()['id']
    r=c.put(f'/api/resources/materials/{i}',headers=t['staff'],json={'data':{'body':'Исправленная справка'},'expected_version':1});assert r.json()['version']==2
    r=c.put(f'/api/resources/materials/{i}',headers=t['staff'],json={'data':{'body':'Потерянное изменение'},'expected_version':1});assert r.status_code==409
    versions=c.get(f'/api/versions/materials/{i}',headers=t['staff']).json()
    assert len(versions)==2 and versions[0]['data']['body']=='Проверочный материал'


def test_fk_duplicates_and_rollback(system):
    c,f,t=system
    data={'title':'Учебная справка','category':'reference','body':'Текст','source_id':999}
    assert c.post('/api/resources/materials',headers=t['admin'],json={'data':data}).status_code==422
    data['source_id']=1
    assert c.post('/api/resources/materials',headers=t['admin'],json={'data':data}).status_code==200
    assert c.post('/api/resources/materials',headers=t['admin'],json={'data':data}).status_code==409
    with f() as db:assert db.scalar(select(func.count()).select_from(RecordVersion))==1


def test_search_publication_and_visibility(system):
    c,f,t=system
    r=c.get('/api/search?q=история',headers=t['student']).json()
    assert [x['id'] for x in r if x['entity']=='materials']==[1]
    c.put('/api/resources/materials/1',headers=t['staff'],json={'data':{'published':False},'expected_version':1})
    assert c.get('/api/search?q=история',headers=t['student']).json()==[]


def test_schedule_date_and_timezone(system):
    c,f,t=system
    assert c.get('/api/search?category=schedule_entries',headers=t['student']).status_code==422
    r=c.get('/api/search?category=schedule_entries&group_id=1&on_date=2026-11-25',headers=t['student']).json()
    assert len(r)==1 and '09:00' in r[0]['excerpt']
    assert c.get('/api/search?category=schedule_entries&group_id=1&on_date=2026-11-26',headers=t['student']).json()==[]


def test_invalid_schedule(system):
    c,f,t=system
    r=c.put('/api/resources/schedule_entries/1',headers=t['admin'],json={'data':{'ends_at':'2026-11-25T05:00:00Z'},'expected_version':1})
    assert r.status_code==422


def test_agent_clarification_no_data_and_citations(system):
    c,f,t=system
    assert c.post('/api/agent',headers=t['student'],json={'question':'Какое расписание?'}).json()['status']=='clarify'
    assert c.post('/api/agent',headers=t['student'],json={'question':'Несуществующиймаркер'}).json()['status']=='insufficient'
    r=c.post('/api/agent',headers=t['student'],json={'question':'история'}).json()
    assert r['status']=='answered' and len(r['citations'])==1
    assert r['citations'][0]['url']=='https://example.org/isssf-demo'
    assert 'Секретный' not in r['answer']
    with f() as db:assert db.scalar(select(func.count()).select_from(AgentCitation))==1


def test_agent_schedule_conflict(system):
    c,f,t=system
    with f() as db:
        db.add(ScheduleEntry(group_id=1,subject_id=1,teacher_id=1,room_id=1,starts_at=datetime(2026,11,25,6,15,tzinfo=timezone.utc),ends_at=datetime(2026,11,25,7,tzinfo=timezone.utc),source_id=1,published=True));db.commit()
    r=c.post('/api/agent',headers=t['student'],json={'question':'Расписание DEMO-1 2026-11-25'}).json()
    assert r['status']=='conflict' and r['citations']==[]


def test_agent_model_failure_and_recheck(system):
    c,f,t=system
    class Failure:
        def select(self,q,e):raise ValueError('invalid model reply')
    with f() as db:
        r=AgentService(db,db.get(User,1),Failure()).ask('история')
        assert r['status']=='unavailable' and not r['citations']
    class Withdraw:
        def select(self,q,e):
            with f() as other:
                other.get(Material,1).published=False;other.commit()
            return e
    with f() as db:
        r=AgentService(db,db.get(User,1),Withdraw()).ask('история')
        assert r['status']=='insufficient' and not r['citations']


def test_user_block_revokes_session(system):
    c,f,t=system
    assert c.put('/api/users/1',headers=t['admin'],json={'login':'student','full_name':'Учебный студент','role':'student','blocked':True}).status_code==200
    assert c.get('/api/me',headers=t['student']).status_code==401


def test_last_admin_and_secret_not_exposed(system):
    c,f,t=system
    assert c.put('/api/users/3',headers=t['admin'],json={'login':'admin','full_name':'Администратор','role':'student'}).status_code==409
    r=c.get('/api/users',headers=t['admin']);assert 'password_hash' not in r.text
    assert c.get('/').status_code==200
    assert c.get('/openapi.json').status_code==200
