# ReAX 프론트엔드

행사 후속 관리 AX 화면. React + Vite + TypeScript. 지금은 **O-06 관심사·콘텐츠(H-06)** 화면이 구현되어 있습니다
(Figma: 행사 후속 관리 AX - 화면 설계, 노드 `20-1387`).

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

## 동작 원칙

- **담당자 확인이 필요한 항목은 항상 보입니다.** 표의 `확인 N` 칩, 상단 `알림` 건수, 드로어에서 조회합니다. 분석이 누락되면 안내 배너가 뜹니다.
- 이름·이메일은 화면에 표시하지 않습니다(참가자 ID 앞 8자리만).
- 답변 초안의 시작 문장은 화면에서 만든 **템플릿**입니다(발행 글 제목을 가리키고, 가격·기간 같은 사실은 쓰지 않음). 담당자가 고쳐서 등록하면 `본부장 승인 → 같은 질문의 메일 초안·확인 항목 갱신`으로 이어집니다.
- 영업팀장은 이 화면을 볼 수 없고(서버 403 안내) 분석 실행·수정 버튼이 비활성입니다.

## 아직 연결되지 않은 것

사이드바의 다른 메뉴, 검색, `+ 현장 메모`, 알림 상세는 디자인에 있으나 해당 화면·API가 준비되지 않아 비활성입니다(마우스를 올리면 "준비 중").

## 구조

```
src/
  api/        types.ts · client.ts(권한 헤더, 오류 처리) · endpoints.ts
  lib/        aggregate.ts  표·콘텐츠 매칭·질문 묶음 집계 (순수 함수, 테스트 있음)
  context/    RoleContext.tsx  임시 권한 전환
  components/ Shell.tsx  사이드바·상단바
  pages/InterestContent/  페이지 + 표·콘텐츠 매칭·미충족·답변 초안·근거 드로어
```
