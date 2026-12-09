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
