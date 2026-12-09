import pytest
from fastapi import HTTPException
from test_system import system
from app.search import terms


def test_query_normalization_and_short_terms():
    assert terms('ИИ ＡＩ ии') == ['ии', 'ai']
    assert terms('история ИСТОРИЯ') == ['история']


def test_query_without_meaning_does_not_list_materials(system):
    c,f,t=system
    for q in ('что', '???', 'для'):
        assert c.get('/api/search',params={'q':q},headers=t['student']).json()==[]
    assert c.get('/api/search?category=study_groups',headers=t['student']).json()
    r=c.post('/api/agent',headers=t['student'],json={'question':'что ???'}).json()
    assert r['status']=='clarify' and r['citations']==[]


def test_query_length_limit(system):
    c,f,t=system
    with pytest.raises(HTTPException):terms('я'*2001)
    assert c.get('/api/search',params={'q':'я'*2001},headers=t['student']).status_code==422


def test_schedule_filters_and_query(system):
    c,f,t=system
    base={'category':'schedule_entries','group_id':1,'on_date':'2026-11-25'}
    for extra in ({'teacher_id':1,'room_id':1},{'q':'дисциплина'}):
        assert len(c.get('/api/search',params=base|extra,headers=t['student']).json())==1
    for extra in ({'teacher_id':999},{'room_id':999},{'q':'несуществующиймаркер'}):
        assert c.get('/api/search',params=base|extra,headers=t['student']).json()==[]
    assert c.get('/api/search',params=base|{'room_id':0},headers=t['student']).status_code==422


def test_filter_options_pages_and_publication(system):
    from app.models import StudyGroup
    c,f,t=system
    with f() as db:
        db.add_all([StudyGroup(id=2,name='DEMO-2',source_id=1,published=False),StudyGroup(id=3,name='DEMO-3',source_id=1,published=True)])
        db.commit()
    first=c.get('/api/options/study_groups?limit=1',headers=t['student']).json()
    assert [v['id'] for v in first['items']]==[1] and first['next_cursor']==1
    second=c.get('/api/options/study_groups?limit=1&after_id=1',headers=t['student']).json()
    assert [v['id'] for v in second['items']]==[3] and second['next_cursor'] is None
    for url in ('/api/options/materials','/api/options/teachers?limit=101','/api/options/rooms?after_id=-1'):
        assert c.get(url,headers=t['student']).status_code==422


def test_department_filter_and_filter_controls(system):
    c,f,t=system
    assert len(c.get('/api/search?category=teachers&department_id=1',headers=t['student']).json())==1
    assert c.get('/api/search?category=teachers&department_id=999',headers=t['student']).json()==[]
    html=c.get('/').text
    assert all(f'id="{name}"' in html for name in ('teacherFilter','roomFilter','departmentFilter'))


@pytest.mark.parametrize('kind,question', [('material','история'),('source','история'),('department','преподаватель')])
def test_agent_rejects_changed_context(system,kind,question):
    from app.models import Material,Source,Department,User,AgentCitation
    from app.agent import AgentService
    from sqlalchemy import select,func
    c,f,t=system
    class Change:
        def select(self,q,e):
            assert e
            with f() as db:
                obj=db.get({'material':Material,'source':Source,'department':Department}[kind],1)
                obj.version+=1
                if kind=='source':obj.url='https://example.org/revised-source'
                elif kind=='material':obj.body='Полностью изменённый текст'
                else:obj.name='Изменённая учебная кафедра'
                db.commit()
            return e
    with f() as db:
        result=AgentService(db,db.get(User,1),Change()).ask(question)
        assert result['status']=='insufficient' and result['citations']==[]
        assert db.scalar(select(func.count()).select_from(AgentCitation))==0


def test_agent_rechecks_block_during_model_call(system):
    from app.models import User,AgentRequest
    from app.agent import AgentService
    from sqlalchemy import select,func
    c,f,t=system
    class Block:
        def select(self,q,e):
            with f() as db:db.get(User,1).blocked=True;db.commit()
            return e
    with f() as db:
        with pytest.raises(HTTPException) as exc:AgentService(db,db.get(User,1),Block()).ask('история')
        assert exc.value.status_code==401
        assert db.scalar(select(func.count()).select_from(AgentRequest))==0


def test_schedule_evidence_covers_related_versions(system):
    from app.models import User
    from app.search import SearchService
    c,f,t=system
    with f() as db:
        result=SearchService(db,db.get(User,1)).run(category='schedule_entries',group_id=1,on_date='2026-11-25')[0]
        assert {v[0] for v in result['context_versions']}=={'schedule_entries','sources','study_groups','subjects','teachers','rooms','departments'}
