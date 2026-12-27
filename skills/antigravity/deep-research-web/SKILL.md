---
name: deep-research-web
description: 작업 중 필요한 심층 리서치를 제미나이 웹에 위임하고 압축 요약만 회수해 AGY 토큰을 아끼는 스킬. 최신 공식 스펙과 GitHub/커뮤니티 실전 장애, 복합 버그 우회법, 아키텍처 비교(tech 도메인)나 사이트·서비스 레퍼런스, 시장·일상·비즈니스 조사(general 도메인)를 교차검증해야 할 때 사용한다. 원문 인용, 2-Pass 반증, 플랜 B, 404 링크 검수를 포함한다.
---

# Deep Research Web Handoff v3 (Antigravity)

## 1. 언제 쓰나
사용자가 직접 호출했거나, 여러 출처를 교차검증해야 하는 조사·설계 추론일 때.
- 최신 공식 API/SDK/릴리스 노트와 GitHub 이슈·실전 우회법을 합쳐 구현을 확정할 때
- 로컬에서 2회 이상 고쳐도 안 풀리는 복합 버그·환경 충돌
- 어떤 정보가 어느 사이트에 많은지, 어떤 서비스가 보통 어떻게 구성되는지 같은 레퍼런스·시장 조사

**쓰지 않는 경우:** 단순 문법, 로컬 코드 해석, 공식 원문 1~2줄이면 끝나는 질문. 정답이 모호한 초고난도 난제는 `deep-research-super`.

## 2. 옵션
- `--domain`: 지금 하는 작업이 아니라 **조사할 주제** 기준. 코드·OS·인프라·버그는 `tech`, 사이트·서비스·시장·정책·일상은 `general`.
- `--mode`: 사실·스펙·사례 수집은 `research`, 대안 비교·원인 추론·의사결정은 `reason`.
- `--depth`: `ultra`(권장, 조사 후 독립 반증, 약 6~8분) / `deep`(1회 고밀도, 약 3~4분) / `standard`(가벼운 확인).
- `--preview`(ultra 전용): 1차 결과를 약 3~4분에 먼저 받는다. 바로 이어서 할 작업이 있을 때만 쓴다.
- `--fresh`: 24시간 안에 같은 질문을 했어도 새로 조사한다. 기본은 저장된 보고서를 즉시 돌려준다(`CACHE: HIT`).

## 3. 발송 전에 저장된 조사 확인
비슷한 주제를 조사한 적이 있을 수 있으면 먼저 검색한다(1초 이내, 발송 없음).

```powershell
python "$env:USERPROFILE\.agy_research\web_research.py" search --query "핵심어 2~4개"
```

나온 내용으로 답이 되면 조사일을 밝히고 끝낸다. 가격·버전·정책처럼 바뀌는 사실이 오래됐거나 `NO_MATCH`면 새로 발송한다.

## 4. 발송 (도구 호출 1회)
질문은 1,500자 이내: ① 확정할 결정 1줄(tech는 OS·런타임·버전, general은 국가·서비스 범위·기간) ② 검증·반증할 쟁점 2~4개 ③ 제외할 일반론.
조사 대상은 정식 명칭·운영사·버전·국가로 못 박고, 헷갈리기 쉬운 비슷한 대상은 제외한다고 적는다. '비슷한 것 찾기'면 기준 사례가 왜 좋았는지와 꼭 맞아야 할 조건을 적는다.
**API 키, 비밀번호, 개인정보, 사내 기밀, 실제 도메인·이메일은 반드시 빼거나 일반화한다.**

`run_command` 한 번 (`WaitMsBeforeAsync: 500`, `NotificationTimeoutSeconds: 1050`). 스크래치가 없으면 `_handoff`를 쓴다:

```powershell
$dir = "<세션 scratch>"; New-Item -ItemType Directory -Force -Path $dir | Out-Null; $qf = Join-Path $dir "question.md"
[System.IO.File]::WriteAllText($qf, @'
<질문 본문>
'@, [System.Text.UTF8Encoding]::new($false))
python "$env:USERPROFILE\.agy_research\web_research.py" send --title "<짧은제목>" --body-file $qf --domain <tech|general> --mode <research|reason> --depth <ultra|deep> --wait 960 --approved
```

발송 주제와 옵션을 1줄로 알리고, 추가 도구 호출 없이 턴을 끝내고 완료 알림을 기다린다. 결과가 올 때까지 같은 주제를 `search_web`·`research` 서브에이전트·`ego-browser`로 중복 조사하거나 결론을 추측하지 않는다.

## 5. 출력별 대응
- `STATUS: READY`: 완료. 요약에 결론, 채택안이나 비교표, 플랜 B, 5분 확인 방법, 미확인이 다 들어 있으니 그것으로 답한다.
- 더 필요하면 특정 사실은 `search --id <ID> --query "핵심어"`로, `[잘림]`이 난 표·설계안의 나머지는 `SECTIONS` 번호로 **필요한 절만** 읽는다: `python "$env:USERPROFILE\.agy_research\web_research.py" fetch --id <ID> --section 7,8`. 원문 인용이나 URL이 필요할 때만 `PATH`의 해당 줄을 `read_file`로 읽는다. 보고서 전체를 읽지 않는다.
- `STATUS: PREVIEW_P2_PENDING`: 2차 검증 전 결과다. 사용자에게 그렇게 밝히고, `FINAL_HINT` 명령을 백그라운드로 돌려 최종본으로 갱신한다.
- `STATUS: PASS2_PENDING_FALLBACK_TO_PASS1`: 함께 나온 1차 결과로 진행하고, `PASS2_RESUME_HINT`로 최종본을 1회만 더 회수한다.
- `[BUSY]`·`[BLOCKED]`: 바로 재발송하지 않는다. 같은 주제면 `LAST_REQUEST_ID`를 `fetch`로 회수한다.
- 1차 요청이 유실되면 6분 뒤 자동으로 1회 재발송된다(`PASS1_RETRY_SENT`). 직접 다시 보내지 않는다.

## 6. 보고
`[q]`는 원문 인용이 보고서 파일에 있다는 표시다. 출처 등급(`[공식스펙]`/`[공식/1차]`, `[벤더주장]`/`[업체주장]`, `[실전·실사용/합의]`, `[…/개별사례]`, `[추론]`, `[미확인]`)과 `DEAD_404_URLS`·`CANARY: WARN`을 숨기지 말고 구분해 전한다.

`QUOTE_CHECK`는 엔진이 인용문을 출처 페이지 본문과 대조한 결과다. `missing`은 페이지에서 못 찾은 인용(요약의 `[q!]`, 파일의 `[인용불일치]`), `altered`는 문구가 원문과 다른 인용(`[인용변형]`), `moved`는 엔진이 올바른 URL을 붙인 인용(`[출처정정: URL]`), `unsourced`는 URL 없는 인용, `unchecked`는 봇 차단·PDF 등으로 대조하지 못한 인용이다. `[q!]` 주장은 근거로 쓰지 말고, 결론이 거기에 걸리면 원문을 직접 확인한다. `unchecked`를 검증된 것으로 말하지 않는다.

`RIGOR_CHECK`는 조사 범위(출처 수와 운영 주체 수), 대상 선정(하위 질문별 답함 여부), 추론(결론에 연결된 근거 번호)을 기계로 검사한 결과다. `GAPS`에 나온 결론과 수치는 확정된 사실처럼 쓰지 말고, 사용자에게 빈틈이라고 밝힌다. 중요한 빈틈이면 그 부분만 좁힌 후속 조사를 제안하고 승인을 받아 발송한다. 보고서 끝의 `Pass 1 보존 근거`는 최종본이 빠뜨린 1차 출처를 엔진이 되살린 목록이며, 본문과 어긋나면 본문이 우선한다.

`[UPDATE]` 줄이 나오면 새 버전이 나온 것이다. 답을 마친 뒤 함께 나온 명령과 같이 한 줄로 알리고, 사용자가 시킬 때만 실행한다.
