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
