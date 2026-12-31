"""English study server. Keep the database outside web/."""
import argparse
import base64
from contextlib import closing
from datetime import datetime, date, timezone, timedelta
from getpass import getpass
import hashlib
import shutil
import ipaddress
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import secrets
import sqlite3

from . import audio, dictionary

ROOT = Path(__file__).parent
LESSONS = json.loads((ROOT / "lessons.json").read_text(encoding="utf-8"))
WORDS = json.loads((ROOT / "words.json").read_text(encoding="utf-8"))
BY_WORD = {w["word"]: w["items"] for w in WORDS}
STATIC = {"index.html": "text/html", "app.js": "text/javascript", "style.css": "text/css",
          "books.svg": "image/svg+xml", "media.js": "text/javascript"}


def today():
    return datetime.now(timezone(timedelta(hours=9))).date()


def init(db, day):
    db.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db)) as con, con:
        con.executescript("""
        BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS course(id INTEGER PRIMARY KEY, start TEXT);
        CREATE TABLE IF NOT EXISTS passed(id INTEGER PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS solved(id INTEGER, step INTEGER, PRIMARY KEY(id,step));
        CREATE TABLE IF NOT EXISTS practice(word TEXT PRIMARY KEY, day TEXT, known INTEGER);
        CREATE TABLE IF NOT EXISTS saved(word TEXT, meaning TEXT, en TEXT, ko TEXT, wiki INTEGER, source TEXT,
                                         PRIMARY KEY(word, meaning));
        """)
        if "source" not in {row[1] for row in con.execute("PRAGMA table_info(saved)")}:
            con.execute("ALTER TABLE saved ADD COLUMN source TEXT")
        con.execute("INSERT OR IGNORE INTO course VALUES (1,?)", (day,))


def deck(con, day):
    start = date.fromisoformat(con.execute("SELECT start FROM course WHERE id=1").fetchone()[0])
    return daily_words(start, day)


def daily_words(start, day):
    offset = (day - start).days % 30 * 13
    return [item["word"] for item in WORDS[offset:offset+13]]


def state(db, day):
    with closing(sqlite3.connect(db)) as con:
        con.row_factory = sqlite3.Row
        con.execute("BEGIN")
        group = deck(con, day)
        return dict(day=day.isoformat(), today=group,
                    solved=[list(r) for r in con.execute("SELECT id,step FROM solved")],
                    passed=[r[0] for r in con.execute("SELECT id FROM passed")],
                    done=[r[0] for r in con.execute("SELECT word FROM practice WHERE known=1 AND day=?", (day,))
                          if r[0] in group],
                    review=[r[0] for r in con.execute("SELECT word FROM practice WHERE known=0 ORDER BY rowid")],
                    saved=[dict(r) for r in con.execute("SELECT * FROM saved ORDER BY rowid DESC")])


def term(obj):
    word = obj.get("word")
    if not isinstance(word, str) or len(word) > 80:
        raise ValueError
    word = " ".join(word.lower().split())
    if not re.fullmatch("[a-z][a-z '-]*", word):
        raise ValueError
    return word


def change(db, day, obj):
    kind = obj.get("type")
    with closing(sqlite3.connect(db)) as con, con:
        con.execute("BEGIN IMMEDIATE")
        if kind == "answer":
            index = obj.get("index")
            if type(index) != int or not 0 <= index < len(LESSONS):
                raise ValueError
            step = obj.get("step")
            steps = LESSONS[index]["steps"]
            if type(step) != int or not 0 <= step < len(steps):
                raise ValueError
            lesson = steps[step]
            if obj.get("answer") not in lesson["choices"]:
                raise ValueError
            if obj["answer"] == lesson["answer"]:
                con.execute("INSERT OR IGNORE INTO solved VALUES (?,?)", (index,step))
                if con.execute("SELECT count(*) FROM solved WHERE id=?", (index,)).fetchone()[0] == len(steps):
                    con.execute("INSERT OR IGNORE INTO passed VALUES (?)", (index,))
        elif kind in ("again", "know"):
            word = term(obj)
            if word not in deck(con, day) and not con.execute(
                    "SELECT 1 FROM practice WHERE word=? AND (known=0 OR (day=? AND known=?))",
                    (word, day, kind=="know")).fetchone():
                raise ValueError
            con.execute("INSERT OR REPLACE INTO practice VALUES (?,?,?)", (word, day, kind == "know"))
        elif kind in ("save", "remove"):
            word = term(obj)
            fields = [obj.get(k, "") for k in ("meaning", "en", "ko")]
            if any(not isinstance(v, str) or len(v) > 600 for v in fields) or not fields[0].strip():
                raise ValueError
            meaning, en, ko = (v.strip() for v in fields)
            if kind == "save":
                source = obj.get("source") or word
                if not isinstance(source, str) or len(source) > 200:
                    raise ValueError
                con.execute("INSERT OR IGNORE INTO saved VALUES (?,?,?,?,?,?)",
                            (word, meaning, en, ko, bool(obj.get("wiki")), source))
            else:
                con.execute("DELETE FROM saved WHERE word=? AND meaning=?", (word, meaning))
        else:
            raise ValueError


class Guests:
    """Store only a hash of each random browser token; never use cookie text as a path."""
    def __init__(self, folder):
        folder.mkdir(parents=True, exist_ok=True)
        self.folder = folder
        self.registry = folder / "visitors.sqlite"
        with closing(sqlite3.connect(self.registry)) as con, con:
            con.execute("CREATE TABLE IF NOT EXISTS visitors(key TEXT PRIMARY KEY, start TEXT NOT NULL)")

    def lookup(self, headers, day, create):
        candidates = [part.strip().partition("=")[2] for line in headers.get_all("Cookie", ())
                      for part in line.split(";") if part.strip().startswith("__Host-enlearn=")]
        token = candidates[0] if len(candidates) == 1 else ""
        row = None
        with closing(sqlite3.connect(self.registry)) as con, con:
            if re.fullmatch("[0-9a-f]{64}", token):
                key = hashlib.sha256(token.encode("ascii")).hexdigest()
                row = con.execute("SELECT start FROM visitors WHERE key=?", (key,)).fetchone()
            if not row:
                if not create:
                    return None
                self.check_space()
                token = secrets.token_hex(32)
                key = hashlib.sha256(token.encode("ascii")).hexdigest()
                con.execute("INSERT INTO visitors VALUES (?,?)", (key, day.isoformat()))
        return self.folder / (key + ".sqlite"), date.fromisoformat(row[0]) if row else day, token

    def check_space(self):
        if shutil.disk_usage(self.folder).free < 2 * 1024**3:
            raise sqlite3.OperationalError("Low disk space")


class Handler(BaseHTTPRequestHandler):
    timeout = 12

    def log_message(self, *args):
        pass

    def reply(self, status, data, content="application/json", byte_range=None, token=None):
        body = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        if token:
            self.send_header("Set-Cookie", f"__Host-enlearn={token}; Path=/; Max-Age=31536000; Secure; HttpOnly; SameSite=Lax")
        if content == "audio/mpeg":
            self.send_header("Accept-Ranges","bytes")
            if byte_range:
                self.send_header("Content-Range",byte_range)
        self.send_header("Content-Type", content if content=="audio/mpeg" else content + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; media-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'")
        if status == 401:
            self.send_header("WWW-Authenticate", 'Basic realm="EN-LEARN"')
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def authorized(self):
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        if host not in self.server.hosts or (origin and origin != "http://" + host):
            self.reply(403, {})
            return False
        if self.server.auth and not secrets.compare_digest(
                self.headers.get("Authorization", "").encode(), self.server.auth):
            self.reply(401, {})
            return False
        return True

    def audio(self, name):
        path = self.server.audio / name
        if name not in audio.FILES or path.is_symlink() or not path.is_file():
            return self.reply(404, {})
        body = path.read_bytes()
        size = len(body)
        interval = self.headers.get("Range")
        if not interval:
            return self.reply(200, body, "audio/mpeg")
        match = re.fullmatch(r"bytes=(\d{0,12})-(\d{0,12})", interval)
        if match and any(match.groups()):
            first, last = match.groups()
            start = int(first) if first else max(0,size-int(last))
            end = min(int(last),size-1) if first and last else size-1
            if start <= end:
                return self.reply(206, body[start:end+1], "audio/mpeg",
                                  f"bytes {start}-{end}/{size}")
        self.reply(416, b"", "audio/mpeg", f"bytes */{size}")

    def do_GET(self):
        if not self.authorized():
            return
        name = self.path[1:] or "index.html"
        if name.startswith("voice/"):
            return self.audio(name[6:])
        if name in STATIC:
            self.reply(200, (ROOT / "web" / name).read_bytes(), STATIC[name])
        elif name == "api/data":
            try:
                day, token = today(), None
                if self.server.guests:
                    db, start, token = self.server.guests.lookup(self.headers, day, create=True)
                    # Only allocate a study file when this visitor actually saves progress.
                    if db.is_file():
                        # A file may exist after an interrupted first save. Repair its schema first.
                        init(db, start)
                        progress = state(db, day)
                    else:
                        progress = dict(day=day.isoformat(), today=daily_words(start, day),
                                        solved=[], passed=[], done=[], review=[], saved=[])
                else:
                    progress = state(self.server.db, day)
                self.reply(200, dict(state=progress, lessons=LESSONS, words=BY_WORD,
                                     clips=audio.available(self.server.audio)), token=token)
            except (OSError, sqlite3.Error):
                self.reply(503, {})
        else:
            self.reply(404, {})

    def do_POST(self):
        if not self.authorized():
            return
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 16384 or self.headers.get_content_type() != "application/json":
                raise ValueError
            obj = json.loads(self.rfile.read(size))
            if not isinstance(obj, dict):
                raise ValueError
            if self.path == "/api/search":
                return self.reply(200, dictionary.search(term(obj), BY_WORD))
            if self.path != "/api/change":
                return self.reply(404, {})
            day = today()
            if obj.get("day") != day.isoformat():
                return self.reply(409, {})
            db = self.server.db
            if self.server.guests:
                profile = self.server.guests.lookup(self.headers, day, create=False)
                if profile is None:
                    return self.reply(403, {})
                self.server.guests.check_space()
                db, start, _ = profile
                init(db, start)
            change(db, day, obj)
            self.reply(200, state(db, day))
        except (ValueError, RecursionError):
            self.reply(400, {})
        except (OSError, sqlite3.Error):
            self.reply(503, {})


def serve(db, port, lan=None, password=None, *, guests=False):
    if guests and lan:
        raise ValueError("HTTPS 프록시용 모드는 내부 주소에서만 열 수 있습니다.")
    if lan and not (any(ipaddress.IPv4Address(lan) in ipaddress.ip_network(net)
                        for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
                    and password and len(password) >= 12 and password.isascii()):
        raise ValueError("사설 IPv4와 영문·숫자 등 12자 이상의 전용 암호가 필요합니다.")
    profiles = Guests(db.parent / (db.name + ".guests")) if guests else None
    if not guests:
        init(db, today())
    server = ThreadingHTTPServer((lan or "127.0.0.1", port), Handler)
    server.db = db
    server.guests = profiles
    server.audio = db.parent / "voices"
    server.auth = b"Basic " + base64.b64encode(("learn:" + password).encode()) if lan else None
    server.hosts = {f"{name}:{server.server_port}" for name in ([lan] if lan else ["localhost", "127.0.0.1"])}
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--db", type=Path, default=ROOT.parent / "data" / "study.sqlite")
    parser.add_argument("--lan")
    parser.add_argument("--guests", action="store_true", help="HTTPS 뒤에서 브라우저별 기록 분리")
    args = parser.parse_args()
    with serve(args.db, args.port, args.lan, getpass("접속 전용 임시 암호: ") if args.lan else None, guests=args.guests) as httpd:
        print(f"http://{args.lan or '127.0.0.1'}:{httpd.server_port}", flush=True)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
