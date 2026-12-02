# ReAX 프론트엔드

행사 후속 관리 AX 화면. React + Vite + TypeScript. 구현된 화면 (Figma: 행사 후속 관리 AX - 화면 설계)

| 화면 | Figma 노드 | 주소 |
|---|---|---|
| O-06 관심사·콘텐츠 | `20-1387` | `#/interests` |
| O-07 메일 초안 | `20-1607` | `#/drafts` |

## 실행

```bash
# 1) 백엔드 (feature/ai-engine 또는 develop 의 API) 를 8001 포트로 실행
#    cd backend && DATABASE_URL=... uvicorn app.main:app --port 8001
# 2) 프론트
cd frontend
npm install
npm run dev            # http://localhost:5173  (/api 는 백엔드로 프록시)
```

- 백엔드 주소를 바꾸려면 `VITE_API_TARGET` (`frontend/.env.example` 참고). 기본값은 `http://127.0.0.1:8001`.
- 개발 서버가 `/api` 를 프록시하므로 CORS 설정이 필요 없습니다. 배포할 때는 같은 도메인으로 서빙하거나 백엔드에 CORS 를 설정해야 합니다.
- 우측 상단 **권한 전환**(본부장 / 운영 매니저 / 영업팀장)은 로그인(feature/security)이 붙기 전의 임시 장치입니다. 서버가 `X-Role` 헤더로 권한을 검증합니다. 로그인이 붙으면 `src/api/client.ts` 의 헤더 생성 부분만 바꾸면 됩니다.

## 검사

```bash
npm run typecheck   # 타입 검사
npm test            # 집계 로직 + 화면(API 모의) 테스트
npm run build       # 타입 검사 + 프로덕션 빌드
```

## 화면과 API

| 화면 영역 | 데이터 | API |
|---|---|---|
| 행사 선택 · 참석자 수 | 행사명, 참석 수 | `GET /api/events/{id}`, `GET /api/events/{id}/attendees` |
| 관심사 추출 결과 (표) | 관심사별 대상·주요 근거·판단·확인 필요 수 | `GET /api/interests` |
| 콘텐츠 매칭 | 관심사별 발행 글, 추천 순위, 발송일 이후 글은 제외 | `GET /api/content/articles?include_needs_check=true` + 위 관심사 추천 결과 |
| 미충족 관심사 | 답하는 글이 없는 질문 | `GET /api/interests/unmet` |
| 질문 답변 초안 | 같은 질문 묶음, 승인된 답변 재사용, 답변 등록·승인 | `GET /api/answers`, `POST /api/answers`, `POST /api/answers/{id}/approve` |
| 근거 보기 (드로어) | 판단 근거 원문, 누적 근거, 관심사 수정(FR-043) | `GET /api/interest-profiles/{pid}`, `PATCH /api/interests/{pid}/{event}` |
| 분석 다시 실행 | 행사 단위 재분석 | `POST /api/interests/run`, `POST /api/interest-profiles/run` |
| 분석 필요 안내 | 분석이 누락된 참가자 | `GET /api/interest-profiles/pending` |

API 명세: `docs/api/b-part-api.md` (feature/ai-engine).

### 메일 초안 (O-07)

| 화면 영역 | 데이터 | API |
|---|---|---|
| 탭 · 행사/회차 선택 | 감사 메일 / 맞춤 연락 / 정기 콘텐츠 건수 | `GET /api/drafts?kind&event_id`, `GET /api/thank-you/monitor` |
| 대상 목록 | 발송·개별·제한·누락·보냄(가상)·제외, 신청자 전체 | `GET /api/interests`, `GET /api/events/{id}`, `GET /api/events/{id}/attendees` |
| 초안 편집 | 발신자·받는 사람(이메일 가림)·제목·본문(토큰 상태), 수정 저장 | `GET /api/drafts/{id}/preview`, `PATCH /api/drafts/{id}` |
| 재생성 · 미리보기 · 승인 | 재생성(이력 보존), 이름이 결합된 미리보기, 본부장 한 통씩 승인 | `POST /api/drafts/{id}/regenerate`, `GET .../preview`, `POST .../approve` |
| 정책 검사 | 문체·호칭·연락 목적·서비스명·과장 표현·고객사 정보·수신 동의 | 초안의 `policy` (수정 저장 시 서버가 다시 검사) |
| AI 판단 근거 | 질문 인용·관심사·추천 글·개인화 항목 | `GET /api/interests/{pid}/{event}` + 초안·미리보기 |
| 감사 메일 운영 (감사 메일 탭) | 상태·발송 예정·승인 수·누락/지연, **강사 발표 자료 동의**, 문안 일괄 승인, 가상 발송 | `GET /api/thank-you/monitor`, `PUT .../materials-approval`, `POST .../approve`, `POST .../virtual-send` |

- **일괄 선택**(감사 메일 탭): 목록의 체크박스로 고른 초안만 `선택 승인`·`선택 가상 발송`을 합니다(`draft_ids`). 대표·임원은 일괄에서도 한 통씩 확인이 남고, 보낸 초안은 고를 수 없습니다.
- **예약 자동 발송**: 본부장이 행사별로 켭니다. 서버가 정기적으로 점검해 **승인된 초안 중 예정 시각이 지난 것**만 가상 발송하며, 승인은 하지 않습니다(`지금 점검`으로 즉시 실행 가능). 이 두 기능은 백엔드의 `thank-you` 일괄·자동 발송 API가 있어야 하고, 없으면 화면이 막아 둡니다.
- 승인은 **본부장만** 합니다. 운영 매니저에게는 "승인 요청"이 비활성으로 보입니다(승인 큐·위임은 C 담당, 메일 정책 v1.0 §6).
- "보냄(가상)"은 실제 발송이 아니라 발송 처리 기록입니다. 승인되지 않은 초안은 기한이 지나도 나가지 않고 `승인 지연`으로 표시됩니다.
- 목록은 담당자가 봐야 할 것(누락·제한·개별)을 앞에 두고, `확인 필요` 필터와 상단 `알림` 건수로 모아 봅니다.
- 이메일은 `a***@도메인`으로 가립니다. 본문의 `{{호칭}}`·`{{발신자}}`는 미리보기에서만 실제 이름으로 바뀝니다.

## 동작 원칙

- **담당자 확인이 필요한 항목은 항상 보입니다.** 표의 `확인 N` 칩, 상단 `알림` 건수, 드로어에서 조회합니다. 분석이 누락되면 안내 배너가 뜹니다.
- 이름·이메일은 화면에 표시하지 않습니다(참가자 ID 앞 8자리만).
- 답변 초안의 시작 문장은 화면에서 만든 **템플릿**입니다(발행 글 제목을 가리키고, 가격·기간 같은 사실은 쓰지 않음). 담당자가 고쳐서 등록하면 `본부장 승인 → 같은 질문의 메일 초안·확인 항목 갱신`으로 이어집니다.
- 영업팀장은 이 화면을 볼 수 없고(서버 403 안내) 분석 실행·수정 버튼이 비활성입니다.

## 아직 연결되지 않은 것

사이드바의 다른 메뉴(승인 큐·발송 일정 등), 검색, `+ 현장 메모`는 디자인에 있으나 해당 화면·API가 준비되지 않아 비활성입니다(마우스를 올리면 "준비 중").

## 구조

```
src/
  api/        types.ts · client.ts(권한 헤더, 오류 처리) · endpoints.ts
  lib/        aggregate.ts  표·콘텐츠 매칭·질문 묶음 집계 (순수 함수, 테스트 있음)
  context/    RoleContext.tsx  임시 권한 전환
  components/ Shell.tsx  사이드바·상단바
  pages/InterestContent/  페이지 + 표·콘텐츠 매칭·미충족·답변 초안·근거 드로어
```
