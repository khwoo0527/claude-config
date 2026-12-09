"""설치된 스킬·슬래시 커맨드를 이름 + 설명 표로 출력한다.

스킬 폴더를 직접 읽으므로 스킬이 추가·삭제되어도 이 파일은 고칠 필요가 없다.

사용법:
    python .claude/scripts/skills.py            # 전체 목록 (한 줄 요약)
    python .claude/scripts/skills.py 커밋        # 이름·요약·설명에 '커밋' 이 들어간 것만
    python .claude/scripts/skills.py -f simplify # 설명 전체 출력
    python .claude/scripts/skills.py -s user     # 출처 한정 (project / user)
    python .claude/scripts/skills.py --install   # `skill` 명령 설치 (PC당 1회 · 현재 폴더에 .claude 가 없으면 홈 사본 사용)

한 줄 요약은 각 SKILL.md / 커맨드 .md frontmatter 의 `summary:` 값이다.
없으면 description 첫 문장으로 대신한다 — 새 스킬을 만들 때 `summary:` 한 줄을 같이 넣는다.
"""
import argparse
import os
import re
import shutil
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
USER_ROOT = Path.home() / ".claude"

SOURCES = {
    "project": PROJECT_ROOT,
    "user": USER_ROOT,
}

SKILL_FILE = "SKILL.md"
INSTALL_DIR = Path.home() / ".local" / "bin"
COMMAND_NAME = "skill"
SCRIPT_RELATIVE = Path(".claude") / "scripts" / "skills.py"
FRONTMATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.DOTALL)
SENTENCE_END = re.compile(r"(?<=[.。])\s|(?<=다\.)")
MIN_DESC_WIDTH = 30


@dataclass
class Entry:
    name: str
    kind: str
    source: str
    description: str
    summary: str = ""

    @property
    def line(self) -> str:
        return self.summary or first_sentence(self.description)


def parse_frontmatter(text: str) -> dict[str, str]:
    match = FRONTMATTER.match(text)
    if not match:
        return {}
    fields: dict[str, str] = {}
    key = None
    for line in match.group(1).splitlines():
        top = re.match(r"^([A-Za-z_-]+):\s*(.*)$", line)
        if top:
            key, value = top.group(1), top.group(2).strip()
            fields[key] = "" if value in ("|", ">", "|-", ">-") else value.strip("'\"")
        elif key and line.startswith((" ", "\t")):
            fields[key] = f"{fields[key]} {line.strip()}".strip()
    return fields


def first_body_line(text: str) -> str:
    body = FRONTMATTER.sub("", text, count=1)
    for line in body.splitlines():
        line = line.strip()
        if line and not line.startswith(("#", ">", "---")):
            return line
    return ""


def read_skills(source: str, root: Path) -> list[Entry]:
    entries = []
    for path in sorted((root / "skills").glob(f"*/{SKILL_FILE}")):
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        meta = parse_frontmatter(text)
        entries.append(Entry(meta.get("name") or path.parent.name, "skill", source,
                             meta.get("description") or first_body_line(text), meta.get("summary", "")))
    return entries


def read_commands(source: str, root: Path) -> list[Entry]:
    entries = []
    for path in sorted((root / "commands").glob("*.md")):
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        meta = parse_frontmatter(text)
        entries.append(Entry(path.stem, "command", source,
                             meta.get("description") or first_body_line(text), meta.get("summary", "")))
    return entries


def collect(sources: dict[str, Path]) -> list[Entry]:
    entries = []
    for source, root in sources.items():
        entries += read_skills(source, root) + read_commands(source, root)
    return entries


def display_width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)


def pad(text: str, width: int) -> str:
    return text + " " * (width - display_width(text))


def clip(text: str, width: int) -> str:
    if display_width(text) <= width:
        return text
    out, used = "", 0
    for ch in text:
        w = display_width(ch)
        if used + w > width - 1:
            break
        out, used = out + ch, used + w
    return out + "…"


def first_sentence(description: str) -> str:
    return SENTENCE_END.split(description, maxsplit=1)[0].strip()


def unique_by_name(entries: list[Entry]) -> list[Entry]:
    """같은 이름이 여러 출처에 있으면 먼저 읽은 쪽(프로젝트)만 남긴다."""
    seen: dict[str, Entry] = {}
    for e in entries:
        seen.setdefault(e.name, e)
    return list(seen.values())


def print_table(entries: list[Entry], full: bool) -> None:
    name_w = max(display_width(e.name) for e in entries)
    term_w = shutil.get_terminal_size((160, 20)).columns
    desc_w = max(term_w - name_w - 2, MIN_DESC_WIDTH)

    for e in sorted(entries, key=lambda e: e.name.lower()):
        if full:
            print(f"{e.name}  [{e.source}/{e.kind}]\n    {e.description}\n")
        else:
            print(f"{pad(e.name, name_w)}  {clip(e.line, desc_w)}")
    print(f"\n총 {len(entries)}개")


def install() -> int:
    INSTALL_DIR.mkdir(parents=True, exist_ok=True)
    cmd = INSTALL_DIR / f"{COMMAND_NAME}.cmd"
    sh = INSTALL_DIR / COMMAND_NAME
    home_copy = USER_ROOT / "scripts" / Path(__file__).name
    if Path(__file__).resolve() != home_copy.resolve():
        home_copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(__file__).resolve(), home_copy)
    rel_win = str(SCRIPT_RELATIVE)
    cmd.write_text(
        '@echo off\r\n'
        f'if exist "%CD%\\{rel_win}" (python "%CD%\\{rel_win}" %*) else '
        f'if exist "%USERPROFILE%\\{rel_win}" (python "%USERPROFILE%\\{rel_win}" %*) else '
        '(echo skills.py not found - run skills.py --install again & exit /b 2)\r\n',
        encoding="ascii", newline="")
    rel_sh = SCRIPT_RELATIVE.as_posix()
    sh.write_text(
        '#!/bin/sh\n'
        f'for d in "$PWD" "$HOME"; do [ -f "$d/{rel_sh}" ] && exec python "$d/{rel_sh}" "$@"; done\n'
        'echo "skills.py not found - run skills.py --install again" >&2; exit 2\n',
        encoding="ascii", newline="")
    sh.chmod(0o755)
    print(f"설치 완료: {cmd}\n           {sh}")
    if str(INSTALL_DIR).lower() not in os.environ.get("PATH", "").lower():
        print(f"※ {INSTALL_DIR} 가 PATH 에 없습니다. PATH 에 추가해야 `{COMMAND_NAME}` 로 실행됩니다.")
    return 0


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="설치된 스킬·커맨드 목록")
    parser.add_argument("keyword", nargs="?", help="이름·설명 검색어 (대소문자 무시)")
    parser.add_argument("-f", "--full", action="store_true", help="설명 전체 출력")
    parser.add_argument("-s", "--source", choices=SOURCES, help="출처 한정")
    parser.add_argument("--install", action="store_true", help=f"`{COMMAND_NAME}` 명령 설치")
    args = parser.parse_args()
    if args.install:
        return install()

    sources = {args.source: SOURCES[args.source]} if args.source else SOURCES
    entries = unique_by_name(collect(sources))
    if args.keyword:
        kw = args.keyword.lower()
        entries = [e for e in entries if kw in f"{e.name} {e.summary} {e.description}".lower()]
    if not entries:
        print("해당하는 스킬이 없습니다.")
        return 1
    print_table(entries, args.full)
    return 0


if __name__ == "__main__":
    sys.exit(main())
