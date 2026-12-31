"""Local-only preparation of course narration. No secrets are read by the web app."""
import http.client
import json
import re
import threading
import queue
from pathlib import Path
from src.audio import catalog, filename

AUDIO = Path(__file__).resolve().parents[1] / "data" / "voices"
MODEL = "eleven_v4_turbo"


class Halt(Exception):
    """Only fixed, non-sensitive messages can be shown to the user."""


def pending(folder, texts):
    return [s for s in dict.fromkeys(texts) if not (folder / filename(s)).is_file()]


def choose(voices):
    for item in voices:
        labels = item.get("labels") or {}
        if (item.get("category") == "premade"
                and re.fullmatch("[a-zA-Z0-9_-]+", item.get("voice_id", ""))
                and labels.get("accent", "").lower() in ("american","general american","us")
                and labels.get("language","en").lower() in ("english","en","en-us")):
            return item["voice_id"]
    raise Halt("무료 API에서 쓸 수 있는 미국 영어 기본 음성을 찾지 못했어요.")


def budget(account, texts):
    extension = account.get("max_credit_limit_extension",account.get("max_character_limit_extension"))
    allowed = account.get("allowed_to_extend_character_limit")
    if (account.get("tier") != "free" or allowed or extension not in (None, 0)
            or (extension is None and allowed is not False)):
        raise Halt("무료 계정이고 추가 결제가 꺼져 있는지 확인해 주세요.")
    remaining = account["character_limit"] - account["character_count"]
    if remaining < sum((len(t)+1)//2 for t in texts):
        raise Halt("이번 달 무료 잔량이 부족해요. 다음 초기화 이후에 이어서 만들어 주세요.")
    return remaining


def generate(folder, texts, create):
    folder.mkdir(parents=True,exist_ok=True)
    for text in pending(folder,texts):
        path = folder / filename(text)
        data = create(text)
        if len(data)<512 or not (data.startswith(b'ID3') or
                (data[0]==255 and data[1]&224==224)):
            raise Halt("올바른 MP3 파일을 받지 못했어요.")
        temp = path.with_suffix(".part")
        temp.write_bytes(data)
        temp.replace(path)


def run(key, report, cancelled):
    texts = catalog()
    todo = pending(AUDIO, texts)
    if not todo:
        return
    if not key.isascii() or not key.isprintable() or not key:
        raise Halt("키를 다시 확인해 주세요.")
    conn = http.client.HTTPSConnection("api.elevenlabs.io",timeout=30)
    def request(path, payload=None):
        if cancelled.is_set():
            raise Halt("요청을 중지했어요.")
        headers={"xi-api-key":key, "Accept":"audio/mpeg" if payload else "application/json"}
        if payload:
            headers["Content-Type"]="application/json"
        conn.request("POST" if payload else "GET", path,
                     json.dumps(payload).encode() if payload else None, headers)
        r=conn.getresponse()
        if r.status!=200:
            try:
                info=json.loads(r.read(8192)).get("detail",{})
            except (ValueError,AttributeError):
                info={}
            info=info if isinstance(info,dict) else {}
            message=str(info.get("message","")).lower()
            for scope in ("user_read","voices_read","text_to_speech","text_to_speech_write","subscription_read"):
                if scope in message:
                    raise Halt(f"{r.status} · 키에 {scope} 권한을 추가해 주세요.")
            known = {
                "missing_permissions":"키 권한이 부족해요. User 읽기, Voices 읽기, Text to Speech 사용이 필요해요.",
                "invalid_api_key":"유효하지 않은 키예요. ElevenLabs 전용 키를 확인해 주세요.",
                "quota_exceeded":"무료 사용량이 부족해요.",
                "detected_unusual_activity":"무료 계정 사용이 제한됐어요. ElevenLabs에서 계정을 확인해 주세요.",
                "voice_not_found":"기본 음성을 사용할 수 없어요.",
                "model_not_found":"v4 Turbo를 사용할 수 없어요.",
                "paid_plan_required":"유료 요금제가 필요한 요청이에요.",
                "invalid_request":"요청 형식을 확인해 주세요.",
            }
            for field in ("status","code","type"):
                code=str(info.get(field,""))
                if code in known:
                    raise Halt(f"{r.status} · "+known[code])
            if "permission" in message:
                raise Halt(f"{r.status} · API 키의 권한이 부족해요.")
            detail = {
                401:"키 또는 요청 권한을 확인해 주세요.",
                402:"무료로 생성할 수 없어요.",
                403:"계정 또는 키의 권한이 부족해요.",
                404:"모델이나 음성, 연결 주소를 확인해 주세요.",
                429:"사용 한도에 도달했어요. 잠시 후 다시 시도해 주세요."
            }.get(r.status,"요청이 거절됐어요.")
            raise Halt(f"{r.status} · {detail}")
        body=r.read(4000000)
        if payload:
            if r.getheader("Content-Type","").split(";")[0] not in ("audio/mpeg","audio/mp3"):
                raise Halt("음성 응답을 확인할 수 없어요.")
            return body
        return json.loads(body)
    try:
        report("무료 사용량 확인 중")
        budget(request("/v1/user/subscription"),todo)
        report("미국 영어 음성 확인 중")
        voice=choose(request("/v2/voices?voice_type=default&page_size=100")["voices"])
        settings=AUDIO/"selection.json"
        selected=dict(model=MODEL,voice=voice)
        if settings.exists():
            prior=json.loads(settings.read_text(encoding="utf-8"))
            if prior!=selected:
                raise Halt("이미 생성한 음성과 현재 기본 음성이 달라요. 설정을 확인해 주세요.")
        report("미국 영어 음성 생성 중")
        for n,text in enumerate(todo):
            if n==1 or (n and n%25==0):
                budget(request("/v1/user/subscription"),todo[n:])
            generate(AUDIO,[text],lambda s:request(
                f"/v1/text-to-speech/{voice}?output_format=mp3_44100_128",
                {"text":s,"model_id":MODEL,"language_code":"en"}))
            if n==0:
                settings.write_text(json.dumps(selected),encoding="utf-8")
            report(f"저장 완료 {len(texts)-len(todo)+n+1} / {len(texts)}")
    finally:
        conn.close()

def window():
    import tkinter as tk
    from tkinter import ttk
    root=tk.Tk()
    root.title("Enlearn · 미국 영어 음성 준비")
    root.resizable(False,False)
    panel=ttk.Frame(root,padding=24)
    panel.pack()
    ttk.Label(panel,text="미국 영어 음성 준비",font=("Malgun Gothic",16,"bold")).pack(anchor="w")
    ttk.Label(panel,text="ElevenLabs 전용 API 키를 입력하세요. 이 창에서만 사용합니다.\n무료 계정과 잔량을 확인한 뒤 영어 표현과 예문만 보냅니다.\n이미 만든 음성은 다시 요청하지 않아요.",justify="left").pack(anchor="w",pady=12)
    entry=ttk.Entry(panel,width=52,show="•",exportselection=False)
    entry.pack(fill="x")
    status=tk.StringVar(value="입력한 키를 파일이나 로그에 저장하지 않습니다.")
    ttk.Label(panel,textvariable=status,wraplength=380,justify="left").pack(anchor="w",pady=12)
    events=queue.Queue()
    cancelled=threading.Event()

    def report(msg):
        events.put(("progress",msg))

    def worker(key):
        try:
            run(key,report,cancelled)
        except Halt as error:
            events.put(("halt",str(error)))
        except Exception:
            events.put(("halt","연결 또는 파일 저장 실패. 인터넷 연결과 폴더 권한을 확인해 주세요."))
        else:
            events.put(("done","모든 음성을 준비했어요. 학습 화면을 새로 열어 주세요."))

    def poll():
        while not events.empty():
            kind,msg=events.get()
            status.set(msg)
            print(msg,flush=True)
            if kind=="halt":
                entry.configure(state="normal")
                btn.configure(state="normal")
                entry.focus_set()
            elif kind=="done":
                btn.configure(text="닫기",command=root.destroy,state="normal")
        root.after(200,poll)

    def start():
        value=entry.get().strip()
        if not value.isascii() or " " in value:
            status.set("ElevenLabs에서 복사한 원래 키만 입력해 주세요.")
            return
        if not value:
            status.set("API 키를 입력해 주세요.")
            return
        entry.delete(0,"end")
        entry.configure(state="disabled")
        btn.configure(state="disabled")
        threading.Thread(target=worker,args=(value,),daemon=True).start()

    def close():
        cancelled.set()
        root.destroy()
    btn=ttk.Button(panel,text="무료 한도 확인 후 생성",command=start)
    btn.pack(fill="x",ipady=6)
    root.protocol("WM_DELETE_WINDOW",close)
    poll()
    root.attributes("-topmost",True)
    root.after(1000,lambda:root.attributes("-topmost",False))
    entry.focus_set()
    print("입력 창 준비",flush=True)
    root.mainloop()


if __name__=="__main__":
    window()
