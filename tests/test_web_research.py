# Self-check for Gmail redirect unwrapping, synthetic http:// cleanup,
# timing telemetry, v2 Canary/URL filtering, and compact summary extraction:
#   python -I tests/test_web_research.py
import importlib.util
import pathlib

SCRIPT_PATH = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "web_research.py"
spec = importlib.util.spec_from_file_location("web_research", SCRIPT_PATH)
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)

# 1. Gmail redirect URL unwrapping & synthetic http:// cleanup tests
c = w._clean_draft_body
assert (
    c(
        "폼(`https://www.google.com/url?q=https://forms.gle/AbCdEfExample123%2560)%25EC%259D%2584&source=gmail&ust=1796379873893000&sa=E 직접"
    )
    == "폼(`https://forms.gle/AbCdEfExample123`)을 직접"
)
assert (
    c("[x](https://www.google.com/url?q=https://a.dev/p&source=gmail&ust=1&usg=AOv-Vaw1) next")
    == "[x](https://a.dev/p) next"
)
assert c("see https://www.google.com/url?q=https://b.dev/q) end") == "see https://b.dev/q) end"

# Bare domains / paths / CIDRs auto-linkified by Gmail as q=http://...
assert (
    c(
        "도메인 `https://www.google.com/url?q=http://api.example.com&source=gmail&ust=1&sa=E`, "
        "`*.https://www.google.com/url?q=http://cdn.example.net&source=gmail&ust=1&sa=E`"
    )
    == "도메인 `api.example.com`, `*.cdn.example.net`"
)
assert (
    c("문서(`https://www.google.com/url?q=http://docs.example.org/guide/config%60&source=gmail&ust=1&sa=E)")
    == "문서(`docs.example.org/guide/config`)"
)
assert (
    c("루프백(`https://www.google.com/url?q=http://127.0.0.0/8%60&source=gmail&ust=1&sa=E)")
    == "루프백(`127.0.0.0/8`)"
)

# Legitimate explicit-port and localhost HTTP URLs must be preserved
assert (
    c('proxy "https://www.google.com/url?q=http://proxy.internal:8080&source=gmail&ust=1&sa=E"')
    == 'proxy "http://proxy.internal:8080"'
)
assert (
    c("dev https://www.google.com/url?q=http://localhost:3000/api&source=gmail&ust=1&sa=E ok")
    == "dev http://localhost:3000/api ok"
)
assert (
    c("local https://www.google.com/url?q=http://localhost/health&source=gmail&ust=1&sa=E ok")
    == "local http://localhost/health ok"
)

# Defensive residual patterns
assert c("allow *.http://example.com and http://10.0.0.0/8") == "allow *.example.com and 10.0.0.0/8"

# 2. Timing formatting test
t_ok = w._format_timing("20261204-113012", "Thu, 3 Dec 2026 20:33:08 -0600")
assert "draft_saved=" in t_ok and ("elapsed=2m56s" in t_ok or "sent=" in t_ok)

# 3. Research-mode v2 compact summary + Plan B + 3-Tier QA + audit metadata extraction
research_report = """REQUEST_ID: 20261205-111111-P2

## 3줄 핵심 결론 (기준일: 2026-12-05)
- 뼈+살 요약 1 [공식스펙]
- 뼈+살 요약 2 [실전/합의]

## 뼈: 공식 스펙·근본 메커니즘·버전 경계
- 공식 상세

## 살: 실전 장애·커뮤니티 해법·반례
- GitHub 이슈 상세

## 의사결정 매트릭스 및 공식(뼈) vs 실전(살) 갭
| 항목 | 공식 | 실전 |
|---|---|---|
| A | 1 | 2 |

## 검증된 구현 패턴 / 핵심 스니펫
```python
x = 1
```

## 플랜 B (Zero-Shared-SPOF 차선책) 및 5분 Cheapest Kill-Test
- 플랜 B 실행 요약

## 반례·실패 시나리오 및 주의 함정
- [ ] 함정 [공식스펙]

## 미확인 / 출처 간 충돌 / 벤더 주장 분리
- 벤더 주장 1건 [벤더주장]

## 1차 출처 URL (공식 + 실전/커뮤니티)
- https://example.com/official | QUOTE:"this is a verbatim quote over five words"

## 검증 메타데이터
- `AUDIT_COUNTS`: R1_search=5, R1_read=8, R2_search=3, R2_read=5, blocked_replaced=1
- AUDIT_R2_VERIFIED: 환경변수 철자 원문 대조 완료
- AUDIT_UNVERIFIED_DROPPED: 벤더 마케팅 수치 분리

## 3티어 독립 검증 리포트 (Pass 2 Triage QA)
- [SUPPORTED] 통과 요약
"""
r_sum, r_omit = w._extract_summary(research_report)
assert "## 3줄 핵심 결론" in r_sum
assert "## 플랜 B (Zero-Shared-SPOF 차선책)" in r_sum
assert "x = 1" in r_sum  # the pattern to use is the answer: it must not need a second call
assert "## 3티어 독립 검증 리포트" not in r_sum and any("3티어" in x for x in r_omit)  # already worked into the text
assert "## 미확인 / 출처 간 충돌 / 벤더 주장 분리" in r_sum
# sources and audit data are indexed, not printed
assert "## 1차 출처 URL" not in r_sum and any("1차 출처 URL" in x for x in r_omit)
assert "AUDIT_COUNTS" not in r_sum and any("검증 메타데이터" in x for x in r_omit)
assert "공식 상세" not in r_sum and "GitHub 이슈 상세" not in r_sum
assert len(r_omit) == 7

# 4. Reason-mode report summary extraction
reason_report = """REQUEST_ID: 20261205-222222

## 3줄 핵심 결론 (기준일: 2026-12-05)
- 설계안 C 채택 [추론]

## 1. 확보된 핵심 근거 (뼈=공식 제약 + 살=실전 선례)
- 공식 제약 원문

## 2. 채택 설계안·근본 메커니즘 및 핵심 로직/스니펫
```python
def solve(): pass
```

## 3. 기각된 대안·트레이드오프 매트릭스 및 Zero-Shared-SPOF 플랜 B
| 안 | 이유 |
|---|---|
| A | 손실 |

## 4. Red-Team 반례 공격·Round 2 반증 및 5분 Cheapest Kill-Test
- [ ] 반례 1 [실전/합의]

## 미확인 / 출처 간 충돌 / 벤더 주장 분리
- 정량 벤치마크 미확인

## 1차 출처 URL (공식 + 실전/커뮤니티)
- https://example.com/spec

## 검증 메타데이터
- AUDIT_COUNTS: R1_search=4, R1_read=5, R2_search=3, R2_read=4, blocked_replaced=0
- AUDIT_R2_VERIFIED: 데드락 반증 후 설계 수정
- AUDIT_UNVERIFIED_DROPPED: 없음
"""
rs_sum, rs_omit = w._extract_summary(reason_report)
assert "## 3줄 핵심 결론" in rs_sum
assert "## 미확인 / 출처 간 충돌 / 벤더 주장 분리" in rs_sum
assert "플랜 B" in rs_sum
assert "def solve" in rs_sum and "확보된 핵심 근거" not in rs_sum and len(rs_omit) == 3, rs_omit
assert w._lean("결론이다 (근거: E1, E3, E15 | 확신: 높음 | 뒤집힐 조건: 가격 인상)") == "결론이다 (확신: 높음 | 뒤집힐 조건: 가격 인상)"
assert not any(w._is_public_http_host(u) for u in ("http://127.0.0.1*/**", "https://*.example.com/x", "https://{host}/a"))
assert w._is_public_http_host("https://api.example.com/v1/items?$filter=active")
full_report = (
    "## 3줄 핵심 결론\n" + "가" * 2500
    + "\n\n## 채택안 및 구현 패턴\n" + "나" * 3300
    + "\n\n## 플랜 B\n" + "다" * 1100
    + "\n\n## Kill-Test 확인 방법\n" + "라" * 1000
    + "\n\n## 미확인 / 출처 간 충돌\n- 확인 필요 항목\n"
)
full_sum, _ = w._extract_summary(full_report)
assert "## 미확인 / 출처 간 충돌" in full_sum, full_sum[-200:]

# 5. Fallback when report has no standard headings
fallback, fb_omitted = w._extract_summary("plain text " * 300)
assert len(fallback) <= 2060 and "truncated" in fallback and fb_omitted == []

# 6. v2 Canary check tests (PASS, backticked AUDIT_COUNTS, WARN; standard never skips canary)
good_body = (
    "본문 " * 900
    + "\nhttps://a.example.com/1 https://b.example.com/2 https://c.example.com/3 https://d.example.com/4\n"
    + 'QUOTE:"exact five words from primary source"\n'
    + "`AUDIT_COUNTS`: R1_search=5, R1_read=8\n"
)
ok_c, msg_c = w._check_canary(good_body)
assert ok_c and msg_c.startswith("PASS(") and "quotes=1" in msg_c

ok_bad, msg_bad = w._check_canary("too short", depth="ultra")
assert (not ok_bad) and "short(" in msg_bad and "missing_AUDIT_COUNTS" in msg_bad

ok_std, msg_std = w._check_canary("short", depth="standard")
assert (not ok_std) and "short(" in msg_std

# 7. v2 Offline URL SSRF filter & HTTP status classification tests (zero network calls)
audit_offline = w._verify_urls_http(
    "ignore https://... and http://localhost:3000/test and http://127.0.0.1:8080/x "
    "and http://192.168.1.1/admin and http://10.0.0.5/secret and http://172.16.0.2/a "
    "and http://169.254.169.254/latest/meta-data/ and http://[::1]:8080/p "
    "and https://router.local/ui and http://svc.internal/health",
    max_urls=10,
)
assert audit_offline["checked"] == 0 and audit_offline["dead"] == []
assert w._is_public_http_host("https://github.com/openai/openai-python", resolve_dns=False) is True
assert w._is_public_http_host("http://192.168.0.1/status", resolve_dns=False) is False
assert w._is_public_http_host("http://169.254.169.254/latest/meta-data/", resolve_dns=False) is False
assert w._is_public_http_host("http://[::1]/", resolve_dns=False) is False
assert w._classify_http_error_code(404) == "dead"
assert w._classify_http_error_code(410) == "dead"
assert w._classify_http_error_code(500) == "restricted"
assert w._classify_http_error_code(502) == "restricted"
assert w._classify_http_error_code(503) == "restricted"
assert w._classify_http_error_code(403) == "restricted"
assert w._classify_http_error_code(429) == "restricted"

# 8. v2 Mode anchors & Pass 2 prompt builder
m_cnt, anchor_r = w._build_mode_anchor("research", "ultra", "2026-12-05")
assert m_cnt == 18 and "Soft-Deadline Circuit Breaker" in anchor_r and "Zero-Shared-SPOF" in anchor_r
m_std, anchor_std = w._build_mode_anchor("research", "standard", "2026-12-05")
assert m_std == 18 and "ultra" in anchor_std
p2_body = w._build_pass2_body(
    "20261205-111111-P2",
    "2026-12-05",
    "gmail_draft",
    "research",
    "테스트 질문",
    research_report,
    {"checked": 1, "ok": 0, "restricted": 0, "dead": [("https://example.com/dead", "404")]},
    "PASS(chars=3000, urls=4, quotes=1)",
)
assert "RESEARCH_DEPTH: ultra_pass2" in p2_body and "https://example.com/dead" in p2_body

# 9. Pass 2 settle-wait & single-retry dispatch tests (zero network calls)
sent_log, slept_log, poll_waits = [], [], []
ok, _, _, tries = w._dispatch_and_poll_pass2(
    {}, "20261218-111111-P2", "[AGY-RESEARCH] 20261218-111111-P2 | T", "body", pathlib.Path("p2.md"), 750,
    settle_sec=90, retry_after_sec=360,
    send_fn=lambda _c, s, _b: sent_log.append(s),
    poll_fn=lambda _id, _c, _p, w_sec, refresh=True: (poll_waits.append(w_sec) or (True, {}, "")),
    sleep_fn=lambda s: slept_log.append(s),
)
assert ok and tries == 1 and slept_log == [90] and poll_waits == [360] and len(sent_log) == 1

sent_log2, poll_waits2 = [], []
results = iter([(False, {}, ""), (True, {"timing": "ok"}, "")])
ok, meta, _, tries = w._dispatch_and_poll_pass2(
    {}, "20261218-111111-P2", "[AGY-RESEARCH] 20261218-111111-P2 | T", "body", pathlib.Path("p2.md"), 750,
    settle_sec=90, retry_after_sec=360,
    send_fn=lambda _c, s, _b: sent_log2.append(s),
    poll_fn=lambda _id, _c, _p, w_sec, refresh=True: (poll_waits2.append(w_sec) or next(results)),
    sleep_fn=lambda _s: None,
)
assert ok and tries == 2 and poll_waits2 == [360, 390] and sent_log2[1].endswith(" (retry)") and meta == {"timing": "ok"}

sent_log3 = []
ok, _, _, tries = w._dispatch_and_poll_pass2(
    {}, "20261218-111111-P2", "[AGY-RESEARCH] 20261218-111111-P2 | T", "body", pathlib.Path("p2.md"), 400,
    settle_sec=0, retry_after_sec=360,
    send_fn=lambda _c, s, _b: sent_log3.append(s),
    poll_fn=lambda _id, _c, _p, _w, refresh=True: (False, {}, ""),
    sleep_fn=lambda _s: None,
)
assert (not ok) and tries == 1 and len(sent_log3) == 1

# Dedicated Pass 2 monitor skips settle wait and overrides To address
sent_to4, slept4 = [], []
ok, _, _, tries = w._dispatch_and_poll_pass2(
    {"GMAIL_TRIGGER_TO": "u+agy@gmail.com", "GMAIL_TRIGGER_TO_P2": "u+agy-p2@gmail.com"},
    "20261218-222222-P2",
    "[AGY-RESEARCH] 20261218-222222-P2 | T",
    "body",
    pathlib.Path("p2.md"),
    840,
    settle_sec=90,
    retry_after_sec=360,
    send_fn=lambda c, _s, _b: sent_to4.append(c["GMAIL_TRIGGER_TO"]),
    poll_fn=lambda _id, _c, _p, _w, refresh=True: (True, {}, ""),
    sleep_fn=lambda s: slept4.append(s),
)
assert ok and tries == 1 and slept4 == [] and sent_to4 == ["u+agy-p2@gmail.com"]

# 10. v3: exact id match (a Pass 1 lookup must never return the Pass 2 draft)
assert w._is_report_for("20260101-000000", "[AGY-REPORT] 20260101-000000")
assert not w._is_report_for("20260101-000000", "[AGY-REPORT] 20260101-000000-P2", "REQUEST_ID: 20260101-000000-P2\n20260101-000000")
assert w._is_report_for("20260101-000000", "무제", "REQUEST_ID: 20260101-000000\n본문")

# 11. v3: lean text keeps claims and code, drops quotes and links
lean = w._lean('- 상한은 60건이다 (`https://a.dev/x`) `QUOTE:"at most sixty requests per minute"`\n```\ncurl https://a.dev/run\n```\n- [문서](https://a.dev/doc) 참고')
assert "상한은 60건이다" in lean and "[q]" in lean and "sixty" not in lean and "a.dev/x" not in lean
assert "curl https://a.dev/run" in lean and "- 문서 참고" in lean

# 12. v3: Pass 2 receives Pass 1 whole; when over budget, duplicated source quotes go first
long_p1 = "## 본문\n" + "가" * 20000 + '\n## 1차 출처 URL\n- https://a.dev | QUOTE:"one two three four five"\n## 검증 메타데이터\n꼬리'
assert w._fit_pass1(long_p1, 25000) == long_p1
tight = w._fit_pass1(long_p1, len(long_p1) - 10)
assert "꼬리" in tight and "QUOTE" not in tight and "https://a.dev" in tight
assert len(w._fit_pass1(long_p1, 5000)) <= 5000
assert "확인 안 된 수치" in w._weak_claims("- [미확인] 확인 안 된 수치라서 반드시 원문과 대조해야 하는 항목이다. 근거 링크를 찾지 못했다.")


# 13. v3: polling (fake clock, fake mailbox)
class FakeWatcher:
    def __init__(self, script):
        self.script, self.calls = script, 0

    def find(self, _id, search_text=False):
        if search_text:
            return "", ""
        item = self.script[min(self.calls, len(self.script) - 1)]
        self.calls += 1
        if isinstance(item, Exception):
            raise item
        return item, ""


import tempfile

tmp = pathlib.Path(tempfile.mkdtemp())


def poll(script, wait):
    now = [0.0]
    fw = FakeWatcher(script)
    out = w._poll_drafts(fw, "20260101-000000", tmp / "r.md", wait, clock=lambda: now[0], sleep_fn=lambda s: now.__setitem__(0, now[0] + s))
    return out, now[0]


done = "REQUEST_ID: 20260101-000000\n본문\nAUDIT_COUNTS: 1"
(ok, _, err), took = poll(["", "", done], 100)
assert ok and err == "" and took == 2 * w.POLL_INTERVAL_SECONDS
(ok, _, _), took = poll(["앞부분만", done], 100)  # half-written draft is not taken
assert ok and "AUDIT_COUNTS" in (tmp / "r.md").read_text(encoding="utf-8") and took == w.POLL_INTERVAL_SECONDS
(ok, _, _), took = poll(["메타데이터 없는 완성본"], 100)  # but a stable one is
assert ok and took >= w.DRAFT_SETTLE_SECONDS
(ok, _, err), _ = poll([OSError("net"), done], 100)  # network blip recovers
assert ok and err == ""
(ok, _, _), took = poll([""], 30)
assert not ok and took == 30

# 14. v3: Pass 1 is resent once when dropped, never on a mailbox error
for first, resends in ((( False, {}, ""), 1), ((False, {}, "IMAP 조회 오류"), 0), ((True, {}, ""), 0)):
    results, resent = [first, (True, {}, "")], []
    assert w._poll_with_resend("x", {}, tmp, 540, lambda: resent.append(1), poll_fn=lambda *_a, **_k: results.pop(0))[0]
    assert len(resent) == resends

# 15. v3: local search ranks fuller matches first, skips sources, respects the budget
(tmp / "a.md").write_text(
    "## 결론\n- 부활 가격은 29 로벅스가 적당하다는 결론이다\n- 부활 기능만 언급하는 문장으로 순위가 낮다\n## 1차 출처 URL\n- 부활 가격 29 로벅스 출처 줄은 제외\n", encoding="utf-8")
found, total = w._search_reports([tmp / "a.md"], "부활 가격", 2000)
assert total == 2 and "29 로벅스가 적당" in found[0] and "L2" in found[0]
assert w._search_reports([tmp / "a.md"], "없는단어", 2000) == ([], 0)
assert len(w._search_reports([tmp / "a.md"], "부활 가격", 60)[0]) == 1
# The report names the topic once; its facts sit under a heading with "1차 출처" in it, one of them only inside a quote
(tmp / "b.md").write_text(
    "## 결론\n공방 카메라 렌즈 수리는 맡길 만하다고 본다\n## 뼈: 공식·1차 출처 사실\n"
    '- [E1] https://a.dev/p QUOTE:"내부 세척 견적은 165,000원부터 시작합니다"\n## 1차 출처 URL (공식)\n- 세척 https://a.dev/p 목록에만 있는 줄',
    encoding="utf-8",
)
found, total = w._search_reports([tmp / "b.md"], "카메라 렌즈 세척", 2000)
assert any("165,000원" in f for f in found) and not any("목록에만" in f for f in found), found
assert w._search_reports([tmp / "b.md"], "세척 보조금 토익", 2000) == ([], 0)
# Parentheses belong to the address, not to the Markdown around it
for _t in ("{}", "({})", "[문서]({})", "`{}`", "{}."):
    assert w.URL_RE.findall(_t.format("https://a.org/wiki/Mercury_(planet)"))[0].rstrip(".") == "https://a.org/wiki/Mercury_(planet)", _t
assert w._lean("- 행성 [문서](https://a.org/wiki/Mercury_(planet)) 설명") == "- 행성 문서 설명"

# 16. Quote verification against page text (zero network calls)
_pad = "filler paragraph about unrelated configuration " * 60
_A = w._compact("Holds can last up to 30 days for new sellers. The API waits for retry-after and then retries once. " + _pad)
_B = w._compact("Regional prices will never be discounted by more than 70% of the default price. " + _pad)
_pg = {"https://a.dev/x": _A, "https://b.dev/y": _B, "https://wall.dev/z": w._compact("please verify you are human " * 100)}
_rep = "\n".join([
    '- 정상 `QUOTE:"Holds can last up to 30 days for new sellers."` (https://a.dev/x)',
    '- 숫자 변조 `QUOTE:"Holds can last up to 90 days for new sellers."` (https://a.dev/x)',
    '- 출처 오기 `QUOTE:"Regional prices will never be discounted by more than 70%"` (https://a.dev/x)',
    '- 봇 차단 `QUOTE:"Quarterly revenue increased across regions"` (https://wall.dev/z)',
    '- 문구 변형 `QUOTE:"The API retries once and waits for retry-after"` (https://a.dev/x)',
    "",
    '- 출처 없음 `QUOTE:"An entirely unsupported sentence without any link"`',
])
_q = w._audit_quotes(_rep, _pg)
assert (_q["total"], _q["ok"], _q["unchecked"]) == (6, 1, 1), _q
assert "90 days" in _q["missing"][0][0] and len(_q["missing"]) == 1
assert _q["moved"][0][1] == "https://b.dev/y" and len(_q["altered"]) == 1 and len(_q["unsourced"]) == 1
_m = w._annotate_quotes(_rep, _q)
assert w._annotate_quotes(_m, _q) == _m and len(_m.splitlines()) == len(_rep.splitlines())
_l = w._lean(_m)
assert _l.count("[q!]") == 1 and "[q!]" in _l.splitlines()[1] and "출처정정" not in _l and "인용변형" not in _l
_p2 = w._build_pass2_body("i-P2", "2026-12-23", "gmail_draft", "research", "q", _m, {"dead": [], "quotes": _q}, "PASS")
assert '[페이지에 없음] "Holds can last up to 90 days' in _p2 and "[URL 없음]" in _p2 and w.QUOTE_RULE in _p2

class _Resp:
    def __init__(self, body): self.headers, self._b = {"Content-Type": "text/html; charset=utf-8"}, body.encode("utf-8")
    def read1(self, n): out, self._b = self._b[:n], self._b[n:]; return out

assert w._read_page(_Resp("<script>window.PP={productName:'RECAPTCHA_CHALLENGE_PAGE_UI'}</script>" + "x " * 3000)) == ""
assert "holdscanlastupto30days" in w._read_page(_Resp("<p>Holds can <a href='#'>last</a> up&nbsp;to 30&#32;days</p>"))

# 17. Candidate-discovery rule reaches general questions only
_args = ("i-P2", "2026-12-23", "gmail_draft", "research", "q", "report", {"dead": []}, "PASS")
assert w.CANDIDATE_RULE in w._build_pass2_body(*_args, domain="general")
assert w.CANDIDATE_RULE not in w._build_pass2_body(*_args, domain="tech")
assert "3개 업종" in w.CANDIDATE_RULE and "[제외] 조건" in w.CANDIDATE_RULE and w.CANDIDATE_RULE.endswith("\n")

# 18. Pass 1 evidence missing from the final report is appended once, without dead links or failed quotes
_p1 = "\n".join([
    '- [E1] Kept fact about pricing tiers https://a.dev/x QUOTE:"alpha beta gamma delta epsilon"',
    '- [E2] Lost fact about refund limits https://b.dev/y QUOTE:"one two three four five six"',
    '- [E3] Dead page with an old limit https://dead.dev/z QUOTE:"seven eight nine ten eleven"',
    '- [E4] Failed quote on a live page https://c.dev/w QUOTE:"this was never written there" [인용불일치]',
])
_v = lambda t: {"dead": [("https://dead.dev/z", "404")], "quotes": None}
_c = w._carry_over(_p1, "## 결론\n본문 https://www.a.dev/x/", _v)
assert "[P1-E2]" in _c and "b.dev/y" in _c and "dead.dev" not in _c and "c.dev" not in _c and _c.count("a.dev") == 1
assert w._carry_over(_p1, _c, _v) == _c
_c = w._carry_over("- Two pages, one of them gone https://dead.dev/z https://e.dev/live", "본문", _v)
assert "e.dev/live" in _c and "dead.dev" not in _c
assert w._carry_over(_p1, _p1, _v) == _p1

# 19. Scope / target / reasoning audit
_good = """## 3줄 핵심 결론
1. 요금은 월 $20이고 한국에서도 결제할 수 있으므로 지금 가입하는 것이 가장 낫다 (근거: E1, E2 | 확신: 높음 | 뒤집힐 조건: 가격 인상)
## 조사 범위와 대상
| Q | 확인할 것 | 정확한 대상 | 근거 번호 | 상태 |
| --- | --- | --- | --- | --- |
| Q1 | 가격 | A Pro, 한국, 2026-12 | E1 | 답함 |
| Q2 | 환불 | A Pro, 한국, 2026-12 | E3 | 답함 |
## 뼈
- [E1] 월 $20 https://a.dev/p QUOTE:"The plan costs $20 per month"
- **[E2]** 한국 지원
  https://b.dev/k QUOTE:"Available in Korea and Japan today"
- [E3] 환불 https://c.dev/r https://d.dev/r https://github.com/o1/r https://github.com/o2/r
"""
_r = w._audit_rigor(_good)
assert (_r["owners"], _r["questions"], _r["open"], _r["traced"], _r["gaps"]) == (6, 2, 0, 1, []), _r
_has = lambda text, word: any(word in g for g in w._audit_rigor(text)["gaps"])
assert _has(_good.replace("E3 | 답함", "E3 | 못찾음"), "답을 다 찾지 못한 질문")
assert _has(_good.replace("근거: E1, E2", "근거: E1, E9"), "E9 정의 없음")
assert _has(_good.replace('per month"', 'per month" [인용불일치]'), "E1 인용 대조 실패")
assert _has(_good.replace("근거: E1, E2", "근거: E1"), "출처가 한 곳 이하")
assert _has(_good.replace("월 $20이고", "월 $35이고"), "$35")
assert _has(_good.split("(근거")[0] + "\n" + _good.split("\n", 2)[2], "근거 번호가 없는 결론")
assert not _has(_good.replace("지금 가입", "127.0.0.1에서 2026.01.15 이후 2회 지금 가입"), "수치")
assert w._audit_rigor("")["gaps"]
# A rate the reader can recompute from two sourced values is fine; a wrong one, or a figure the cited entry lacks, is not
_calc = _good.replace("월 $20이고", "대기가 120ms에서 2026년 90ms로 25% 줄었고").replace("환불 https", "대기 120ms, 이후 90ms, 요금 40% https")
assert _has(_calc, "가리킨 근거(E1, E2)에 없는 수치 25%") and not _has(_calc.replace("E1, E2 |", "E1, E3 |"), "수치")
assert _has(_calc.replace("25%", "35%"), "계산이 맞지 않는 수치 120ms에서 90ms로 … 35%")
assert _has(_calc.replace("25%", "40%"), "계산이 맞지 않는 수치")  # the same number elsewhere is no excuse
assert not _has(_good.replace("인상)", "인상)\n   이유: 두 운영 주체가 같은 값을 적었고 결제 안내도 한국을 포함하므로 지금 가입해도 된다"), "번호가 없는")
_old = w._audit_rigor(_good.replace("[E", "[X").replace("월 $20이고", "월 $35이고"))["gaps"]
assert sum("근거 번호" in g for g in _old) == 1 and any("$35" in g for g in _old), _old
_p2 = w._build_pass2_body("i-P2", "2026-12-23", "gmail_draft", "research", "q", _good.replace("E2 |", "E9 |"), {"dead": []}, "PASS")
assert w.RIGOR_RULE in _p2 and "E9 정의 없음" in _p2

print("OK")
