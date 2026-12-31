"""검사 명령. 이 프로젝트의 모든 검사를 차례로 실행한다.

    python tools/dev/check.py

마지막 줄이 `검사 통과`면 성공이고 종료 코드는 0이다.
"""

from __future__ import annotations

import os
import shutil
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

NODE = shutil.which("node")
if not NODE:
    bundled = Path.home()/".cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe"
    NODE = str(bundled) if bundled.exists() else "node"
os.environ["PYTHON"] = sys.executable
COMMANDS: list[tuple[str, list[str]]] = [
    ("학습 자료와 서버", [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"]),
    ("모바일 학습", [NODE, "tests/journeys/mobile.cjs"]),
]

AGENTS_MAX_LINES = 100
SKIP_DIRS = {".git", ".tmp", ".venv", "node_modules", "dist", "build", "__pycache__"}
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
PLANS = ROOT / "docs" / "exec-plans"
COMPLETED_MAX = 2  # 끝난 작업 폴더는 가장 늦게 끝난 2개만 둔다.
STATE = re.compile(r"^\s*-\s*상태\s*:\s*(.*)$")
# 끝난 작업의 상태 줄: `- 상태: 완료 (2026-12-23 09:18)`
FINISHED_AT = re.compile(r"완료\s*\(\s*(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})")
FENCE = re.compile(r"(`{3,}|~{3,})")  # 코드 블록을 여닫는 줄: ``` 또는 ~~~ (더 길어도 된다)


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def check_entry() -> list[str]:
    """진입 지침이 짧고, Claude Code가 같은 지침을 읽는지 확인한다."""
    errors = []
    agents = ROOT / "AGENTS.md"
    if not agents.is_file():
        return ["AGENTS.md가 없다."]
    lines = len(read(agents).splitlines())
    if lines > AGENTS_MAX_LINES:
        errors.append(f"AGENTS.md가 {lines}줄이다. {AGENTS_MAX_LINES}줄 이내로 줄인다.")
    claude = ROOT / "CLAUDE.md"
    if not claude.is_file() or "@AGENTS.md" not in read(claude).split():
        errors.append("CLAUDE.md에 `@AGENTS.md` 줄이 없다.")
    return errors


def markdown_files() -> list[Path]:
    return [
        path
        for path in ROOT.rglob("*.md")
        if not SKIP_DIRS.intersection(path.relative_to(ROOT).parts)
    ]


def inside(path: Path, folder: Path) -> bool:
    return path == folder or folder in path.parents


def visible_lines(path: Path) -> list[tuple[int, str]]:
    """코드 블록 밖의 줄만 돌려준다. 코드 블록 속의 글은 예시다.

    코드 블록은 ``` 나 ~~~ 로 열고, 같은 글자를 같은 개수 이상 쓴 줄로 닫는다.
    그래서 ```` 로 연 블록 속의 ``` 나, ~~~ 로 연 블록 속의 ``` 는 블록을 닫지 않는다.
    """
    lines, fence = [], ""
    for number, line in enumerate(read(path).splitlines(), start=1):
        stripped = line.lstrip(" \t")
        marker = FENCE.match(stripped)
        if fence:
            closes = marker and marker.group(1)[0] == fence[0] and len(marker.group(1)) >= len(fence)
            if closes and not stripped[len(marker.group(1)):].strip():
                fence = ""
        elif marker:
            fence = marker.group(1)
        else:
            lines.append((number, line))
    return lines


def links_in(path: Path) -> list[tuple[int, str, Path]]:
    """문서 안에서 다른 파일로 가는 연결을 (줄 번호, 적힌 글, 가리키는 경로)로 돌려준다."""
    links = []
    for number, line in visible_lines(path):
        for target in LINK.findall(re.sub(r"`[^`]*`", "", line)):
            target = target.split("#", 1)[0]
            if target and not re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*:", target):
                links.append((number, target, (path.parent / target).resolve()))
    return links


def check_links() -> list[str]:
    """문서 안의 연결이 실제로 있는 파일을 가리키는지 확인한다.

    끝난 작업의 문서(`completed/`)는 지난 기록이라 그 안의 연결은 보지 않는다.
    """
    errors = []
    completed = (PLANS / "completed").resolve()
    for path in markdown_files():
        if inside(path.resolve(), completed):
            continue
        for number, target, resolved in links_in(path):
            if not resolved.exists():
                where = path.relative_to(ROOT).as_posix()
                errors.append(f"{where}:{number} 연결이 가리키는 파일이 없다: {target}")
    return errors


def state_of(folder: Path) -> str:
    """작업 폴더의 계획서에서 코드 블록 밖의 첫 상태 줄에 적힌 값을 돌려준다."""
    plan = folder / "plan.md"
    if plan.is_file():
        for _, line in visible_lines(plan):
            state = STATE.match(line)
            if state:
                return state.group(1).strip()
    return ""


def check_active_work() -> list[str]:
    """진행 중인 작업 폴더가 현황에서 연결로 닿고, 끝난 작업 폴더가 남아 있지 않은지 확인한다."""
    errors = []
    active = PLANS / "active"
    if not active.is_dir():
        return errors
    status_file = ROOT / "docs" / "STATUS.md"
    listed = [resolved for _, _, resolved in links_in(status_file)] if status_file.is_file() else []
    for folder in sorted(item for item in active.iterdir() if item.is_dir()):
        where = folder.relative_to(ROOT).as_posix()
        if state_of(folder).startswith("완료"):
            errors.append(f"{where} 작업이 완료로 적혀 있다. 폴더를 docs/exec-plans/completed/로 옮긴다.")
        elif not any(target.is_file() and target.suffix.lower() == ".md" and inside(target, folder.resolve()) for target in listed):
            errors.append(
                f"{where} 작업의 문서로 가는 연결이 docs/STATUS.md에 없다. "
                "진행 중이면 STATUS.md에 계획서로 가는 연결을 적고, 끝났으면 폴더를 docs/exec-plans/completed/로 옮긴다."
            )
    return errors


def check_completed_work() -> list[str]:
    """끝난 작업 폴더가 가장 늦게 끝난 2개만 남아 있는지 확인한다.

    끝난 순서는 폴더 이름이 아니라 계획서 상태 줄의 끝난 시각으로 정한다.
    끝난 시각이 없는 폴더는 가장 먼저 끝난 것으로 본다.
    """
    completed = PLANS / "completed"
    if not completed.is_dir():
        return []
    folders = []
    for folder in (item for item in completed.iterdir() if item.is_dir()):
        finished = FINISHED_AT.match(state_of(folder))
        folders.append((f"{finished.group(1)} {finished.group(2)}" if finished else "", folder.name, folder))
    folders.sort()
    errors = []
    for finished_at, _, folder in folders[: max(len(folders) - COMPLETED_MAX, 0)]:
        where = folder.relative_to(ROOT).as_posix()
        when = f"끝난 시각 {finished_at}" if finished_at else "계획서에 끝난 시각이 없어 가장 먼저 끝난 것으로 봤다"
        errors.append(
            f"{where} 를 지운다({when}). 끝난 작업 폴더는 가장 늦게 끝난 {COMPLETED_MAX}개만 둔다. "
            f"`git rm -r {where}`로 지운다."
        )
    return errors


def run_command(command: list[str]) -> list[str]:
    if command[0] == NODE and not (ROOT / "node_modules/playwright/package.json").exists():
        return ["Node.js 22와 Chrome을 준비한 후 npm ci --ignore-scripts를 실행하세요."]
    try:
        result = subprocess.run(command, cwd=ROOT)
    except OSError as error:
        return [f"실행하지 못했다: {error}"]
    return [] if result.returncode == 0 else [f"종료 코드 {result.returncode}"]


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    checks = [
        ("진입 지침", check_entry),
        ("문서 연결", check_links),
        ("진행 중인 작업 폴더", check_active_work),
        ("끝난 작업 폴더", check_completed_work),
    ]
    checks += [(name, lambda command=command: run_command(command)) for name, command in COMMANDS]

    failed = 0
    for name, check in checks:
        errors = check()
        print(f"[{'실패' if errors else '통과'}] {name}", flush=True)
        for error in errors:
            print(f"  - {error}")
        failed += bool(errors)

    print(f"검사 실패 ({failed}건)" if failed else "검사 통과")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
