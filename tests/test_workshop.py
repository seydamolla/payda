import pytest
from fastapi.testclient import TestClient
from backend.main import create_app
from backend import tutor

R="/api/v1/learn"

@pytest.fixture
def browser(tmp_path):
    with TestClient(create_app(tmp_path/"workshop.db"),base_url="http://localhost") as c:
        yield c

def publish(c):
    payload={"lesson":c.get(R+"/example").json(),"name":"8-A","approved":True}
    result=c.post(R+"/publish",json=payload)
    assert result.status_code==201,result.text
    return result.json()

def answer(c,d,text,confidence="sure"):
    return c.post(R+"/answer",headers={"x-attempt":d["id"]},json=dict(step=d["step"],choice=d["question"]["options"].index(text),confidence=confidence))

def test_classroom(browser):
    c=browser
    r=publish(c)
    path=R+"/rooms/"+r["code"]
    owner={"x-owner":r["key"]}
    assert c.get(path,headers={"x-owner":"guess"}).status_code==403
    for choice,route in [("30 TL","strategy"),("15 TL","foundation")]:
        first=c.post(path+"/join").json()
        assert set(first["question"])=={"options","prompt"}
        assert set(first)=={"id","step","question","skill","feedback"}
        probe=answer(c,first,"100 TL").json()
        assert probe["step"]=="probe"
        assert answer(c,first,"100 TL").status_code==409
        final=answer(c,probe,choice).json()
        assert final["feedback"]["route"]==route
        assert final["step"]=="transfer"
        assert answer(c,final,"198 TL").json()["step"]=="done"
        assert answer(c,final,"198 TL").status_code==409
    stats=c.get(path,headers=owner).json()
    assert stats["routes"]=={"foundation":1,"strategy":1}
    assert stats["initial"]==0 and stats["transfer"]==stats["confident_errors"]==2
    assert c.delete(path,headers={"x-owner":"guess"}).status_code==403
    assert c.delete(path,headers=owner).is_success
    assert c.post(path+"/join").status_code==404

@pytest.mark.parametrize("confidence,step",[("sure","transfer"),("guess","probe"),("unsure","probe")])
def test_solo(browser,confidence,step):
    d=browser.post(R+"/solo").json()
    assert answer(browser,d,"96 TL",confidence).json()["step"]==step

def test_gate(browser):
    lesson=tutor.example().model_dump()
    data=dict(name="8A",approved=False,lesson=lesson)
    assert browser.post(R+"/publish",json=data).status_code==409
    data["approved"]=True
    lesson["strategy"]="Son sorunun cevabı: 198 TL"
    assert browser.post(R+"/publish",json=data).status_code==422
    data["lesson"]=tutor.example().model_dump()
    data["lesson"]["transfer"].update(correct="A",wrong=["B","C"])
    assert browser.post(R+"/publish",json=data).status_code==422

def test_document_and_ai(browser,monkeypatch):
    c=browser
    text="Oran ve yüzde işlemleri"
    assert c.post("/api/documents/extract",data={"text":text}).json()["pages"][0]["text"]==text
    monkeypatch.setattr(tutor,"generate",lambda source,goal:tutor.example())
    assert c.post(R+"/draft",json=dict(source=text,goal="Yüzde")).is_success
    assert "correct" not in c.post(R+"/solo",json=dict(source=text,goal="Yüzde")).json()["question"]
    assert c.get("/atolye/").is_success
