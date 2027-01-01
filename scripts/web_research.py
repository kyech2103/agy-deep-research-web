#!/usr/bin/env python3
"""Single-Account, Stdlib-only, Coding-Specialized 2-Pass Research Bridge for Antigravity & Claude Code.

Triggers Gemini Web Gmail Monitor at low frequency, runs zero-token HTTP 404 &
Canary mechanical audits, and always orchestrates a Discard-All Pass 2
verification pass via Gmail Drafts IMAP.
"""

import argparse
import datetime
import email
import hashlib
import html
import imaplib
import ipaddress
import json
import os
import re
import smtplib
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from email.header import decode_header
from email.message import EmailMessage
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, unquote, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = Path(os.environ.get("AGY_RESEARCH_DIR", str(Path.home() / ".agy_research"))).expanduser()
ENV_PATH = BASE_DIR / ".env"
USAGE_PATH = BASE_DIR / "usage.json"
SEND_LOCK_PATH = BASE_DIR / ".send.lock"
MAX_BODY_CHARS = 8000
MAX_PASS2_BODY_CHARS = 28000
DEFAULT_MAX_WAIT_SECONDS = 1200
RECENT_HISTORY_LIMIT = 5
MAX_URLS_TO_VERIFY = 60
PASS2_SETTLE_SECONDS = 90
PASS2_RETRY_AFTER_SECONDS = 360
RESEND_GRACE_SECONDS = 300
POLL_INTERVAL_SECONDS = 4
SYNC_BACKEND_INTERVAL_SECONDS = 20
DRAFT_SETTLE_SECONDS = 15
CACHE_PATH = BASE_DIR / "cache.json"
CACHE_TTL_HOURS = 24
DIGEST_MAX_CHARS = 8500
PAGE_READ_SECONDS = 10
PAGE_MAX_BYTES = 4_000_000
CANDIDATE_RULE = (
    "[후보 발굴] 질문이 추천·비교·'비슷한 곳 찾기'이면: ① 기준 사례의 작동 방식(누가 돈을 내고 왜 보상하는지)을 한 줄로 정의하고, 이름이 비슷한 곳이 아니라 같은 방식의 서로 다른 유형을 3개 이상 찾아라"
    "(예: 전문 플랫폼 / 기업이 직접 운영하는 모집 / 공고를 모아 주는 뉴스레터·카페). ② 대상 국가의 언어로 최소 3회 검색하라. "
    "기준 사례의 업종에 갇히지 말고, 같은 방식으로 사람을 모으는 다른 업종의 기업·기관 직접 운영 모집도 3개 업종 이상 검색하라. ③ '글로벌 지원'을 특정 국가 지원으로 간주하지 말고, 그 국가가 명시된 원문이 없으면 `[미확인]`으로 적어라. ④ 기간제 모집은 직전 모집 시작일·마감일을 적어 다음 시기를 가늠하게 하라. ⑤ 순위에 넣기 전에 후보마다 질문의 [제외] 조건과 최소 조건(보상 수준 등)에 맞는지 원문으로 대조하고, 어긋나면 제외 목록으로, 확인 못 하면 순위 밖 `[미확인]`으로 보내라.\n"
)
QUOTE_RULE = (
    "[인용 기계 대조] 로컬 엔진이 모든 `QUOTE:\"...\"`를 같은 줄 URL의 본문과 글자 단위로 대조해, 없으면 불일치로 표시한다. "
    "원문을 그대로 복사한 연속 문장만 QUOTE에 넣고(번역·요약·합성 금지, 요약은 QUOTE 없이 서술), 그 문장을 실제로 읽은 페이지의 전체 URL을 QUOTE와 같은 줄에 적어라.\n"
)
RIGOR_RULE = (
    "[품질 4기준 — 로컬 엔진이 최종본을 기계 검사해 빈틈을 표시한다]\n"
    "① 대상 선정: 검색 전에 질문을 하위 질문 Q1~Qn(3~6개)으로 나누고, 질문마다 정확한 대상(정식 명칭·운영사, 버전·요금제, 국가·언어, 기간)을 고정하라. "
    "이름만 비슷한 대상, 구버전, 다른 국가 자료는 근거에서 빼라. 질문의 전제 자체가 틀렸으면 그것부터 밝혀라.\n"
    "② 조사 범위: Q마다 운영 주체가 다른 출처 2곳 이상, 전체 8곳 이상을 찾아라. 한 곳이 절반을 넘으면 다른 운영 주체를 더 찾고, 못 찾은 Q는 숨기지 말고 '못찾음'으로 적어라.\n"
    "③ 추론: 근거 섹션의 사실 항목을 `[E1]`, `[E2]`… 번호로 시작하라(같은 항목에 URL과 QUOTE). 핵심 결론의 각 항목 끝에는 "
    "`(근거: E1, E4 | 확신: 높음/중간/낮음 | 뒤집힐 조건: 한 구절)`을 붙여라. 근거에서 결론으로 이어지는 이유를 한 문장으로 쓰고, 근거보다 강하게 단정하지 마라.\n"
    "④ 검증: 결론을 떠받치는 수치·날짜·정책은 운영 주체가 다른 출처 2곳으로 대조하라. 한 곳뿐이면 `[단일출처]`를 붙이고 확신을 '높음'으로 적지 마라. 출처끼리 다르면 양쪽 값을 모두 적어라.\n"
    "필수 섹션에 더해 '3줄 핵심 결론' 바로 뒤에 `## 조사 범위와 대상` 표를 넣어라: `| Q | 확인할 것 | 정확한 대상 | 근거 번호 | 상태(답함/부분/못찾음) |`. "
    "추천·비교 질문이면 표 아래에 제외한 후보와 사유를 한 줄씩 적어라.\n"
)
PLACEHOLDER_PASSWORDS = {
    "",
    "xxxx xxxx xxxx xxxx",
    "xxxxxxxxxxxxxxxx",
    "여기에_16자리_앱_비밀번호_입력",
}


def load_env(path: Path) -> dict[str, str]:
    if not path.exists():
        sys.exit(f"[ERROR] .env 파일이 없습니다: {path}")
    cfg: dict[str, str] = {}
    for line in _read_report(path).splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        cfg[k.strip()] = v.strip().strip('"').strip("'")
    return cfg


def load_usage() -> dict:
    default = {
        "date": "",
        "count": 0,
        "last_ts": 0,
        "last_request_id": "",
        "last_title": "",
        "last_mode": "",
        "last_depth": "",
        "recent": [],
    }
    if not USAGE_PATH.exists():
        return default
    try:
        loaded = json.loads(USAGE_PATH.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            return default
        return {**default, **loaded}
    except json.JSONDecodeError:
        return default


def save_usage(data: dict) -> None:
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    tmp_path = USAGE_PATH.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp_path, USAGE_PATH)


@contextmanager
def acquire_send_lock(timeout_sec: float = 10.0, stale_sec: float = 90.0):
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    deadline = time.time() + timeout_sec
    fd = None
    while True:
        try:
            fd = os.open(str(SEND_LOCK_PATH), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, f"{os.getpid()}:{time.time():.0f}\n".encode("ascii"))
            os.close(fd)
            fd = None
            break
        except FileExistsError:
            try:
                if time.time() - SEND_LOCK_PATH.stat().st_mtime > stale_sec:
                    SEND_LOCK_PATH.unlink(missing_ok=True)
                    continue
            except OSError:
                pass
            if time.time() >= deadline:
                sys.exit(
                    "[BLOCKED] 다른 발송 프로세스가 실행 중입니다. 잠시 후 `status`로 최근 요청을 확인하세요."
                )
            time.sleep(0.2)
    try:
        yield
    finally:
        try:
            SEND_LOCK_PATH.unlink(missing_ok=True)
        except OSError:
            pass


def get_rate_limit_state(cfg: dict[str, str]) -> tuple[int, int, dict, float]:
    daily_limit = int(cfg.get("DAILY_LIMIT", "30"))
    cooldown_min = int(cfg.get("COOLDOWN_MINUTES", "3"))
    today = datetime.date.today().isoformat()
    now_ts = time.time()
    usage = load_usage()
    if usage.get("date") != today:
        usage = {
            "date": today,
            "count": 0,
            # keep the last send time across midnight so the cooldown/busy guard still applies
            "last_ts": usage.get("last_ts", 0),
            "last_request_id": usage.get("last_request_id", ""),
            "last_title": usage.get("last_title", ""),
            "last_mode": usage.get("last_mode", ""),
            "last_depth": usage.get("last_depth", ""),
            "recent": usage.get("recent", [])[-RECENT_HISTORY_LIMIT:],
        }
    elapsed_min = (now_ts - usage.get("last_ts", 0)) / 60.0 if usage.get("last_ts", 0) > 0 else float("inf")
    return daily_limit, cooldown_min, usage, elapsed_min


def check_and_record_rate_limit(
    cfg: dict[str, str],
    dry_run: bool = False,
    req_meta: dict[str, str] | None = None,
) -> None:
    daily_limit, cooldown_min, usage, elapsed_min = get_rate_limit_state(cfg)
    if usage["count"] >= daily_limit:
        sys.exit(
            f"[BLOCKED] 오늘 일일 상한({daily_limit}회)에 도달했습니다. 남발 방지를 위해 발송을 중단합니다."
        )
    if elapsed_min < cooldown_min:
        wait_left = round(cooldown_min - elapsed_min, 1)
        lines = [f"[BLOCKED] 쿨다운({cooldown_min}분) 중입니다. {wait_left}분 후 다시 시도하세요."]
        last_id = usage.get("last_request_id", "")
        last_title = usage.get("last_title", "")
        last_mode = usage.get("last_mode", "")
        last_depth = usage.get("last_depth", "")
        if last_id:
            lines.append(f"LAST_REQUEST_ID: {last_id}")
            if last_title:
                lines.append(f"LAST_TITLE: {last_title}")
            if last_mode:
                lines.append(f"LAST_MODE: {last_mode} ({last_depth or 'ultra'})")
            lines.append(
                f'HINT: 되감기·재시도로 동일 요청이 이미 발송된 경우 재발송하지 말고 '
                f'`python "{Path(__file__)}" fetch --id {last_id} --wait 720`으로 회수하세요.'
            )
        sys.exit("\n".join(lines))
    # Busy guard: the Gemini Gmail monitor handles one job at a time. An ultra job (Pass 1 + Pass 2)
    # keeps it busy ~10-14 min after the Pass 1 send; a mail arriving meanwhile is silently dropped.
    last_id = usage.get("last_request_id", "")
    busy_min = 10 if last_id.endswith("-P2") else 14
    last_done = bool(last_id) and any((BASE_DIR / "reports").glob(f"{last_id}*.md"))
    if last_id and not last_done and elapsed_min < busy_min:
        wait_left = round(busy_min - elapsed_min, 1)
        sys.exit(
            f"[BUSY] 직전 요청 {last_id}({usage.get('last_depth')})를 Gemini 모니터가 아직 처리 중일 수 있습니다. "
            f"동시에 보내면 새 요청이 조용히 누락됩니다. {wait_left}분 후 다시 send 하세요(이 요청은 발송되지 않았습니다)."
        )
    if not dry_run:
        now_ts = time.time()
        usage["count"] += 1
        usage["last_ts"] = now_ts
        if req_meta:
            usage["last_request_id"] = req_meta.get("id", "")
            usage["last_title"] = req_meta.get("title", "")
            usage["last_mode"] = req_meta.get("mode", "")
            usage["last_depth"] = req_meta.get("depth", "")
            recent = list(usage.get("recent") or [])
            recent.append(
                {
                    "id": req_meta.get("id", ""),
                    "title": req_meta.get("title", ""),
                    "mode": req_meta.get("mode", ""),
                    "depth": req_meta.get("depth", ""),
                    "ts": round(now_ts, 2),
                }
            )
            usage["recent"] = recent[-RECENT_HISTORY_LIMIT:]
        save_usage(usage)


def is_app_password_configured(cfg: dict[str, str]) -> bool:
    raw = cfg.get("GMAIL_APP_PASSWORD", "").strip()
    compact = raw.replace(" ", "")
    return raw not in PLACEHOLDER_PASSWORDS and compact not in PLACEHOLDER_PASSWORDS and len(compact) >= 16


def resolve_report_path(req_id: str, cfg: dict[str, str]) -> Path:
    backend = cfg.get("RESULT_BACKEND", "gmail_draft").lower()
    if backend == "gmail_draft":
        return BASE_DIR / "reports" / f"{req_id}.md"
    if backend == "github":
        repo = Path(cfg["GITHUB_LOCAL_REPO"])
        return repo / "reports" / f"{req_id}.md"
    if backend == "drive":
        return Path(cfg["DRIVE_LOCAL_DIR"]) / f"{req_id}.md"
    sys.exit(f"[ERROR] 지원하지 않는 RESULT_BACKEND: {backend}")


def _decode_mime_header(value: str | None) -> str:
    if not value:
        return ""
    parts = []
    for chunk, charset in decode_header(value):
        if isinstance(chunk, bytes):
            parts.append(chunk.decode(charset or "utf-8", errors="replace"))
        else:
            parts.append(chunk)
    return "".join(parts)


def _html_to_text(raw_html: str) -> str:
    text = re.sub(r"(?i)<br\s*/?>", "\n", raw_html)
    text = re.sub(r"(?i)</(p|div|li|tr|h[1-6])>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _strip_gmail_synthetic_http(url_text: str) -> str:
    """Remove `http://` that Gmail auto-linkification injects onto bare domains/CIDRs
    inside google.com/url?q=http://... redirects, while preserving explicit-port or
    localhost HTTP URLs (e.g. http://proxy.company.internal:8080, http://localhost:3000)."""
    if not url_text.startswith("http://"):
        return url_text
    rest = url_text[len("http://") :]
    host_part = re.split(r"[/\s?#`'\")>,]", rest, maxsplit=1)[0]
    if re.search(r":\d+$", host_part):
        return url_text
    if host_part.lower() in {"localhost", "localhost.localdomain"}:
        return url_text
    return rest


def _clean_draft_body(body: str) -> str:
    # Strip trailing Gmail reply quote ("On Thu, ... wrote:" / Korean quote header)
    body = re.split(r"\n+On [A-Z][a-z]{2}, .+? wrote:\s*\n", body, maxsplit=1)[0]
    body = re.split(r"\n+20\d\d년 .+?님이 작성:\s*\n", body, maxsplit=1)[0]

    # Unwrap Gmail redirect URLs (https://www.google.com/url?q=<REAL_URL>&...)
    def _unwrap(match: re.Match) -> str:
        raw_url = match.group(0)
        parsed = urlparse(raw_url)
        q_vals = parse_qs(parsed.query).get("q")
        if not q_vals:
            return raw_url
        return _strip_gmail_synthetic_http(unquote(q_vals[0]))

    # Gmail redirects end with &sa=X or &usg=...; match through to that so a ")" inside q isn't cut off.
    body = re.sub(
        r"https://www\.google\.com/url\?[^\s\"'<>]*?&(?:sa=[A-Za-z]+|usg=[\w-]+)(?![\w-])"
        r"|https://www\.google\.com/url\?[^\s)\"'>]+",
        _unwrap,
        body,
    )
    # Defensive cleanup for any residual wildcard/CIDR synthetic http:// patterns
    body = re.sub(r"\*\.http://", "*.", body)
    body = re.sub(r"\bhttp://(\d{1,3}(?:\.\d{1,3}){3}/\d{1,2})\b", r"\1", body)
    return body.strip()


def _format_timing(req_id: str, date_header: str | None) -> str:
    if not date_header:
        return ""
    try:
        saved_dt = parsedate_to_datetime(date_header).astimezone()
    except Exception:
        return ""
    saved_str = saved_dt.strftime("%H:%M:%S")
    m = re.fullmatch(r"(\d{8})-(\d{6})", req_id)
    if not m:
        return f"draft_saved={saved_str}"
    try:
        sent_naive = datetime.datetime.strptime(req_id, "%Y%m%d-%H%M%S")
        sent_dt = sent_naive.replace(tzinfo=saved_dt.tzinfo)
        delta_sec = int(round((saved_dt - sent_dt).total_seconds()))
        sent_str = sent_dt.strftime("%H:%M:%S")
        if delta_sec >= 0:
            mins, secs = divmod(delta_sec, 60)
            return f"sent={sent_str}, draft_saved={saved_str}, elapsed={mins}m{secs:02d}s"
        return f"sent={sent_str}, draft_saved={saved_str}"
    except Exception:
        return f"draft_saved={saved_str}"


def _extract_email_text(msg: email.message.Message) -> str:
    plain_parts: list[str] = []
    html_parts: list[str] = []
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_disposition() == "attachment":
                continue
            ctype = part.get_content_type()
            payload = part.get_payload(decode=True)
            if payload is None:
                continue
            charset = part.get_content_charset() or "utf-8"
            decoded = payload.decode(charset, errors="replace")
            if ctype == "text/plain":
                plain_parts.append(decoded)
            elif ctype == "text/html":
                html_parts.append(decoded)
    else:
        payload = msg.get_payload(decode=True)
        if payload is not None:
            charset = msg.get_content_charset() or "utf-8"
            decoded = payload.decode(charset, errors="replace")
            if msg.get_content_type() == "text/html":
                html_parts.append(decoded)
            else:
                plain_parts.append(decoded)
    if plain_parts:
        return "\n".join(plain_parts).strip()
    if html_parts:
        return _html_to_text("\n".join(html_parts))
    return ""


def _find_drafts_mailbox(imap: imaplib.IMAP4_SSL) -> str:
    typ, boxes = imap.list()
    if typ == "OK" and boxes:
        for raw in boxes:
            line = raw.decode("utf-8", errors="replace")
            if "\\Drafts" in line:
                match = re.search(r'"([^"]+)"\s*$', line)
                if match:
                    return match.group(1)
                return line.split()[-1].strip('"')
    return "[Gmail]/Drafts"


def _is_report_for(req_id: str, subject: str, body: str = "") -> bool:
    """Exact id match, so `<id>` never picks up the `<id>-P2` draft (or a Pass 2 body quoting Pass 1)."""
    exact = re.compile(rf"(?<![\w-]){re.escape(req_id)}(?![\w-])")
    first_line = body.lstrip().split("\n", 1)[0] if body else ""
    return bool(exact.search(subject) or (first_line.startswith("REQUEST_ID") and exact.search(first_line)))


def _report_complete(body: str) -> bool:
    """The metadata block is the last thing the monitor writes, so its presence means a finished draft."""
    return bool(re.search(r"AUDIT_COUNTS[`*]*\s*:", body, flags=re.I))


class DraftWatcher:
    """One IMAP session reused across polls. Gmail searches by subject server-side, so a miss costs a few
    hundred bytes instead of downloading the 30 newest drafts in full."""

    def __init__(self, cfg: dict[str, str]):
        self.cfg = cfg
        self.imap = None
        self.box = ""

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()

    def close(self) -> None:
        imap, self.imap = self.imap, None
        if imap is not None:
            try:
                imap.logout()
            except Exception:
                pass

    def _select(self) -> None:
        if self.imap is None:
            self.imap = imaplib.IMAP4_SSL("imap.gmail.com", 993, timeout=20)
            self.imap.login(self.cfg["GMAIL_USER"], self.cfg["GMAIL_APP_PASSWORD"].replace(" ", ""))
            self.box = _find_drafts_mailbox(self.imap)
        # Re-selecting on every poll makes drafts that arrived since the last one searchable.
        typ, _ = self.imap.select(f'"{self.box}"', readonly=True)
        if typ != "OK":
            raise imaplib.IMAP4.error(f"임시보관함 선택 실패: {self.box}")

    def find(self, req_id: str, search_text: bool = False) -> tuple[str, str]:
        """Return (clean body, Date header) of the newest report draft for req_id, or ("", "")."""
        try:
            self._select()
            typ, data = self.imap.search(None, "TEXT" if search_text else "SUBJECT", f'"{req_id}"')
            if typ != "OK" or not data or not data[0]:
                return "", ""
            for mid in reversed(data[0].split()):
                typ, msg_data = self.imap.fetch(mid, "(RFC822)")
                if typ != "OK" or not msg_data or not isinstance(msg_data[0], tuple):
                    continue
                msg = email.message_from_bytes(msg_data[0][1])
                body = _clean_draft_body(_extract_email_text(msg))
                if len(body) >= 40 and _is_report_for(req_id, _decode_mime_header(msg.get("Subject")), body):
                    return body, msg.get("Date") or ""
            return "", ""
        except Exception:
            self.close()  # reconnect on the next poll
            raise


def _read_report(path: Path) -> str:
    """Older reports were saved with doubled CRs, which shifts every line number against what Read/grep show."""
    return path.read_bytes().decode("utf-8", errors="replace").replace("\r\r\n", "\n").replace("\r\n", "\n")


def _save_draft(req_id: str, report_path: Path, body: str, date_header: str, meta: dict[str, str] | None) -> None:
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(body.replace("\r\n", "\n") + "\n", encoding="utf-8", newline="\n")
    timing = _format_timing(req_id, date_header)
    if meta is not None and timing:
        meta["timing"] = timing


def fetch_from_gmail_draft(
    req_id: str,
    cfg: dict[str, str],
    report_path: Path,
    meta: dict[str, str] | None = None,
) -> tuple[bool, str]:
    if not is_app_password_configured(cfg):
        return False, "GMAIL_APP_PASSWORD가 설정되지 않았습니다."
    try:
        with DraftWatcher(cfg) as watcher:
            body, date_header = watcher.find(req_id)
            if not body:
                body, date_header = watcher.find(req_id, search_text=True)
        if body:
            _save_draft(req_id, report_path, body, date_header, meta)
        return True, ""
    except Exception as exc:
        return False, f"IMAP 조회 오류: {exc}"


def sync_backend(
    cfg: dict[str, str],
    req_id: str | None = None,
    report_path: Path | None = None,
    meta: dict[str, str] | None = None,
) -> tuple[bool, str]:
    backend = cfg.get("RESULT_BACKEND", "gmail_draft").lower()
    if backend == "gmail_draft":
        if req_id and report_path:
            return fetch_from_gmail_draft(req_id, cfg, report_path, meta=meta)
        if not is_app_password_configured(cfg):
            return False, "GMAIL_APP_PASSWORD 미설정"
        try:
            with imaplib.IMAP4_SSL("imap.gmail.com", 993, timeout=15) as imap:
                imap.login(cfg["GMAIL_USER"], cfg["GMAIL_APP_PASSWORD"].replace(" ", ""))
                drafts_box = _find_drafts_mailbox(imap)
                return True, f"Drafts: {drafts_box}"
        except Exception as exc:
            return False, str(exc)
    if backend != "github":
        return True, ""
    repo = cfg.get("GITHUB_LOCAL_REPO", "")
    if not repo or not Path(repo).exists():
        return False, f"GitHub 로컬 클론 경로가 없습니다: {repo}"
    git_env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    try:
        res = subprocess.run(
            ["git", "-C", repo, "pull", "--rebase", "--autostash"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=git_env,
            timeout=30,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return False, "git pull 타임아웃(30초)"
    if res.returncode != 0:
        err = (res.stderr or res.stdout).strip()
        return False, err
    return True, ""


def cmd_status(_args, cfg: dict[str, str]) -> None:
    daily_limit, cooldown_min, usage, elapsed_min = get_rate_limit_state(cfg)
    backend = cfg.get("RESULT_BACKEND", "github").lower()
    pw_ok = is_app_password_configured(cfg)

    print(f"ENV_PATH: {ENV_PATH}")
    print(f"GMAIL_USER: {cfg.get('GMAIL_USER', '(unset)')}")
    print(f"GMAIL_TRIGGER_TO: {cfg.get('GMAIL_TRIGGER_TO', '(unset)')}")
    if cfg.get("GMAIL_TRIGGER_TO_P2"):
        print(f"GMAIL_TRIGGER_TO_P2: {cfg['GMAIL_TRIGGER_TO_P2']}")
    print(f"GMAIL_APP_PASSWORD: {'CONFIGURED' if pw_ok else 'NOT_SET (Edit .env before sending)'}")
    print(f"RESULT_BACKEND: {backend}")
    print(f"TODAY_USAGE: {usage['count']}/{daily_limit}")
    if elapsed_min < cooldown_min:
        print(f"COOLDOWN: ACTIVE ({round(cooldown_min - elapsed_min, 1)}분 남음)")
    else:
        print(f"COOLDOWN: READY ({cooldown_min}분 제한)")
    if usage.get("last_request_id"):
        print(
            f"LAST_REQUEST: {usage['last_request_id']} | "
            f"{usage.get('last_title', '')} ({usage.get('last_mode', '')}/{usage.get('last_depth', '')})"
        )

    if backend == "gmail_draft":
        ok, info = sync_backend(cfg)
        print(f"GMAIL_IMAP: {'OK (' + info + ')' if ok else f'ERROR ({info})'}")
        print(f"LOCAL_REPORT_CACHE: {BASE_DIR / 'reports'}")
    elif backend == "github":
        repo = Path(cfg.get("GITHUB_LOCAL_REPO", ""))
        print(f"GITHUB_LOCAL_REPO: {repo} ({'EXISTS' if (repo / '.git').exists() else 'MISSING'})")
        ok, err = sync_backend(cfg)
        print(f"GITHUB_SYNC: {'OK' if ok else f'ERROR ({err})'}")
    elif backend == "drive":
        drive_dir = Path(cfg.get("DRIVE_LOCAL_DIR", ""))
        print(f"DRIVE_LOCAL_DIR: {drive_dir} ({'EXISTS' if drive_dir.exists() else 'MISSING'})")


def _is_public_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    return bool(
        ip.is_global
        and not ip.is_private
        and not ip.is_loopback
        and not ip.is_link_local
        and not ip.is_multicast
        and not ip.is_reserved
        and not ip.is_unspecified
    )


def _is_public_http_host(url: str, resolve_dns: bool = False) -> bool:
    """Block localhost, private/link-local/reserved IPs, and internal suffixes (SSRF guard)."""
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    if parsed.scheme.lower() not in ("http", "https"):
        return False
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host or "..." in url or any(c in (parsed.netloc + parsed.path) for c in "*{}$") or any(c in url for c in "*{}"):  # placeholders and route patterns, not sources
        return False
    if host in {"localhost", "localhost.localdomain"} or host.endswith((".local", ".internal", ".localhost")):
        return False
    try:
        ipaddress.ip_address(host)
        return _is_public_ip(host)
    except ValueError:
        pass
    if "." not in host:
        return False
    if resolve_dns:
        try:
            infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
        except OSError:
            return True  # Let probe report unreachable/DNS failure cleanly
        addrs = {info[4][0] for info in infos if info and info[4]}
        if not addrs:
            return False
        if not all(_is_public_ip(a) for a in addrs):
            return False
    return True


def _classify_http_error_code(code: int) -> str:
    """Classify HTTP error status: only 404/410 are dead links; 5xx/401/403/429 are restricted/transient."""
    if code in (404, 410):
        return "dead"
    return "restricted"


class _SafePublicRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _is_public_http_host(newurl, resolve_dns=True):
            raise URLError("PRIVATE_IP_REDIRECT_BLOCKED")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _verify_urls_http(markdown_text: str, max_urls: int = MAX_URLS_TO_VERIFY) -> dict:
    """Zero-token mechanical HTTP 404 link check via stdlib urllib + thread pool (with SSRF guard)."""
    raw_urls = URL_RE.findall(markdown_text or "")
    unique: list[str] = []
    seen: set[str] = set()
    for u in raw_urls:
        clean = u.rstrip(".,;:")
        if not _is_public_http_host(clean, resolve_dns=False):
            continue
        if clean not in seen:
            seen.add(clean)
            unique.append(clean)

    targets = unique[:max_urls]
    ok = 0
    restricted = 0
    pages: dict[str, str] = {}
    dead: list[tuple[str, str]] = []
    opener = build_opener(_SafePublicRedirectHandler())
    has_quotes = bool(QUOTE_RE.search(markdown_text or ""))

    def _probe(url: str) -> tuple[str, str]:
        if not _is_public_http_host(url, resolve_dns=True):
            return ("restricted", "PRIVATE_IP_BLOCKED")
        req = Request(quote(url, safe=":/?#[]@!$&'()*+,;=%~"), headers={"User-Agent": "Mozilla/5.0 (compatible; AgyResearchLinkCheck/2.0)"})
        try:
            with opener.open(req, timeout=8) as resp:
                code = getattr(resp, "status", 200) or 200
                if has_quotes and 200 <= code < 300:
                    try:
                        pages[url] = _read_page(resp)
                    except Exception:
                        pass  # The link itself works; its quotes simply stay unchecked.
                return ("ok" if 200 <= code < 400 else "restricted", str(code))
        except HTTPError as e:
            return (_classify_http_error_code(e.code), str(e.code))
        except URLError as e:
            reason_s = str(e.reason)
            if (
                "CERTIFICATE_VERIFY_FAILED" in reason_s
                or "SSL" in reason_s.upper()
                or "PRIVATE_IP_REDIRECT_BLOCKED" in reason_s
            ):
                return ("restricted", "SSL_OR_BLOCKED")
            if isinstance(e.reason, socket.gaierror):
                return ("dead", "ERR:DNS")
            return ("restricted", f"ERR:{reason_s[:40]}")
        except Exception as e:
            # Timeouts and dropped connections say nothing about the page; calling them dead made Pass 2 replace live links.
            return ("restricted", f"ERR:{str(e)[:40]}")

    if targets:
        with ThreadPoolExecutor(max_workers=16) as pool:
            futs = {pool.submit(_probe, u): u for u in targets}
            for fut in as_completed(futs):
                u = futs[fut]
                status, code = fut.result()
                if status == "ok":
                    ok += 1
                elif status == "restricted":
                    restricted += 1
                else:
                    dead.append((u, code))

    return {
        "checked": len(targets),
        "total_unique": len(unique),
        "ok": ok,
        "restricted": restricted,
        "dead": dead,
        "quotes": _audit_quotes(markdown_text or "", pages),
    }


QUOTE_RE = re.compile(r'QUOTE\s*:\s*[`*]*(?:"([^"\n]{12,})"|“([^”\n]{12,})”)`?')
# `(...)` inside the address is part of it (Wikipedia, MSDN); a lone `)` closes the Markdown around it.
URL_RE = re.compile(r"https?://(?:\([^\s()<>\]\"',;`|]*\)|[^\s()<>\]\"',;`|])+", re.I)
BOT_WALL_RE = re.compile(
    r"challengepageui|clientchallenge|justamoment|checkingyourbrowser|verif(?:y|ying)(?:that)?youare(?:a)?human|cfchallenge|areyouarobot"
)
QUOTE_BADGE_RE = re.compile(r" \[(?:인용불일치|인용변형|출처정정: [^\]\n]+)\]")


def _compact(text: str) -> str:
    return re.sub(r"[\W_]+", "", text.lower())


def _read_page(resp) -> str:
    """Letters and digits only, so markup, spacing and punctuation cannot hide a real match. '' = not a text page."""
    ctype = resp.headers.get("Content-Type", "")
    if ctype and not re.search(r"text/|html|json|xml|javascript", ctype, re.I):
        return ""
    raw, stop_at = bytearray(), time.monotonic() + PAGE_READ_SECONDS
    while len(raw) < PAGE_MAX_BYTES and time.monotonic() < stop_at:
        chunk = resp.read1(65536)
        if not chunk:
            break
        raw += chunk
    else:
        return ""  # Cut short: a missing quote would prove nothing.
    declared = re.search(rb"charset=[\"']?([\w-]+)", ctype.encode() + b" " + bytes(raw[:3000]), re.I)
    try:
        text = raw.decode(declared[1].decode() if declared else "utf-8", errors="replace")
    except LookupError:
        text = raw.decode("utf-8", errors="replace")
    text = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m[1], 16)), text)
    text = re.sub(r"\\[nrt]", " ", text)
    tags = re.compile(r"<[^<>]{0,2000}>")
    # Bot walls answer 200 with a challenge page; reading one as the article would fail genuine quotes.
    if BOT_WALL_RE.search(_compact(text[:20000])):
        return ""
    # Second pass covers pages that ship their body as escaped HTML inside a script.
    return _compact(html.unescape(tags.sub("", text))) + "|" + _compact(tags.sub("", html.unescape(html.unescape(text))))


def _grade_quote(quote_text: str, page: str) -> str:
    """ok | altered (reworded, same facts) | missing | unread (the page we got is not the article, e.g. a bot wall)."""
    parts = [p for p in (_compact(html.unescape(x)) for x in re.split(r"\.\.\.|…", quote_text)) if len(p) >= 8]
    if not parts:
        return "unread"
    if all(p in page for p in parts):
        return "ok"
    words = {_compact(x) for x in re.findall(r"\w{5,}", quote_text)}
    hits = sum(x in page for x in words)
    if len(words) >= 3 and not hits:
        return "unread"
    grams = [p[i : i + 12] for p in parts for i in range(0, max(1, len(p) - 11), 4)]
    coverage = sum(g in page for g in grams) / len(grams)
    # A changed number is never a harmless rewording.
    if any(p[max(0, m.start() - 4) : m.end() + 4] not in page for p in parts for m in re.finditer(r"\d+", p)):
        return "missing"
    if coverage >= 0.7:
        return "ok"
    return "altered" if coverage >= 0.3 or (len(words) >= 4 and hits == len(words)) else "missing"


def _audit_quotes(text: str, pages: dict[str, str]) -> dict:
    """Zero-token check that each QUOTE is really on its cited page. `moved` = found on another page the report cites."""
    res: dict = {"total": 0, "ok": 0, "moved": [], "altered": [], "missing": [], "unsourced": [], "unchecked": 0}
    lines = text.splitlines()
    urls_in = [[m.group().rstrip(".,;:") for m in URL_RE.finditer(line)] for line in lines]
    for i, line in enumerate(lines):
        for m in QUOTE_RE.finditer(line):
            quote_text = m.group(1) or m.group(2)
            cited = list(urls_in[i])
            # No URL on the line: look in the same paragraph, first above, then below up to the next quote.
            for step in (-1, 1):
                j = i + step
                while not cited and 0 <= j < len(lines) and abs(j - i) <= 3 and lines[j].strip() and lines[j][0] != "#":
                    if step > 0 and QUOTE_RE.search(lines[j]):
                        break
                    cited = urls_in[j]
                    j += step
            res["total"] += 1
            readable = [pages[u] for u in cited if len(pages.get(u, "")) >= 1500]
            grades = [_grade_quote(quote_text, p) for p in readable]
            if "ok" in grades:
                res["ok"] += 1
                continue
            all_read = len(readable) == len(cited) and "unread" not in grades
            exact = _compact(html.unescape(quote_text))
            other = next((u for u, p in pages.items() if u not in cited and len(exact) >= 24 and exact in p), None)
            if other and len(readable) == len(cited):
                res["moved"].append((quote_text, other))
            elif other:
                res["ok"] += 1
            elif not cited:
                res["unsourced"].append(quote_text)
            elif "altered" in grades:
                res["altered"].append((quote_text, cited[0]))
            elif all_read:
                res["missing"].append((quote_text, cited[0]))
            else:
                res["unchecked"] += 1
    return res


def _annotate_quotes(text: str, quotes: dict | None) -> str:
    """Put the verdict next to the quote itself, so nobody reads a failed quote as evidence. Line numbers stay the same."""
    text = QUOTE_BADGE_RE.sub("", text)
    if not quotes:
        return text
    badge = {q: " [인용불일치]" for q, _ in quotes["missing"]}
    badge.update({q: " [인용변형]" for q, _ in quotes["altered"]})
    badge.update({q: f" [출처정정: {u}]" for q, u in quotes["moved"]})
    return QUOTE_RE.sub(lambda m: m.group(0) + badge.get(m.group(1) or m.group(2), ""), text)


def _quote_line(quotes: dict | None) -> str:
    if not quotes or not quotes["total"]:
        return ""
    return (
        f"QUOTE_CHECK: total={quotes['total']}, ok={quotes['ok']}, moved={len(quotes['moved'])}, "
        f"altered={len(quotes['altered'])}, missing={len(quotes['missing'])}, unsourced={len(quotes['unsourced'])}, unchecked={quotes['unchecked']}"
    )


CARRY_TITLE = "## Pass 1 보존 근거 (최종본에서 빠진 출처)"
EVIDENCE_DEF_RE = re.compile(r"^[\s\-*|>]*(?:\d+[.)]\s*)?[*`]*\[E(\d+)\]")
EVIDENCE_REF_RE = re.compile(r"근거[*`]*\s*[:：]([^|)\n]*)")
# Money, rates and versions, plus counts of two digits or more. Dates and "2회" are written too many ways to compare.
FIGURE_RE = re.compile(r"\$\s?\d[\d,.]*\d|\$\s?\d|\d[\d,]*(?:\.\d+)?\s?(?:%|만\s?원|원(?![가-힣])|달러|배(?![가-힣])|[KMGT]B)|\d[\d,]*\d(?:건|명|회)|(?<![\d.])\d{1,3}\.\d+\.\d+(?![\d.])")


def _url_key(url: str) -> str:
    return re.sub(r"^https?://(?:www\.)?", "", url.rstrip(".,;:*").split("#")[0], flags=re.I).rstrip("/").lower()


def _source_owner(url: str) -> str:
    """Who publishes the page. Two repositories of different GitHub owners are two sources."""
    parts = _url_key(url).split("/")
    return "/".join(parts[:2]) if parts[0] in {"github.com", "raw.githubusercontent.com"} else parts[0]


def _carry_over(pass1_text: str, final_text: str, verify=_verify_urls_http) -> str:
    """Append Pass 1 evidence whose page the final report no longer cites. Pass 2 used to drop about half of it silently.
    Dead links and quotes that fail the page check stay out."""
    if CARRY_TITLE in final_text:
        return final_text
    kept = {_url_key(u) for u in URL_RE.findall(final_text)}
    rows: list[str] = []
    for line in pass1_text.splitlines():
        keys = {_url_key(u) for u in URL_RE.findall(line)}
        if keys <= kept or QUOTE_BADGE_RE.search(line) or len(_lean(line)) < 15:
            continue
        kept |= keys
        rows.append("- " + re.sub(r"\[E(\d+)\]", r"[P1-E\1]", line.strip().lstrip("-*0123456789. ").strip()))
    if rows:
        audit = verify("\n".join(rows))
        dead = {_url_key(u) for u, _ in audit["dead"]}
        rows = _annotate_quotes("\n".join(rows), audit.get("quotes")).splitlines()
        rows = [r for r in rows if not QUOTE_BADGE_RE.search(r) and {_url_key(u) for u in URL_RE.findall(r)} - dead]
        rows = [URL_RE.sub(lambda m: "(죽은 링크 제외)" if _url_key(m.group()) in dead else m.group(), r) for r in rows]
    if not rows:
        return final_text
    note = "Pass 1이 인용했지만 Pass 2 최종본에 없는 출처입니다. 위 본문과 어긋나면 본문이 우선합니다."
    return f"{final_text.rstrip()}\n\n{CARRY_TITLE}\n{note}\n" + "\n".join(rows) + "\n"


CHANGE_RE = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s?([^\s\d,.(]*?)에서\s*\D{0,12}?(\d[\d,]*(?:\.\d+)?)\s?([^\s\d,.(]*?)(?:으로|로)(?![가-힣])")


def _num(text: str) -> float:
    return float(text.replace(",", ""))


def _derived(a: float, b: float, figure: str) -> bool:
    """Is this rate or multiple what the two values give, at the precision it is written with?"""
    value = re.search(r"\d[\d,]*(?:\.\d+)?", figure)[0]
    step = 10.0 ** -len(value.partition(".")[2])
    low, high = sorted((a, b))
    if low <= 0:
        return figure.endswith("%") and high > 0 and _num(value) == 100
    rates = [high / low] if "배" in figure else [100 * (high - low) / x for x in (low, high)] + [100 * low / high]
    return any(abs(r - _num(value)) <= step for r in rates)


def _check_figures(claim: str, sourced: set[str]) -> tuple[list[str], list[str]]:
    """(figures no source line has, figures that contradict the before and after values beside them).
    A rate the reader can recompute from two sourced values of the same unit needs no source of its own."""
    claim = re.sub(r"(?:19|20)\d\d년(?:\s?(?:\d{1,2}월|[상하]반기))?\s*", "", claim)  # "120원에서 2026년 165원으로"
    number = re.compile(r"(?<![\d.])(\d[\d,]*(?:\.\d+)?)\s?(%|[A-Za-z]+|[가-힣]?)")
    pairs = [(_num(m[1]), m[2]) for m in number.finditer(claim) if m[1].replace(",", "") in sourced]
    loose, wrong = [], []
    for f in dict.fromkeys(FIGURE_RE.findall(claim)):
        at = claim.find(f)
        rate = bool(re.search(r"%|배", f))
        before = [m for m in CHANGE_RE.finditer(claim[:at]) if at - m.end() <= 12 and m[2] == m[4]] if rate else []
        if before and not _derived(_num(before[-1][1]), _num(before[-1][3]), f):
            wrong.append(f"{before[-1][0]} … {f}")
        elif set(re.findall(r"\d+(?:\.\d+)*", f.replace(",", ""))) <= sourced:
            continue
        elif rate and any(u == v and a != b and _derived(a, b, f) for i, (a, u) in enumerate(pairs) for b, v in pairs[i + 1 :]):
            continue
        else:
            loose.append(f)
    return loose, wrong


def _audit_rigor(text: str) -> dict:
    """Zero-token check of scope, target selection and reasoning. Expects quote badges to be in place already."""
    text = text.split(CARRY_TITLE)[0]
    sections = [s for s in _split_sections(text) if s["level"] == 2]
    owners: dict[str, set[str]] = {}
    for u in URL_RE.findall(text):
        owners.setdefault(_source_owner(u), set()).add(_url_key(u))
    pages = sum(len(v) for v in owners.values())
    top = max(owners.items(), key=lambda kv: len(kv[1]), default=("", set()))
    gaps: list[str] = []
    if len(owners) < 5:
        gaps.append(f"[범위] 출처 운영 주체가 {len(owners)}곳뿐이다")
    elif len(top[1]) * 2 > pages:
        gaps.append(f"[범위] 출처 {pages}개 중 {len(top[1])}개가 {top[0]} 한 곳에 몰려 있다")

    plan = next((s for s in sections if "조사 범위" in s["title"]), None)
    questions = [r for r in plan["text"].splitlines() if re.match(r"\s*\|[\s*`]*Q\d", r)] if plan else []
    open_q = [r for r in questions if re.search(r"못\s?찾음|부분", r.rstrip(" |").rsplit("|", 1)[-1])]
    if not questions:
        gaps.append("[대상] '조사 범위와 대상' 표가 없어 무엇을 조사했는지 확인할 수 없다")
    gaps += [f"[대상] 답을 다 찾지 못한 질문: {_lean(r).strip(' |')[:160]}" for r in open_q]

    # An evidence entry runs from its [E#] line to the next entry, blank line or heading.
    evidence: dict[str, str] = {}
    current = None
    for line in text.splitlines():
        m = EVIDENCE_DEF_RE.match(line)
        if m:
            current = m.group(1)
            evidence[current] = f"{evidence.get(current, '')}\n{line}"
        elif not line.strip() or line.startswith("#"):
            current = None
        elif current:
            evidence[current] += "\n" + line

    concl = next((s for s in sections if DIGEST_PLAN[0][0].search(s["title"])), None)
    # The `이유:` sentence under a conclusion belongs to it.
    joined = re.sub(r"\n+[ \t>*_-]*(?=이유[*_]*\s*[:：])", " ", concl["text"]) if concl else ""
    claims = [c.strip() for c in joined.splitlines()[1:] if len(c.strip()) >= 40]
    outside = [r for r in text.splitlines() if not concl or r not in concl["text"]]
    backed = "\n".join(r for r in outside if URL_RE.search(r) or QUOTE_RE.search(r)) + "\n".join(evidence.values())
    backed_numbers = set(re.findall(r"\d+(?:\.\d+)*", backed.replace(",", "")))
    traced = 0
    for claim in claims:
        name = _lean(claim).lstrip("0123456789.-* ")[:70]
        refs = [n for r in EVIDENCE_REF_RE.findall(claim) for n in re.findall(r"E(\d+)", r)]
        unknown = [n for n in refs if n not in evidence]
        failed = [n for n in refs if n in evidence and re.search(r"\[인용(?:불일치|변형)\]", evidence[n])]
        if not evidence:
            pass  # Reported once below; the figures are still checked.
        elif not refs:
            gaps.append(f"[추론] 근거 번호가 없는 결론: {name}")
        elif unknown or failed:
            what = [f"E{n} 정의 없음" for n in unknown] + [f"E{n} 인용 대조 실패" for n in failed]
            gaps.append(f"[추론] 근거가 성립하지 않는 결론({', '.join(what)}): {name}")
        else:
            traced += 1
            backing = {_source_owner(u) for n in refs for u in URL_RE.findall(evidence[n])}
            if len(backing) < 2 and re.search(r"확신[*`]*\s*[:：]\s*[*`]*높음", claim):
                gaps.append(f"[검증] 출처가 한 곳 이하인데 확신을 '높음'으로 적은 결론: {name}")
        loose, wrong = _check_figures(claim, backed_numbers)
        if wrong:
            gaps.append(f"[검증] 전후 값과 계산이 맞지 않는 수치 {' / '.join(wrong[:3])}: {name}")
        if refs and not unknown:
            cited = set(re.findall(r"\d+(?:\.\d+)*", "\n".join(evidence[n] for n in refs).replace(",", "")))
            stray = [f for f in _check_figures(claim, cited)[0] if f not in loose]
            if stray:
                gaps.append(f"[추론] 가리킨 근거({', '.join('E' + n for n in refs)})에 없는 수치 {', '.join(stray[:5])}: {name}")
        if loose:
            gaps.append(f"[검증] 출처 있는 줄에서 찾을 수 없는 수치 {', '.join(loose[:5])}: {name}")
    if claims and not evidence:
        gaps.append(f"[추론] 결론 {len(claims)}개 모두 근거 번호가 없어 어떤 사실에서 나왔는지 추적할 수 없다")
    return {
        "pages": pages, "owners": len(owners), "questions": len(questions), "open": len(open_q),
        "claims": len(claims), "traced": traced, "gaps": gaps,
    }


def _rigor_line(r: dict) -> str:
    return (
        f"RIGOR_CHECK: sources={r['pages']}({r['owners']}곳), questions={r['questions'] - r['open']}/{r['questions']} 답함, "
        f"conclusions={r['traced']}/{r['claims']} 근거연결, gaps={len(r['gaps'])}"
    )


def _check_canary(markdown_text: str, depth: str = "ultra") -> tuple[bool, str]:
    """Zero-token Flash-Lite silent downgrade canary check on fetched report."""
    text = (markdown_text or "").strip()
    issues: list[str] = []
    if len(text) < 2200:
        issues.append(f"short({len(text)}<2200)")
    quotes = [
        m.group(1).strip()
        for m in re.finditer(r'QUOTE\s*:\s*"([^"]+)"', text, flags=re.I)
        if len(m.group(1).strip().split()) >= 5
    ]
    urls = {u.rstrip(".,;:") for u in re.findall(r"https?://[^\s)>\]\"',;`]+", text, flags=re.I)}
    if len(urls) < 4:
        issues.append(f"urls_low({len(urls)}<4)")
    if not re.search(r"AUDIT_COUNTS[`*]*\s*:", text, flags=re.I):
        issues.append("missing_AUDIT_COUNTS")
    if issues:
        return False, "WARN(" + ", ".join(issues) + ")"
    return True, f"PASS(chars={len(text)}, urls={len(urls)}, quotes={len(set(quotes))})"


def _send_smtp_message(cfg: dict[str, str], subject: str, full_body: str) -> None:
    msg = EmailMessage()
    msg["From"] = cfg["GMAIL_USER"]
    msg["To"] = cfg["GMAIL_TRIGGER_TO"]
    msg["Subject"] = subject
    msg.set_content(full_body, subtype="plain", charset="utf-8")
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as smtp:
            smtp.login(cfg["GMAIL_USER"], cfg["GMAIL_APP_PASSWORD"].replace(" ", ""))
            smtp.send_message(msg)
    except Exception as exc:
        sys.exit(f"[ERROR] SMTP 발송 실패: {exc}")


def _build_general_anchor(mode: str, depth: str, as_of_date: str) -> tuple[int, str]:
    """Anchors for non-coding topics (reference/landscape/service-structure/everyday research)."""
    depth = "ultra"
    if mode == "reason":
        return (
            14,
            f"[실행 앵커 — general / reason / {depth} (일반 주제 의사결정·구조 추론 · 기준일: {as_of_date})]\n"
            f"1. [Soft-Deadline Circuit Breaker] 시작 4분 또는 유효 조회 24회 도달 시 즉시 탐색을 마치고 Draft를 저장하라.\n"
            f"2. Phase 0 전제·판단 기준 고정(2~3줄) → Phase 1 근거 확보(최소 7회: 공식/1차 출처 + 실사용자 후기·커뮤니티·전문 매체) → Phase 2 상호 배타적 대안 3개·트레이드오프 비교 → Phase 3 반례 공격 3건 + Round 2 표적 반증(최소 7회, 총 14~22회) 완료 전 초안 작성 금지.\n"
            f"3. [Verbatim Quote & 플랜 B] 핵심 사실·수치·정책·가격·날짜마다 URL + 원문 5단어+ `QUOTE:\"...\"` 필수. 주력안과 공유 실패 요인이 없는 플랜 B + 사용자가 5분 안에 직접 확인할 `가장 싼 확인 방법`(어디서 무엇을 보면 되는지) 필수 수록. 코드·CLI 명령은 요청된 경우에만 넣는다.\n"
            f"4. 차단 URL 미산입·1:1 대체, 출처 분류([공식/1차]/[업체주장]/[실사용/합의]/[실사용/개별사례]/[추론]) 엄수, 말미 '## 검증 메타데이터' 3줄(AUDIT_COUNTS / AUDIT_R2_VERIFIED / AUDIT_UNVERIFIED_DROPPED) 필수 기록.\n",
        )
    return (
        18,
        f"[실행 앵커 — general / research / {depth} (일반·레퍼런스·서비스 구조 조사 · 기준일: {as_of_date})]\n"
        f"1. [Soft-Deadline Circuit Breaker] 시작 4분 또는 유효 조회 24회 도달 시 즉시 탐색을 마치고 Draft를 저장하라.\n"
        f"2. Phase 1 다축 병렬 탐색(공식/1차 출처: 기관·업체 공식 페이지·도움말·약관·보도자료 + 실사용/커뮤니티: 블로그·포럼·Reddit·네이버 블로그/카페·브런치·전문 매체 + 반례/비교 글, 최소 검색 5회 + 원문 열람 8페이지) → Phase 2 Round 2 표적 검증(최소 추가 검색 2회 + 원문 열람 4페이지: 핵심 사실·수치 1차 원문 대조, 공식 vs 실사용 충돌 해소) → 유효 합계 18~24회 완료 전 초안 작성 금지.\n"
        f"3. [레퍼런스 지도] 질문이 '어디에 정리 글이 많은지'·'보통 어떻게 구성되는지' 류이면 출처별(사이트/채널) 성격·신뢰도·갱신 빈도를 표로, 대표 사례 3~6개의 공통 구성 요소와 차이를 비교 표로 정리하라.\n"
        f"4. [Verbatim Quote & 플랜 B] 핵심 사실·수치·정책·날짜에 URL + 원문 5단어+ `QUOTE:\"...\"` 필수. 주력 결론이 틀릴 때의 대안 + 사용자가 5분 안에 직접 확인할 `가장 싼 확인 방법` 수록. 코드·CLI 명령은 요청된 경우에만 넣는다.\n"
        f"5. 차단 URL 미산입·1:1 대체, 출처 분류([공식/1차]/[업체주장]/[실사용/합의]/[실사용/개별사례]/[추론]) 엄수, 말미 '## 검증 메타데이터' 3줄 필수 기록.\n",
    )


def _build_mode_anchor(mode: str, depth: str, as_of_date: str, domain: str = "tech") -> tuple[int, str]:
    depth = "ultra"
    if domain == "general":
        return _build_general_anchor(mode, depth, as_of_date)
    if mode == "reason":
        return (
            14,
            f"[실행 앵커 — reason / {depth} (코딩·컴퓨터 아키텍처·디버깅 특화 · 기준일: {as_of_date})]\n"
            f"1. [Soft-Deadline Circuit Breaker] 시작 4분 또는 유효 조회 24회 도달 시 즉시 탐색을 마치고 Draft를 저장하라(6분 타임아웃·Context Rot 방어).\n"
            f"2. Phase 0 모호성 고정(핵심 전제/환경 제약 2~3줄) → Phase 1 정밀 근거 확보(최소 7회: 공식 문서/스펙 + GitHub 이슈/장애 원문) → Phase 2 상호 배타적 대안 3개 전개·트레이드오프 추론 → Phase 3 Absence-First Red-Team 반례 공격 3건 + Round 2 표적 반증(최소 7회, 총 14~22회) 완료 전 초안 작성 금지.\n"
            f"3. [Verbatim Quote & Zero-Shared-SPOF] 핵심 설정 키·플래그·버전·에러코드마다 URL + 원문 5단어+ `QUOTE:\"...\"` 필수. 주력안과 공유 장애점(SPOF)이 0인 플랜 B + 로컬에서 5분 내 실행할 `Cheapest Kill-Test` 명령어 필수 수록.\n"
            f"4. 차단 URL 미산입·1:1 대체, 5단계 출처 분류 엄수, 말미 '## 검증 메타데이터' 3줄(AUDIT_COUNTS / AUDIT_R2_VERIFIED / AUDIT_UNVERIFIED_DROPPED) 필수 기록.\n",
        )
    return (
        18,
        f"[실행 앵커 — research / {depth} (코딩·컴퓨터 스펙·실전장애 특화 · 기준일: {as_of_date})]\n"
        f"1. [Soft-Deadline Circuit Breaker] 시작 4분 또는 유효 조회 24회 도달 시 즉시 탐색을 마치고 Draft를 저장하라(6분 타임아웃·Context Rot 방어).\n"
        f"2. Phase 1 다축 병렬 탐색(공식 문서/릴리스노트/소스 뼈 + GitHub Issues/PR/Reddit/HN 살 + 회귀/breaking/vs 반례, 최소 검색 5회 + 원문 열람 8페이지) → Phase 2 강제 Round 2 표적 검증(최소 추가 검색 2회 + 원문 열람 4페이지: 스니펫 설정 키/플래그/버전 1차 원문 대조·공식vs실전 충돌 해소·경계 반례 검증) → 유효 합계 18~24회 완료 전 초안 작성 금지.\n"
        f"3. [Verbatim Quote & Zero-Shared-SPOF] 모든 핵심 설정 키·CLI 플래그·에러코드·수치에 URL + 원문 5단어+ `QUOTE:\"...\"` 필수. 주력안 실패 시 공유 의존성 0인 플랜 B + 로컬 5분 검증용 `Cheapest Kill-Test` 명령어 필수 수록.\n"
        f"4. 차단 URL 미산입·1:1 대체, 5단계 출처 분류 엄수([공식스펙]/[벤더주장]/[실전/합의]/[실전/개별사례]/[추론]), 말미 '## 검증 메타데이터' 3줄 필수 기록.\n",
    )


WEAK_TAG_RE = re.compile(r"\[(미확인|벤더주장|업체주장|실전/개별사례|실사용/개별사례)[^\]]*\]")


def _weak_claims(report_text: str, limit: int = 10) -> str:
    """Claims Pass 1 tagged as unverified, vendor-only or single-case: the best use of Pass 2 lookups."""
    picked: list[tuple[int, str]] = []
    for line in _lean(report_text).splitlines():
        m = WEAK_TAG_RE.search(line)
        text = line.strip(" -*|\t")
        if m and len(text) > 40:
            picked.append((0 if m.group(1) == "미확인" else 1, text[:220]))
    picked.sort(key=lambda x: x[0])
    return "\n".join(f"- {t}" for _, t in picked[:limit]) or "- 없음"


def _fit_pass1(text: str, budget: int) -> str:
    """Pass 1 in full when it fits; otherwise shed duplicated source quotes before cutting any findings."""
    if len(text) <= budget:
        return text
    parts = re.split(r"(?m)^(?=## )", text)
    text = "".join(re.sub(r'\s*[—|-]*\s*`?QUOTE:"[^"\n]*"`?(?: \[(?:인용불일치|인용변형|출처정정: [^\]\n]+)\])?', "", p) if p.startswith("## 1차 출처") else p for p in parts)
    if len(text) <= budget:
        return text
    note = "\n... [Pass 1 일부 생략]"
    return text[: budget - len(note)] + note


def _build_pass2_body(
    req_id_p2: str,
    as_of_date: str,
    backend: str,
    mode: str,
    orig_question: str,
    pass1_text: str,
    url_audit: dict,
    canary_msg: str,
    domain: str = "tech",
) -> str:
    if domain == "general":
        item_b = "   (b) Pass 1의 모든 핵심 사실·수치·가격·정책·날짜·사이트/서비스 특징을 1차 원문(공식 페이지·도움말·원 게시글)으로 적대 반증하고, 틀린 부분은 직접 패치하라. 코드·CLI는 원 질문이 요구한 경우에만 검증하라.\n"
        item_c = "   (c) 주력 결론의 치명적 2차 함정 2건 이상을 추가로 파헤치고, 주력안과 공유 실패 요인이 없는 플랜 B + 사용자가 5분 안에 직접 확인할 `가장 싼 확인 방법`을 완성하라.\n"
        item_c += f"   (d) 추천·비교 질문이면 신규 조회 중 최소 4회를 Pass 1이 빠뜨린 후보를 찾는 데 쓰고, 더 나은 후보는 순위에 넣어라. {CANDIDATE_RULE}"
        p2_url_hint = "살아있는 1차 공식/원 게시글 URL"
    else:
        item_b = "   (b) Pass 1 코드/스니펫의 모든 CLI 플래그·설정 키·환경변수·버전·API 헤더·OS(특히 Windows 11) 호환성을 1차 원문으로 적대 반증하고, 틀린 부분은 직접 패치하라.\n"
        item_c = "   (c) 주력안의 치명적 2차 함정 2건 이상을 추가로 파헤치고, 주력안과 공유 장애점(SPOF)이 0인 플랜 B + 5분 로컬 `Cheapest Kill-Test` 명령어를 완성하라.\n"
        p2_url_hint = "살아있는 1차 공식/GitHub URL"
    dead_lines = (
        "\n".join(f"- [{code}] {u}" for u, code in url_audit.get("dead", []))
        if url_audit.get("dead")
        else "- 없음"
    )
    weak_claims = _weak_claims(pass1_text)
    quotes = url_audit.get("quotes") or {}
    bad_quotes = "\n".join(
        [f'- [페이지에 없음] "{q[:200]}" ← {u}' for q, u in quotes.get("missing", [])[:12]]
        + [f'- [문구가 원문과 다름] "{q[:200]}" ← {u}' for q, u in quotes.get("altered", [])[:6]]
        + [f'- [URL 없음] "{q[:140]}"' for q in quotes.get("unsourced", [])[:8]]
    ) or "- 없음"
    rigor = _audit_rigor(pass1_text)
    rigor_gaps = "\n".join(f"- {g}" for g in rigor["gaps"][:12]) or "- 없음"
    head = (
        f"REQUEST_ID: {req_id_p2}\n"
        f"AS_OF_DATE: {as_of_date}\n"
        f"DELIVERY_MODE: {backend}\n"
        f"RESEARCH_DOMAIN: {domain}\n"
        f"RESEARCH_MODE: {mode}\n"
        f"RESEARCH_DEPTH: ultra_pass2\n"
        f"MIN_LOOKUPS: 14\n"
        f"REPORT_FILENAME: {req_id_p2}.md\n"
        f"---\n\n"
        f"[PASS 2: DISCARD-ALL 클린 컨텍스트 적대 반증 + 404 대체 + 3티어 Triage QA + 완결 최종본 합성]\n"
        f"1. [Soft-Deadline] 시작 4분 또는 유효 조회 20회 도달 시 즉시 탐색을 마치고 최종본을 Draft에 저장하라.\n"
        f"2. 너는 Pass 1의 탐색 노이즈에서 분리된 독립 검증·진화 담당이다. 아래 Pass 1 보고서를 그대로 믿지 말고 14~18회 신규 1차 원문 조회로:\n"
        f"   (a) 기계 검사에서 적발된 죽은 404 URL을 {p2_url_hint}로 1:1 대체하라.\n"
        f"{item_b}"
        f"{item_c}"
        f"3. [임의 삭제 금지 — 3티어 Triage QA 섹션 필수] Pass 1의 유효한 통찰을 문자 일치 편향으로 지우지 말고, 패치된 완결 보고서 본문 말미에 반드시 `## 3티어 독립 검증 리포트 (Pass 2 Triage QA)` 섹션을 추가해 `[CONTRADICTED_WITH_QUOTE]`(원문 5단어+ 인용+수정패치), `[FLAGGED_UNVERIFIED]`(미확인 배지 보존), `[SUPPORTED]`(통과 요약)을 기재하라.\n"
        f"4. {QUOTE_RULE}"
        f"{RIGOR_RULE}"
        f"Pass 1의 `[E#]` 번호는 그대로 두고 새 근거는 이어지는 번호를 써라. Pass 1에서 확인된 출처를 분량 때문에 빼지 마라(이 요청에서 1차 출처 상한은 16개가 아니라 30개). 틀려서 뺀 출처는 Triage 섹션에 사유를 적어라.\n"
        f"5. 첫 줄은 반드시 `REQUEST_ID: {req_id_p2}`로 시작하고, 임시보관함 제목은 `[AGY-REPORT] {req_id_p2}`로 저장하라.\n\n"
        f"### 원래 질문\n{orig_question[:2500]}\n\n"
        f"### Pass 1 로컬 기계 검수 결과 (AI 토큰 0%)\n"
        f"- CANARY: {canary_msg}\n"
        f"- URL_HEALTH: checked={url_audit.get('checked', 0)}, ok={url_audit.get('ok', 0)}, restricted={url_audit.get('restricted', 0)}, dead404={len(url_audit.get('dead', []))}\n"
        f"- DEAD_404_URLS (반드시 대체 또는 제거):\n{dead_lines}\n\n"
        f"### 인용 기계 대조 실패 (최우선 — 엔진이 인용 페이지 본문을 직접 열어 대조한 결과)\n"
        f"각 항목의 원문을 다시 찾아 정확한 문장과 URL로 교체하라. 못 찾으면 QUOTE를 지우고 그 주장을 `[미확인]`으로 낮추며, 그 주장에 기댄 결론·표·권장안도 함께 고쳐라. 본문의 `[출처정정: URL]`은 엔진이 찾은 올바른 출처이니 그 URL로 바꿔 써라.\n{bad_quotes}\n\n"
        f"### 품질 기계 검사 빈틈 (인용 실패 다음 순위 — 신규 조회로 메울 것)\n{rigor_gaps}\n\n"
        f"### 우선 검증 대상 (Pass 1이 스스로 근거가 약하다고 표시한 주장 — 여기부터 1차 원문 대조)\n{weak_claims}\n\n"
        f"### Pass 1 보고서 원문\n"
    )
    return head + _fit_pass1(pass1_text, MAX_PASS2_BODY_CHARS - len(head)) + "\n"


def _poll_until_fetched(
    req_id: str,
    cfg: dict[str, str],
    report_path: Path,
    max_wait_sec: int,
    refresh: bool = False,
) -> tuple[bool, dict[str, str], str]:
    if not refresh and report_path.exists() and report_path.stat().st_size > 0:
        return True, {}, ""
    if cfg.get("RESULT_BACKEND", "gmail_draft").lower() == "gmail_draft":
        if not is_app_password_configured(cfg):
            return False, {}, "GMAIL_APP_PASSWORD가 설정되지 않았습니다."
        with DraftWatcher(cfg) as watcher:
            return _poll_drafts(watcher, req_id, report_path, max_wait_sec)

    deadline = time.time() + max(0, max_wait_sec)
    fetch_meta: dict[str, str] = {}
    last_sync_err = ""
    while True:
        ok, err = sync_backend(cfg, req_id=req_id, report_path=report_path, meta=fetch_meta)
        last_sync_err = "" if ok else err
        if report_path.exists() and report_path.stat().st_size > 0:
            return True, fetch_meta, last_sync_err
        if time.time() >= deadline:
            return False, fetch_meta, last_sync_err
        time.sleep(SYNC_BACKEND_INTERVAL_SECONDS)


def _poll_drafts(
    watcher,
    req_id: str,
    report_path: Path,
    max_wait_sec: int,
    clock=time.time,
    sleep_fn=time.sleep,
) -> tuple[bool, dict[str, str], str]:
    deadline = clock() + max(0, max_wait_sec)
    meta: dict[str, str] = {}
    last_err = ""
    seen_body, seen_at = "", 0.0
    polls = 0
    while True:
        last_round = clock() >= deadline
        delay = POLL_INTERVAL_SECONDS
        try:
            body, date_header = watcher.find(req_id)
            # Drafts saved under an unexpected subject still carry the id in the body.
            if not body and (last_round or polls % 15 == 14):
                body, date_header = watcher.find(req_id, search_text=True)
            last_err = ""
            if body:
                if body != seen_body:
                    seen_body, seen_at = body, clock()
                # A draft without its closing metadata may still be growing: wait until it stops changing.
                if last_round or _report_complete(body) or clock() - seen_at >= DRAFT_SETTLE_SECONDS:
                    _save_draft(req_id, report_path, body, date_header, meta)
                    return True, meta, ""
        except Exception as exc:
            last_err = f"IMAP 조회 오류: {exc}"
            delay = SYNC_BACKEND_INTERVAL_SECONDS
        if last_round:
            return False, meta, last_err
        polls += 1
        sleep_fn(min(delay, max(0.0, deadline - clock())))


def _poll_with_resend(req_id, cfg, report_path, wait_sec, resend_fn, poll_fn=_poll_until_fetched):
    """Pass 1 wait. The monitor sometimes drops a mail silently, so resend once instead of waiting it out."""
    if wait_sec <= PASS2_RETRY_AFTER_SECONDS:
        return poll_fn(req_id, cfg, report_path, wait_sec, refresh=True)
    result = poll_fn(req_id, cfg, report_path, PASS2_RETRY_AFTER_SECONDS, refresh=True)
    # An IMAP error means we could not look, not that the mail was dropped.
    if not result[0] and not result[2]:
        resend_fn()
    if result[0]:
        return result
    remaining = max(wait_sec - PASS2_RETRY_AFTER_SECONDS, RESEND_GRACE_SECONDS)
    return poll_fn(req_id, cfg, report_path, remaining, refresh=True)


def _print_fetched_report(
    report_path: Path,
    full_text: str,
    fetch_meta: dict[str, str],
    show_full: bool,
    depth: str = "ultra",
    url_audit: dict | None = None,
    status: str = "READY",
) -> None:
    fresh = report_path.exists() and time.time() - report_path.stat().st_mtime < 86400
    pass1_path = report_path.with_name(f"{report_path.stem.removesuffix('-P2')}_pass1.md")
    if fresh and report_path.stem.endswith("-P2") and pass1_path.exists():
        carried = _carry_over(_read_report(pass1_path), full_text)
        if carried != full_text:
            report_path.write_text(carried, encoding="utf-8", newline="\n")
            full_text, url_audit = carried, None
    if url_audit is None:
        url_audit = _verify_urls_http(full_text)
    canary_ok, canary_msg = _check_canary(full_text, depth=depth)
    marked = _annotate_quotes(full_text, url_audit.get("quotes"))
    # Old reports are only marked on screen: their pages may have changed since they were written.
    if marked != full_text and fresh:
        report_path.write_text(marked, encoding="utf-8", newline="\n")
    full_text = marked

    print(f"STATUS: {status}")
    print(f"PATH: {report_path}")
    if fetch_meta.get("timing"):
        print(f"TIMING: {fetch_meta['timing']}")
    print(f"CANARY: {canary_msg}")
    print(
        f"URL_HEALTH: checked={url_audit['checked']}, ok={url_audit['ok']}, "
        f"restricted={url_audit['restricted']}, dead404={len(url_audit['dead'])}"
    )
    if url_audit["dead"]:
        print("DEAD_404_URLS: " + " | ".join(f"[{c}] {u}" for u, c in url_audit["dead"][:6]))

    if _quote_line(url_audit.get("quotes")):
        print(_quote_line(url_audit["quotes"]))
    rigor = _audit_rigor(full_text)
    if rigor:
        print(_rigor_line(rigor))

    if show_full:
        print("OUTPUT_MODE: full")
        print("----- REPORT START -----")
        print(full_text)
        print("----- REPORT END -----")
    else:
        summary_text, omitted = _extract_summary(full_text)
        print(f"OUTPUT_MODE: summary (full={len(full_text)} chars, summary={len(summary_text)} chars)")
        print("----- SUMMARY START -----")
        print(summary_text)
        print("----- SUMMARY END -----")
        if "[q!]" in summary_text:
            print("주의: [q!]가 붙은 주장은 인용문을 해당 페이지에서 찾지 못했습니다. 근거로 쓰지 말고 직접 확인하세요.")
        if rigor and rigor["gaps"]:
            print("GAPS (이 부분은 확정된 사실처럼 쓰지 말 것):\n" + "\n".join(f"- {g}" for g in rigor["gaps"][:6]))
        if omitted:
            print("SECTIONS (번호 | 줄 | 압축 글자수):\n" + "\n".join(omitted))
            print(f'MORE: 필요한 절만 python "{Path(__file__)}" fetch --id {report_path.stem} --section 번호[,번호] (원문 인용·URL까지 필요하면 PATH의 해당 줄을 읽기)')


def _dispatch_and_poll_pass2(
    cfg: dict[str, str],
    req_id_p2: str,
    subj_p2: str,
    body_p2: str,
    p2_path: Path,
    p2_wait: int,
    settle_sec: int = PASS2_SETTLE_SECONDS,
    retry_after_sec: int = PASS2_RETRY_AFTER_SECONDS,
    send_fn=_send_smtp_message,
    poll_fn=_poll_until_fetched,
    sleep_fn=time.sleep,
) -> tuple[bool, dict[str, str], str, int]:
    """Route Pass 2 to a dedicated monitor (`GMAIL_TRIGGER_TO_P2`) with zero settle wait when configured,
    else wait `settle_sec` on the shared monitor; retry once on a fresh subject thread if no Draft arrives."""
    p2_to = cfg.get("GMAIL_TRIGGER_TO_P2", "").strip()
    dedicated_p2 = bool(p2_to and p2_to != cfg.get("GMAIL_TRIGGER_TO", "").strip())
    send_cfg = {**cfg, "GMAIL_TRIGGER_TO": p2_to} if p2_to else cfg
    effective_settle = 0 if dedicated_p2 else settle_sec
    if effective_settle > 0:
        print(f"PASS2_SETTLE_WAIT: {effective_settle}s", flush=True)
        sleep_fn(effective_settle)

    send_fn(send_cfg, subj_p2, body_p2)
    dest_hint = f" -> {p2_to}" if dedicated_p2 else ""
    print(f"PASS2_SENT: {req_id_p2}{dest_hint}", flush=True)

    first_wait = min(p2_wait, retry_after_sec) if p2_wait > retry_after_sec else p2_wait
    ok2, meta2, err2 = poll_fn(req_id_p2, cfg, p2_path, first_wait, refresh=True)
    if ok2:
        return True, meta2, err2, 1

    remaining = p2_wait - first_wait
    if remaining < 180:
        return False, meta2, err2, 1

    # shortcut: single retry after 6m gateway timeout; if account-wide monitor cooldown still drops it, raise settle to ~15m
    send_fn(send_cfg, f"{subj_p2} (retry)", body_p2)
    print(f"PASS2_RETRY_SENT: {req_id_p2}{dest_hint} (after {first_wait}s no-draft)", flush=True)
    ok2, meta2, err2 = poll_fn(req_id_p2, cfg, p2_path, remaining, refresh=True)
    return ok2, meta2, err2, 2


def cmd_send(args, cfg: dict[str, str]) -> None:
    if not args.approved:
        sys.exit(
            "[BLOCKED] 사용자 명시 승인 없이는 발송할 수 없습니다. "
            "사용자에게 질문 요약과 사유를 보여주고 승인을 받은 뒤 --approved 플래그를 붙여 실행하세요."
        )
    if not is_app_password_configured(cfg):
        sys.exit(
            f"[ERROR] GMAIL_APP_PASSWORD가 아직 설정되지 않았습니다. "
            f"{ENV_PATH} 파일에 Google 16자리 앱 비밀번호를 입력한 뒤 다시 시도하세요."
        )

    body_path = Path(args.body_file)
    if not body_path.exists():
        sys.exit(f"[ERROR] 질문 파일이 없습니다: {body_path}")
    body = _read_report(body_path).strip()
    if not body:
        sys.exit("[ERROR] 질문 파일이 비어 있습니다.")
    if len(body) > MAX_BODY_CHARS:
        sys.exit(
            f"[ERROR] 질문 본문이 너무 깁니다({len(body)}자). {MAX_BODY_CHARS}자 이내로 핵심만 요약하세요."
        )

    raw_depth = getattr(args, "depth", "ultra")
    if raw_depth != "ultra":
        print(f"[INFO] --depth {raw_depth}는 제거되어 ultra(2-Pass)로 실행합니다.", flush=True)
    depth = "ultra"
    cache_key = _cache_key(body, args.domain, args.mode, depth)
    cached = None if args.fresh else _cached_report(cache_key, cfg, depth)
    if cached:
        print(f"CACHE: HIT ({cached[0]}, 24시간 내 같은 질문 — 새로 조사하려면 --fresh)")
        _print_fetched_report(cached[1], _read_report(cached[1]), {}, show_full=False, depth=depth)
        return

    with acquire_send_lock():
        check_and_record_rate_limit(cfg, dry_run=True)

        req_id = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        as_of_date = datetime.date.today().isoformat()
        clean_title = args.title.strip()[:60]
        subject = f"[AGY-RESEARCH] {req_id} | {clean_title}"
        backend = cfg.get("RESULT_BACKEND", "gmail_draft").lower()
        mode = args.mode
        domain = args.domain
        min_lookups, mode_anchor = _build_mode_anchor(mode, depth, as_of_date, domain)

        full_body = (
            f"REQUEST_ID: {req_id}\n"
            f"AS_OF_DATE: {as_of_date}\n"
            f"DELIVERY_MODE: {backend}\n"
            f"RESEARCH_DOMAIN: {domain}\n"
            f"RESEARCH_MODE: {mode}\n"
            f"RESEARCH_DEPTH: {depth}\n"
            f"MIN_LOOKUPS: {min_lookups}\n"
            f"REPORT_FILENAME: {req_id}.md\n"
            f"---\n\n"
            f"{body}\n\n"
            f"---\n"
            f"{mode_anchor}"
            f"{QUOTE_RULE}"
            f"{RIGOR_RULE}"
            f"{CANDIDATE_RULE if domain == 'general' else ''}"
        )

        _send_smtp_message(cfg, subject, full_body)
        check_and_record_rate_limit(
            cfg,
            dry_run=False,
            req_meta={"id": req_id, "title": clean_title, "mode": f"{domain}/{mode}", "depth": depth},
        )

    wait_sec = max(getattr(args, "wait", 0), 0)
    one_stop_ultra = wait_sec > 0
    _remember_request(cache_key, f"{req_id}-P2" if one_stop_ultra else req_id)

    def _resend() -> None:
        usage = load_usage()
        if int(usage.get("count", 0)) >= int(cfg.get("DAILY_LIMIT", "30")):
            print("RESEND_SKIPPED: 일일 상한 도달", flush=True)
            return
        _send_smtp_message(cfg, f"{subject} (retry)", full_body)
        usage["count"] = int(usage.get("count", 0)) + 1
        usage["last_ts"] = time.time()
        save_usage(usage)
        print(f"PASS1_RETRY_SENT: {req_id} ({PASS2_RETRY_AFTER_SECONDS}s 동안 초안 없음)", flush=True)

    print("STATUS: SENT")
    print(f"REQUEST_ID: {req_id}")
    print(f"DOMAIN: {args.domain}")
    print(f"MODE: {mode}")
    print(f"DEPTH: {depth}")
    print(f"BACKEND: {backend}")

    # One-stop 2-Pass orchestration when `--wait > 0`
    if wait_sec > 0:
        p1_wait = min(wait_sec, 660)
        p1_path = resolve_report_path(req_id, cfg)
        ok1, meta1, err1 = _poll_with_resend(req_id, cfg, p1_path, p1_wait, _resend)
        if not ok1:
            print("STATUS: PENDING_PASS1")
            if err1:
                print(f"SYNC_WARNING: {err1}")
            print(f'RESUME_HINT: Pass 1 회수 후 수동 확인: python "{Path(__file__)}" fetch --id {req_id} --wait 420')
            return

        p1_text = _read_report(p1_path)
        p1_backup = p1_path.with_name(f"{req_id}_pass1.md")
        p1_backup.write_text(p1_text, encoding="utf-8")
        p1_url_audit = _verify_urls_http(p1_text)
        p1_text = _annotate_quotes(p1_text, p1_url_audit.get("quotes"))
        p1_backup.write_text(p1_text, encoding="utf-8", newline="\n")
        _, p1_canary_msg = _check_canary(p1_text, depth="ultra")
        print(f"PASS1_READY: {p1_backup} ({len(p1_text)} chars | {p1_canary_msg} | dead404={len(p1_url_audit['dead'])})")
        if _quote_line(p1_url_audit.get("quotes")):
            print(f"PASS1_{_quote_line(p1_url_audit['quotes'])}", flush=True)

        # Dispatch Pass 2 after settle wait (avoid colliding with Pass 1 wrap-up / monitor cooldown)
        req_id_p2 = f"{req_id}-P2"
        subj_p2 = f"[AGY-RESEARCH] {req_id_p2} | [P2 검증·패치] {clean_title[:45]}"
        body_p2 = _build_pass2_body(
            req_id_p2, as_of_date, backend, mode, body, p1_text, p1_url_audit, p1_canary_msg,
            domain=args.domain,
        )
        # Update usage count +1 for Pass 2 without blocking on cooldown
        usage = load_usage()
        usage["count"] = int(usage.get("count", 0)) + 1
        usage["last_ts"] = time.time()
        usage["last_request_id"] = req_id_p2
        save_usage(usage)

        p2_path = resolve_report_path(req_id_p2, cfg)
        has_p2_monitor = bool(
            cfg.get("GMAIL_TRIGGER_TO_P2", "").strip()
            and cfg.get("GMAIL_TRIGGER_TO_P2", "").strip() != cfg.get("GMAIL_TRIGGER_TO", "").strip()
        )
        if args.preview:
            _dispatch_and_poll_pass2(
                cfg, req_id_p2, subj_p2, body_p2, p2_path, 0, poll_fn=lambda *_a, **_k: (False, {}, "")
            )
            print("PREVIEW: 아래는 2차 검증 전 Pass 1 요약입니다. 최종본이 확정본이며 결론이 바뀔 수 있습니다.")
            print(f'FINAL_HINT: python "{Path(__file__)}" fetch --id {req_id_p2} --wait 540')
            _print_fetched_report(
                p1_backup, p1_text, meta1, show_full=False, depth="ultra", url_audit=p1_url_audit, status="PREVIEW_P2_PENDING"
            )
            return
        p2_wait = max(360, wait_sec - 120 - (0 if has_p2_monitor else PASS2_SETTLE_SECONDS))
        ok2, meta2, err2, _attempts = _dispatch_and_poll_pass2(
            cfg, req_id_p2, subj_p2, body_p2, p2_path, p2_wait
        )
        if ok2:
            p2_text = _read_report(p2_path)
            _print_fetched_report(p2_path, p2_text, meta2, show_full=False, depth="ultra")
        else:
            print("STATUS: PASS2_PENDING_FALLBACK_TO_PASS1")
            if err2:
                print(f"SYNC_WARNING: {err2}")
            print(f'PASS2_RESUME_HINT: python "{Path(__file__)}" fetch --id {req_id_p2} --wait 420')
            _print_fetched_report(p1_backup, p1_text, meta1, show_full=False, depth="ultra", url_audit=p1_url_audit)
        return

    print(
        f'NEXT: 4~8분 후 `python "{Path(__file__)}" fetch --id {req_id} --wait 0` '
        f'(또는 대기 시 `--wait 720`)으로 결과를 회수하세요.'
    )


# (heading pattern, max chars) in the order a reader needs them; sources and audit data stay in the file.
# The recommended design or comparison table is the answer itself. Pass 2 corrections are already worked into the text.
DIGEST_PLAN = [
    (re.compile(r"결론|conclusion|summary|요약|추천", re.I), 2400),
    (re.compile(r"채택|레퍼런스\s*지도|대표\s*사례|구현\s*패턴|스니펫", re.I), 3200),
    (re.compile(r"플랜\s*B|차선책", re.I), 1000),
    (re.compile(r"Kill-Test|확인 방법", re.I), 900),
    (re.compile(r"미확인|충돌|한계|unresolved", re.I), 1000),
]
EVIDENCE_LIST_RE = re.compile(r"근거\s*[:：]\s*(?:\[?[EC]\d+\]?(?:\s*[~,/·-]\s*)?)+\s*\|\s*")


def _lean(text: str) -> str:
    """Drop verbatim quotes and URLs (they stay in the saved report) but keep every claim. `[q]` marks a quoted claim.
    Code blocks are left untouched."""
    out: list[str] = []
    in_code = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_code = not in_code
            out.append(line)
            continue
        if in_code:
            out.append(line)
            continue
        bare = re.sub(r'`?QUOTE\s*:\s*(?:"[^"\n]*"|“[^”\n]*”)`?', "[q]", line)
        bare = QUOTE_BADGE_RE.sub("", bare.replace("[q] [인용불일치]", "[q!]"))
        bare = EVIDENCE_LIST_RE.sub("", bare)
        bare = re.sub(r"\[([^\]\n]+)\]\(https?://(?:\([^()\s]*\)|[^()\s])+\)", r"\1", bare)
        bare = re.sub(r"\(\s*`?https?://[^\s`)]+`?\s*\)|`https?://[^\s`]+`|<https?://[^\s>]+>", "", bare)
        # One mark per run of quotes; a failed one wins over the good ones beside it.
        bare = re.sub(r"(?:\[q!?\][\s,/·|]*){2,}", lambda m: "[q!] " if "[q!]" in m.group() else "[q] ", bare)
        if bare != line:
            if not re.sub(r"\[q!?\]|[\s\-*|:.,·—()0-9]", "", bare):
                mark = "[q!]" if "[q!]" in bare else "[q]" if "[q]" in bare else ""
                if mark and out and out[-1].strip() and not out[-1].rstrip().endswith((mark, "[q!]", "|", "```")):
                    out[-1] = out[-1].rstrip().removesuffix(" [q]") + f" {mark}"
                continue
            bare = re.sub(r"(?<=\S) {2,}", " ", bare).rstrip()
        if line.strip() in {"---", "***"} or (not bare.strip() and out and not out[-1].strip()):
            continue
        out.append(bare)
    return "\n".join(out).strip()


def _split_sections(report_text: str) -> list[dict]:
    """`##`/`###` sections numbered in file order, ignoring headings inside code blocks."""
    lines = report_text.splitlines()
    heads: list[tuple[int, int, str]] = []
    in_code = False
    for i, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            in_code = not in_code
        m = None if in_code else re.match(r"(#{2,3}) +(.+)", line)
        if m:
            heads.append((i, len(m.group(1)), m.group(2).strip()))
    sections = []
    for n, (start, level, title) in enumerate(heads):
        end = next((h[0] for h in heads[n + 1 :] if h[1] <= level), len(lines))
        sections.append(
            {"no": n + 1, "level": level, "title": title, "start": start + 1, "end": end, "text": "\n".join(lines[start:end])}
        )
    return sections


def _clip(text: str, limit: int, start: int, end: int) -> str:
    if len(text) <= limit:
        return text
    cut = text[:limit]
    cut = cut[: cut.rfind("\n")] if cut.rfind("\n") > limit // 2 else cut
    if cut.count("```") % 2:
        cut += "\n```"
    return f"{cut.rstrip()}\n… [잘림: 전체는 L{start}-L{end}]"


def _extract_summary(report_text: str) -> tuple[str, list[str]]:
    """Decision-ready digest plus a numbered index of every section that was left out or cut."""
    sections = _split_sections(report_text)
    blocks: list[str] = []
    shown: set[int] = set()
    used = 0
    if sections and not any(s["level"] == 2 and DIGEST_PLAN[0][0].search(s["title"]) for s in sections):
        # No conclusion section: such reports put their TL;DR above the first heading.
        lead_end = sections[0]["start"] - 1
        lead = _clip(_lean("\n".join(report_text.splitlines()[:lead_end])), DIGEST_PLAN[0][1], 1, lead_end)
        blocks.append(lead)
        used = len(lead)
    for pattern, limit in DIGEST_PLAN:
        sec = next((s for s in sections if s["level"] == 2 and s["no"] not in shown and pattern.search(s["title"])), None)
        if sec is None or DIGEST_MAX_CHARS - used < 200:
            continue
        # A Plan B or triage subsection answers the question better than the start of its parent.
        subs = [s for s in sections if s["level"] == 3 and sec["start"] < s["start"] <= sec["end"]]
        part = next((s for s in subs if s["no"] not in shown and pattern.search(s["title"])), sec)
        if part is sec and shown & {s["no"] for s in subs}:
            continue  # the parent of something already printed has nothing under this heading
        text = _lean(part["text"])
        block = _clip(text, min(limit, DIGEST_MAX_CHARS - used), part["start"], part["end"])
        if part is sec and block == text:
            shown.add(sec["no"])
            shown.update(s["no"] for s in subs)
        elif block == text:
            shown.add(part["no"])
        blocks.append(block)
        used += len(block)

    if not blocks:
        fallback = report_text.strip()
        if len(fallback) > 2000:
            fallback = fallback[:2000].rstrip() + "\n... [truncated — see full report PATH]"
        return fallback, [_index_line(s) for s in sections]
    return "\n\n".join(blocks), [_index_line(s) for s in sections if s["no"] not in shown]


def _index_line(sec: dict) -> str:
    title = re.sub(r"[`*]", "", sec["title"])
    title = title if len(title) <= 48 else title[:47] + "…"
    return f"{'  ' if sec['level'] == 3 else ''}{sec['no']} {title} | L{sec['start']}-{sec['end']} | {len(_lean(sec['text']))}"


def _print_sections(report_path: Path, wanted: str) -> None:
    sections = _split_sections(_read_report(report_path))
    try:
        numbers = {int(x) for x in wanted.split(",") if x.strip()}
    except ValueError:
        sys.exit("[ERROR] --section은 SECTIONS 목록의 번호를 쉼표로 적으세요. 예: --section 3,7")
    unknown = numbers - {s["no"] for s in sections}
    if unknown or not numbers:
        sys.exit(f"[ERROR] 없는 절 번호: {sorted(unknown)} (1-{len(sections)} 중에서 고르세요)")
    printed_to = 0
    for sec in sections:
        if sec["no"] in numbers and sec["start"] > printed_to:  # skip a subsection its parent already printed
            print(f"[{sec['no']} | L{sec['start']}-L{sec['end']}]\n{_lean(sec['text'])}\n")
            printed_to = sec["end"]


def _search_reports(paths: list[Path], query: str, max_chars: int) -> tuple[list[str], int]:
    """Rank single lines (bullets, table rows, paragraphs) of saved reports by how many query terms they hold.
    The report as a whole must hold most of the terms; asking that of each line lost facts written without the topic's name."""
    terms = [t for t in re.split(r"[\s,]+", query.lower()) if len(t) > 1]
    hits: list[tuple[float, str, str]] = []
    for path in paths:
        body = _read_report(path)
        if sum(t in body.lower() for t in terms) < (len(terms) // 2 + 1 if len(terms) > 2 else 1):
            continue
        lines = body.splitlines()
        title = ""
        for no, line in enumerate(lines, start=1):
            if line.startswith("#"):
                title = re.sub(r"[#`*]", "", line).strip()
                continue
            if re.search(r"1차 출처 URL|메타데이터|SUPPORTED", title):
                continue
            low, low_title = line.lower(), title.lower()
            in_line = sum(t in low for t in terms)
            if not in_line:
                continue
            score = in_line + 0.5 * sum(t in low_title and t not in low for t in terms)
            text = _lean(line).strip(" -*|\t")
            if len(re.sub(r"\[[^\]]*\]|\W", "", text)) < 15:  # the fact is only inside the quote
                text = re.sub(r"https?://\S+", "", line).strip(" -*|\t—")
            if len(text) >= 20:
                hits.append((score, path.stem, f"[{path.stem} L{no} · {title[:36]}] {text[:420]}"))
    # Best coverage first, newest report first on ties.
    hits.sort(key=lambda h: (h[0], h[1]), reverse=True)
    out: list[str] = []
    used = 0
    for _, _, text in hits:
        if used + len(text) > max_chars:
            break
        out.append(text)
        used += len(text)
    return out, len(hits)


def cmd_search(args, cfg: dict[str, str]) -> None:
    if args.id:
        paths = [resolve_report_path(args.id, cfg)]
        if not paths[0].is_file():
            sys.exit(f"[ERROR] 저장된 보고서가 없습니다: {paths[0]}")
    else:
        folder = resolve_report_path("x", cfg).parent
        # Skip Pass 1 copies whose verified Pass 2 exists.
        paths = [
            f for f in folder.glob("*.md")
            if not f.stem.endswith("_pass1") and (f.stem.endswith("-P2") or not (folder / f"{f.stem}-P2.md").exists())
        ]
    found, total = _search_reports(paths, args.query, max(200, args.max_chars))
    print(f"SEARCH: {len(found)}/{total} hits in {len(paths)} reports (저장된 조사 결과이며 번호 앞 8자리가 조사일)")
    print("\n".join(found) or "NO_MATCH: 저장된 조사에 없습니다.")


def _cache_key(body: str, domain: str, mode: str, depth: str) -> str:
    raw = json.dumps([" ".join(body.split()), domain, mode, depth], ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _load_cache() -> dict:
    try:
        data = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        cutoff = time.time() - CACHE_TTL_HOURS * 3600
        return {k: v for k, v in data.items() if v["ts"] > cutoff}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def _remember_request(key: str, final_id: str) -> None:
    cache = _load_cache()
    cache[key] = {"id": final_id, "ts": time.time()}
    CACHE_PATH.write_text(json.dumps(cache, indent=1), encoding="utf-8")


def _cached_report(key: str, cfg: dict[str, str], depth: str) -> tuple[str, Path] | None:
    """A finished report for the identical question, or None. Reports that failed the canary are not reused."""
    hit = _load_cache().get(key)
    if not hit:
        return None
    path = resolve_report_path(hit["id"], cfg)
    if path.is_file() and _check_canary(_read_report(path), depth=depth)[0]:
        return hit["id"], path
    return None


def cmd_fetch(args, cfg: dict[str, str]) -> None:
    report_path = resolve_report_path(args.id, cfg)
    try:
        max_wait_cap = int(cfg.get("MAX_WAIT_SECONDS", str(DEFAULT_MAX_WAIT_SECONDS)))
    except ValueError:
        max_wait_cap = DEFAULT_MAX_WAIT_SECONDS
    max_wait_cap = min(max(max_wait_cap, 60), 3600)
    requested_wait = max(args.wait, 0)
    if requested_wait > max_wait_cap:
        print(
            f"[WARN] --wait {requested_wait}초가 최대 상한({max_wait_cap}초)으로 조정되었습니다 "
            f"(.env의 MAX_WAIT_SECONDS로 변경 가능).",
            file=sys.stderr,
        )
    max_wait = min(requested_wait, max_wait_cap)
    ok, fetch_meta, last_sync_err = _poll_until_fetched(args.id, cfg, report_path, max_wait, refresh=args.refresh)
    if ok and args.section:
        _print_sections(report_path, args.section)
        return
    if ok:
        full_text = _read_report(report_path)
        _print_fetched_report(report_path, full_text, fetch_meta, show_full=args.full)
        return
    print("STATUS: PENDING")
    print(f"EXPECTED_PATH: {report_path}")
    if last_sync_err:
        print(f"SYNC_WARNING: {last_sync_err}")
    print(
        f"아직 보고서가 도착하지 않았습니다({max_wait}초 대기 완료). "
        "심층 조사가 진행 중이거나 일시적 트리거 지연(최대 ~10분), 또는 Google AI Pro 5시간 태스크 한도 도달 가능성이 있습니다."
    )
    print(
        f'RESUME_HINT: 추가 대기하려면 `python "{Path(__file__)}" fetch --id {args.id} --wait 420`을 실행하세요.'
    )


def main() -> None:
    cfg = load_env(ENV_PATH)
    parser = argparse.ArgumentParser(description="AGY -> Gemini Web Safe Research Bridge")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="현재 설정, 일일 사용량/쿨다운, 저장소 동기화 상태 확인")

    p_send = sub.add_parser("send", help="승인된 리서치 질문을 Gmail 모니터로 발송")
    p_send.add_argument("--title", required=True, help="짧은 주제 제목")
    p_send.add_argument("--body-file", required=True, help="요약된 마크다운 질문 파일 경로")
    p_send.add_argument(
        "--mode",
        choices=["research", "reason"],
        default="research",
        help="작업 모드: research(기본, 뼈+살 심층 조사 60:15:15:10) 또는 reason(근거 기반 심층 추론·반례 검증 30:35:25:10)",
    )
    p_send.add_argument(
        "--domain",
        choices=["tech", "general"],
        default="tech",
        help="주제 영역: tech(기본, 코딩·컴퓨터·개발·인프라) 또는 general(일상·비즈니스·사이트/서비스 레퍼런스 등 비코딩 주제)",
    )
    p_send.add_argument("--depth", default="ultra", help=argparse.SUPPRESS)
    p_send.add_argument(
        "--wait",
        type=int,
        default=0,
        help="발송 후 자동 대기·회수 초(지정 시 Pass 1->404검수->Pass 2까지 원스톱 자동 실행)",
    )
    p_send.add_argument(
        "--preview",
        action="store_true",
        help="Pass 1이 오면 Pass 2를 발송해 두고 Pass 1 요약을 먼저 출력(최종본은 fetch로 회수)",
    )
    p_send.add_argument("--fresh", action="store_true", help="24시간 내 같은 질문의 저장된 보고서를 쓰지 않고 새로 조사")
    p_send.add_argument("--approved", action="store_true", help="사용자의 명시적 발송 승인 확인")

    p_fetch = sub.add_parser("fetch", help="완료된 마크다운 보고서 회수")
    p_fetch.add_argument("--id", required=True, help="send 시 발급된 REQUEST_ID")
    p_fetch.add_argument(
        "--wait", type=int, default=0, help="최대 대기 초(기본 상한 1200초, .env MAX_WAIT_SECONDS로 조정 가능)"
    )
    p_fetch.add_argument("--section", default="", help="요약의 SECTIONS 번호(쉼표 구분)만 인용·URL을 뺀 압축본으로 출력")
    p_fetch.add_argument(
        "--full", action="store_true", help="요약 대신 보고서 전문 전체를 stdout으로 출력"
    )
    p_fetch.add_argument(
        "--refresh", action="store_true", help="로컬 캐시가 있어도 백엔드(IMAP/Git)에서 다시 동기화"
    )

    p_search = sub.add_parser("search", help="저장된 보고서에서 관련 대목만 검색(발송 없음)")
    p_search.add_argument("--query", required=True, help="핵심어를 공백으로 구분")
    p_search.add_argument("--id", default="", help="특정 보고서 안에서만 검색")
    p_search.add_argument("--max-chars", type=int, default=2000)

    args = parser.parse_args()
    if args.command == "status":
        cmd_status(args, cfg)
    elif args.command == "send":
        cmd_send(args, cfg)
    elif args.command == "fetch":
        cmd_fetch(args, cfg)
    elif args.command == "search":
        cmd_search(args, cfg)


if __name__ == "__main__":
    import updates
    try:
        main()
    finally:
        updates.notice()
