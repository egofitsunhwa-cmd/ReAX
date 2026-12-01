# ReAx 화면

Next.js, TypeScript, Tailwind CSS로 만든 화면입니다. Node.js 22 이상이 필요합니다. 화면은 Figma "행사 후속 관리 AX - 화면 설계"를 따릅니다.

## 실행

백엔드 API를 먼저 실행합니다([API 명세서](../docs/api/README.md#시작하기)). 그다음 이 폴더에서 실행합니다.

```bash
npm install
npm run dev
```

http://localhost:3000 에서 확인합니다. 백엔드 주소가 `http://127.0.0.1:8000`이 아니면 `.env.example`을 참고해 `.env.local`에 `REAX_API_URL`을 설정합니다. 글꼴(Noto Sans KR)은 처음 실행할 때 Google Fonts에서 받아옵니다.

## 구성

| 경로 | Figma 화면 | 사용 API |
|---|---|---|
| `/events` (`/`에서 이동) | H-02 행사 관리 | `GET /api/events` |

API에 없는 값(후속 단계, 행사 방식, 워크플로 진행 상태)은 `—` 또는 중립 색으로 표시합니다. 알림 수와 사용자 정보는 디자인의 고정 문구입니다. `엑셀 내보내기`, `+ 행사 등록`, `상태 전체`, `2026 하반기`, 상단 검색·알림·현장 메모와 다른 메뉴는 아직 동작하지 않습니다.

API는 서버 컴포넌트(`src/lib/api.ts`)에서만 호출하므로 브라우저는 백엔드에 직접 접속하지 않습니다. 로그인과 역할 검사가 없는 로컬 개발용입니다.

## 점검

```bash
npm run lint
npm run build
```
