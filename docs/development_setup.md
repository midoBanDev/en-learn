# 개인 영어 학습 앱 실행

1. Python 3.11 이상에서 프로젝트 루트로 이동해 `python -m src.server`를 실행합니다.
2. [학습 화면](http://127.0.0.1:8765)을 같은 PC에서 엽니다. 녹음에는 마이크 권한과 localhost 또는 HTTPS가 필요합니다. 녹음은 창을 닫으면 사라집니다.
3. 기록은 `data/study.sqlite`에 저장됩니다. 종료한 뒤 이 파일을 백업하세요. 개인용 앱으로 접속자 전체가 같은 기록을 사용합니다. 기본 실행 서버를 인터넷에 노출하지 마세요.

## 검증

Node.js 22와 Chrome을 준비하고 `npm ci --ignore-scripts` 후 `python tools/dev/check.py`를 실행합니다. 자동 검사는 별도 임시 폴더를 사용합니다. 수동 확인에는 `python -m src.server --port 8877 --db .tmp/manual/test.sqlite`를 실행한 뒤 [검증 화면](http://127.0.0.1:8877)을 엽니다.

사전 검색어는 한국어 위키낱말사전에 전송됩니다. 학습용 MP3를 따로 준비한 경우에만 `data/voices`에서 재생합니다. 브라우저 음성은 기기 설정에 따라 온라인 서비스를 쓸 수 있습니다.
