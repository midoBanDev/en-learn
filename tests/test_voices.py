import tempfile
import unittest
from pathlib import Path
from tools import voices


class Voices(unittest.TestCase):
    def setUp(self):
        Path(".tmp/verify").mkdir(parents=True, exist_ok=True)
        self.folder=Path(tempfile.mkdtemp(dir=".tmp/verify"))
        self.texts=["run", "I run.", "run"]
        self.account=dict(tier="free", character_limit=10000, character_count=0,
                          allowed_to_extend_character_limit=False)
        self.voice=dict(voice_id="abc123",category="premade",labels=dict(accent="American",language="en"))

    def test_preflight(self):
        for diff in [dict(tier="starter"),dict(character_count=9999),
                     dict(allowed_to_extend_character_limit=True),dict(max_credit_limit_extension=100)]:
            with self.assertRaises(voices.Halt):
                voices.budget(self.account | diff, self.texts)
        self.assertEqual(voices.choose([self.voice]), "abc123")
        for diff in [dict(labels=dict(accent="British")),dict(category="professional")]:
            with self.assertRaises(voices.Halt):
                voices.choose([self.voice | diff])

    def test_stops_and_resumes(self):
        calls=[]
        frame=b'\xff\xfb\x90\x00'+bytes(413)
        def create(text):
            calls.append(text)
            if len(calls)==2:
                raise voices.Halt("중단")
            return frame*5
        with self.assertRaises(voices.Halt):
            voices.generate(self.folder,self.texts,create)
        self.assertEqual(calls,["run","I run."])
        voices.generate(self.folder,self.texts,create)
        self.assertEqual(calls,["run","I run.","I run."])
        self.assertEqual(len(list(self.folder.glob("*.mp3"))),2)
        self.assertEqual(voices.pending(self.folder,self.texts),[])
        with self.assertRaises(voices.Halt):
            voices.generate(self.folder,["bad"],lambda t:b"<html>failed</html>")

    def test_media(self):
        from http.client import HTTPConnection
        from threading import Thread
        from src import server
        with server.serve(self.folder/"state.sqlite",0) as app:
            frame=b'\xff\xfb\x90\x00'+bytes(413)
            voices.generate(app.audio,["run"],lambda t:frame*5)
            worker=Thread(target=app.serve_forever,daemon=True)
            worker.start()
            try:
                for interval, expected in [("bytes=0-1",206), ("bytes=8000-",416),("",200)]:
                    c=HTTPConnection(*app.server_address,timeout=2)
                    c.request("GET","/voice/"+voices.filename("run"),headers={"Range":interval})
                    res=c.getresponse()
                    self.assertEqual(res.status,expected)
                    if expected==206:
                        self.assertEqual(res.read(),frame[:2])
                        self.assertEqual(res.getheader("Content-Range"),"bytes 0-1/2085")
                    c.close()
            finally:
                app.shutdown()
                worker.join()

    def test_only_course_text(self):
        items=voices.catalog()
        self.assertIn("wake up",items)
        self.assertIn("I wake up at six.",items)
        self.assertEqual(len(items),len(set(items)))
        self.assertTrue(all(t.isascii() for t in items))
        self.assertGreater(len(items),800)
