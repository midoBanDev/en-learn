import base64
import json
from http.client import HTTPConnection
from threading import Thread
import tempfile
import unittest
from pathlib import Path
from datetime import date, timedelta
from unittest.mock import patch

from src import server, dictionary


class Content(unittest.TestCase):
    def test_course(self):
        self.assertEqual(len(server.LESSONS), 21)
        for i, unit in enumerate(server.LESSONS):
            self.assertTrue(unit["title"])
            self.assertEqual(len(unit["steps"]),3)
            self.assertEqual(len({s["question"] for s in unit["steps"]}),3)
            for lesson in unit["steps"]:
                self.check_step(i, lesson)

    def check_step(self, i, lesson):
            for k in ('rule','en','ko','question','why'):
                self.assertTrue(lesson[k].strip())
            self.assertEqual(len(set(lesson['choices'])), 3)
            self.assertIn(lesson['answer'], lesson['choices'])
            if i in [5,10,14,20]:
                self.assertGreaterEqual(lesson['question'].count('. '),3)

    def test_decks(self):
        self.assertEqual(len(server.WORDS),390)
        for n in range(30):
            group = server.WORDS[n*13:n*13+13]
            self.assertEqual([' ' in w['word'] for w in group], [False]*10+[True]*3)
        self.assertEqual(len(server.BY_WORD),390)
        for word, meanings in server.BY_WORD.items():
            for item in meanings:
                self.assertIn(word, item['en'].lower())
                self.assertTrue(item['ko'] and item['meaning'])
        for word in ('run','take','get','book','make'):
            self.assertGreaterEqual(len(server.BY_WORD[word]), 2)

    def test_wiki(self):
        # Reconstructed structures from ko.wiktionary.org (get, run, take, schedule).
        sample = """== 스웨덴어 ==
# 염소
== 영어 ==
=== 동사 ===
# [[달리다]].
:* '''1-1.''' (자) [[뛰다]].
::* We '''run''' home. 우리는 집으로 달려간다.
:* 유의어: race
# [[간직하다]]
: Keep it. 간직해. [[File:test.ogg]]
# (타) 받다
:*
:* He takes it.
* '''8-1.''' 집어 들다
*유의어: grab
*관용구: Take it easy.
====숙어====
:* Take a seat. 자리에 앉다.
# 이동하다
#: {{예문|en|Let's move.|이동합시다.}}
== 일본어 ==
# 제외"""
        senses = dictionary.parse(sample)
        self.assertEqual(len(senses),6)
        self.assertEqual(senses[5]["ko"],"이동합시다.")
        self.assertEqual(senses[4], dict(meaning="집어 들다",en="",ko="",wiki=True))
        self.assertEqual(senses[1]['en'], 'We run home.')
        self.assertEqual(senses[2]['ko'], '간직해.')
        self.assertEqual(senses[3]['en'], 'He takes it.')
        self.assertEqual(dictionary.parse('== 독일어 ==\n# 아침'), [])

    def test_titles(self):
        with patch.object(dictionary,'request_pages',return_value=[
             dict(title="monday",missing=True),dict(title="Monday",revisions=[{"slots":{"main":{"content":"== 영어 ==\n# 월요일"}}}])]) as get:
            self.assertEqual(dictionary.fetch('monday')[0]['source'],'Monday')
            self.assertIn("Monday",get.call_args.args[0])

    def test_example_formats(self):
        sample = """== 영어 ==
# 행복한
#* Are you happy? - Yes, we are. 행복하세요? 네.
# 집
#: They built a house. 집을 지었다.
# 시간
:* {{lang|en|What time is it?}}몇 시예요?
# 쉴 시간
:* Let's take a break. 10분 쉬어요.
# 알다
:* I know: 알고 있어요.
# 사과
#: {{예문|en|I eat an [[apple]].|사과를 먹어요.}}
# 과목
:* A school subject. [학교] 과목.
# 신청하다
:* I applied for the job.
:* Apply now! 지금 신청하세요.
# (사회적으로 만나다)
:*{{예문|en|[[see you|'''See''' you]].|(나중에) [[만나다|만나요]].}}
# 가지고 있다
:* (부정문) You haven't aged at all. 당신은 어쩜 하나도 늙지 않았군요.
"""
        result = dictionary.parse(sample)
        self.assertEqual(len(result),10)
        self.assertEqual(result[0]['en'],'Are you happy? - Yes, we are.')
        self.assertEqual(result[1]['ko'],'집을 지었다.')
        self.assertEqual(result[2]['en'],'What time is it?')
        self.assertEqual(result[3]['ko'],'10분 쉬어요.')
        self.assertEqual(result[4]['ko'],'알고 있어요.')
        self.assertEqual(result[5]['en'],'I eat an apple.')
        self.assertEqual(result[6]['ko'],'[학교] 과목.')
        self.assertEqual(result[7]['ko'],'지금 신청하세요.')
        self.assertEqual(result[8]['en'],'See you.')
        self.assertEqual(result[8]['ko'],'(나중에) 만나요.')
        self.assertEqual(result[9]['en'],"You haven't aged at all.")
        self.assertEqual(result[9]['ko'],'당신은 어쩜 하나도 늙지 않았군요.')
        for item in result:
            for field in ('meaning','en','ko'):
                self.assertNotRegex(item[field], r'\[\[|\]\]|\{\{|\}\}')

    def test_nested_examples(self):
        page="""== 영어 ==
# 시기
#* {{ux|en|We had a great time.|우리는 즐거운 시간을 보냈다.|source=sample}}
## 기록하다
##: {{예문|en|Make a note of it.|적어 두세요.}}
# 좋은
::* '''2016''', [https://example.org author]
:::* How are you? 잘 지내요? / Not too good. 별로예요.
# 좋은 결과
:* {{lang|en|Is it good?}}괜찮아요?
# 동작을 끝내다
:* We finish our work 일을 마치다
# 첫째
:* She came by bus. 그녀는 버스로 왔어요.
"""
        rows=dictionary.parse(page)
        self.assertEqual([s["en"] for s in rows], [
            "We had a great time.", "Make a note of it.", "How are you? / Not too good.",
            "Is it good?", "We finish our work", "She came by bus."])
        self.assertEqual(rows[0]["ko"],"우리는 즐거운 시간을 보냈다.")
        self.assertEqual(rows[2]["ko"],"잘 지내요? / 별로예요.")

    def test_search(self):
        with patch.object(dictionary,'fetch',side_effect=OSError):
            self.assertTrue(dictionary.search('  RUN ',server.BY_WORD)['failed'])
            self.assertGreater(len(dictionary.search('run',server.BY_WORD)['items']),1)
        with patch.object(dictionary,'fetch',return_value=[]):
            self.assertEqual(dictionary.search('xxxz',server.BY_WORD),dict(items=[],failed=False))


class Records(unittest.TestCase):
    def setUp(self):
        Path(".tmp/verify").mkdir(exist_ok=True, parents=True)
        self.db = Path(tempfile.mkdtemp(dir=".tmp/verify")) / 'test.db'
        self.day = date(2026,12,31)
        server.init(self.db, self.day)

    def test_persistence(self):
        first = server.state(self.db, self.day)
        word = first['today'][0]
        for _ in range(2):
            server.change(self.db, self.day, dict(type='again',word=word))
        server.init(self.db, self.day)
        tomorrow = self.day+timedelta(days=1)
        second = server.state(self.db, tomorrow)
        self.assertEqual(second['review'],[word])
        self.assertFalse(set(first['today']) & set(second['today']))
        self.assertEqual(second['done'],[])
        server.change(self.db, tomorrow, dict(type='know',word=word))
        server.change(self.db, tomorrow, dict(type='know',word=word))
        self.assertFalse(server.state(self.db, tomorrow)['review'])
        self.assertEqual(first['today'],server.state(self.db,self.day+timedelta(days=30))['today'])

    def test_server(self):
        with server.serve(self.db,0) as app:
            thread = Thread(target=app.serve_forever, daemon=True)
            thread.start()
            def fetch(path, body=None, **headers):
                conn = HTTPConnection(*app.server_address, timeout=3)
                headers.setdefault('Content-Type','application/json')
                conn.request("POST" if body else "GET",path,body,headers)
                resp = conn.getresponse()
                resp.read()
                conn.close()
                return resp.status
            try:
                self.assertEqual(fetch('/api/data'),200)
                self.assertEqual(fetch('/api/data',Host='other.test'),403)
                self.assertEqual(fetch('/api/change','{}',Origin='http://other.test'),403)
                self.assertEqual(fetch('/../data/study.sqlite'),404)
                self.assertEqual(fetch('/server.py'),404)
                self.assertEqual(fetch('/api/change','[]'),400)
                self.assertEqual(fetch('/api/change','{"day":"2001-01-01"}'),409)
                app.auth=b"Basic "+base64.b64encode(b"learn:dummy-test")
                app.hosts={'192.168.1.2:8765'}
                host='192.168.1.2:8765'
                self.assertEqual(fetch('/api/data',Host=host),401)
                self.assertEqual(fetch('/api/data',Host=host,Authorization=app.auth.decode()),200)
                self.assertEqual(fetch('/api/data',Host=host,Authorization=app.auth.decode(),
                                       Origin='http://another.test'),403)
            finally:
                app.shutdown()
                thread.join()
        for host in ('0.0.0.0','192.168.1.2'):
            with self.assertRaises(ValueError):
                server.serve(self.db,0,host)

    def test_guest_records(self):
        import json
        from http.cookies import SimpleCookie

        def call(cookie=None, action=None):
            conn = HTTPConnection(*app.server_address, timeout=5)
            headers = {"Content-Type": "application/json"}
            if cookie:
                headers["Cookie"] = cookie
            if action is None:
                conn.request("GET", "/api/data", headers=headers)
            else:
                conn.request("POST", "/api/change", json.dumps(dict(day=server.today().isoformat(), **action)), headers)
            r = conn.getresponse()
            result = r.status, r.getheader("Set-Cookie"), json.loads(r.read())
            conn.close()
            return result

        def open_guest():
            status, header, data = call()
            self.assertEqual(status, 200)
            token = SimpleCookie(header)["__Host-enlearn"]
            self.assertTrue(token["secure"] and token["httponly"])
            self.assertEqual(token["path"], "/")
            self.assertFalse(token["domain"])
            self.assertEqual(token["samesite"], "Lax")
            self.assertNotIn(token.value, json.dumps(data))
            return header.split(";")[0]

        for attempt in range(2):
            with server.serve(self.db, 0, guests=True) as app:
                thread = Thread(target=app.serve_forever, daemon=True)
                thread.start()
                try:
                    if attempt == 0:
                        a, b = open_guest(), open_guest()
                        self.assertNotEqual(a, b)
                        # A stopped first save can leave a file with only the first table.
                        import sqlite3
                        def interrupt(db, day):
                            con = sqlite3.connect(db)
                            try:
                                con.execute("CREATE TABLE course(id INTEGER PRIMARY KEY, start TEXT)")
                            finally:
                                con.close()
                            raise sqlite3.OperationalError("interrupted")
                        with patch.object(server, "init", interrupt):
                            for cookie in (a, b):
                                self.assertEqual(call(cookie, dict(type="again", word="run"))[0], 503)
                        self.assertEqual(call(a)[0], 200)
                        self.assertEqual(call(b, dict(type="save",word="read",meaning="읽다"))[0], 200)
                        for action in (dict(type="save",word="run",meaning="달리다"),
                                       dict(type="again",word="run"),
                                       dict(type="know",word="wake up"),
                                       dict(type="answer",index=0,step=0,answer=server.LESSONS[0]["steps"][0]["answer"])):
                            self.assertEqual(call(a,action)[0],200)
                        self.assertEqual(call(b,dict(type="save",word="read",meaning="읽다"))[0],200)
                    for cookie in [None,"__Host-enlearn=../x","__Host-enlearn="+"a"*64]:
                        self.assertEqual(call(cookie,dict(type="know",word="run"))[0],403)
                    _, replacement, fresh=call("__Host-enlearn="+"a"*64)
                    self.assertNotIn("a"*64,replacement)
                    self.assertFalse(fresh["state"]["saved"])
                    one=call(a)[2]["state"]
                    two=call(b)[2]["state"]
                    self.assertEqual([s["meaning"] for s in one["saved"]],["달리다"])
                    self.assertEqual([s["meaning"] for s in two["saved"]],["읽다"])
                    self.assertEqual(one["solved"],[[0,0]])
                    self.assertEqual(one["review"],["run"])
                    self.assertEqual(one["done"],["wake up"])
                    for field in ("solved","review","done"):
                        self.assertEqual(two[field],[])
                    self.assertEqual(server.state(self.db,self.day)["saved"],[])
                finally:
                    app.shutdown()
                    thread.join()

    def test_steps(self):
        for index, unit in enumerate(server.LESSONS):
            for step,item in enumerate(unit['steps']):
                server.change(self.db, self.day,dict(type="answer",index=index,step=step,answer=item['answer']))
                saved=server.state(self.db,self.day)
                self.assertEqual(index in saved['passed'],step==2)
                self.assertIn([index,step],saved['solved'])

    def test_invalid(self):
        for obj in ({},dict(type='answer',index=-1),dict(type='know',word='<x>'),
                    dict(type='save',word='hi',meaning=' ')):
            with self.assertRaises(ValueError):
                server.change(self.db,self.day,obj)
        self.assertFalse(server.state(self.db,self.day)['passed'])
