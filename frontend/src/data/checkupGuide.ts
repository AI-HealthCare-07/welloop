// 검진 결과 조회·PDF 받기 안내 내용 (REQ-ASMT-010). 화면 틀은 components/guideSlides.tsx.
//
// ■ 내용 채우는 법 (시윤님 정리 → 이 파일만 고치면 화면에 반영돼요)
//   1) 실제 화면 캡처: src/assets/guide/ 폴더에 `<서비스 id>-<단계 번호>.png`로 넣어요.
//      예) nhis-web-1.png, nhis-app-3.png, myhealth-2.png (jpg·webp도 돼요). 코드는 안 고쳐도 자동으로 붙어요.
//      캡처에 이름·주민번호·검사값 같은 개인정보가 보이면 가리고 넣어요.
//   2) path: 그 단계에서 누를 메뉴 이름을 순서대로 적어요. 예) ["건강검진", "검진결과 조회"]
//      실제 화면에서 확인한 이름만 적어요. 모르면 비워 둬요 (화면에 "메뉴 이름 확인 중"으로 나와요).
//   3) tap: 캡처에서 누를 곳의 위치(가로·세로 %, 왼쪽 위가 0,0). 동그라미가 그 자리에 깜빡여요. 없으면 비워 둬요.
//   4) text: 50·60대가 읽기 쉬운 한 문장. 한 단계에 한 동작만.
//   5) 서비스 하나를 실제 화면으로 다 확인했으면 checkedOn에 확인한 날짜를 적어요. 비어 있으면 "실제 화면 확인 전" 표시가 나와요.
//      (REQ-ASMT-010: 안내 콘텐츠는 실제 서비스의 최신 메뉴·발급 절차를 확인한 뒤 작성)

export type GuideStep = {
  text: string;
  /** 누를 메뉴 이름 순서. 확인 전이면 비워 둔다 */
  path?: string[];
  /** 캡처 위에 누를 곳 표시 (가로 x%, 세로 y%) */
  tap?: { x: number; y: number };
};

export type GuideService = {
  id: string;
  name: string;
  /** 이 경로로 할 수 있는 것 (한 줄) */
  can: string;
  /** 캡처 틀 모양: 휴대폰 화면 / 컴퓨터 브라우저 화면 */
  device: "phone" | "browser";
  /** PDF로 받을 수 있는지 (나의건강기록은 조회만) */
  pdf: boolean;
  /** 실제 화면으로 확인한 날짜 (YYYY-MM-DD). 비어 있으면 "확인 전" */
  checkedOn?: string;
  steps: GuideStep[];
};

export const GUIDE_SERVICES: GuideService[] = [
  {
    id: "nhis-app",
    name: "건강보험25시 앱",
    can: "국민건강보험공단 앱 · 검진 결과 조회 · PDF 받기",
    device: "phone",
    pdf: true,
    steps: [
      { text: "건강보험25시 앱을 열고 간편인증 등으로 로그인해요." },
      { text: "건강검진 결과 조회 메뉴로 들어가요." },
      { text: "등록할 검진 회차를 골라요." },
      { text: "결과지를 PDF로 내려받아요." },
      { text: "WELLOOP으로 돌아와 '결과지 PDF 올리기'로 받은 파일을 올리거나, 결과지를 보며 '직접 입력하기'로 넣어요." },
    ],
  },
  {
    id: "nhis-web",
    name: "국민건강보험공단 누리집",
    can: "휴대폰·컴퓨터 브라우저 · 검진 결과 조회 · PDF 받기",
    device: "browser",
    pdf: true,
    steps: [
      { text: "브라우저에서 국민건강보험공단 누리집에 들어가 본인 인증으로 로그인해요." },
      { text: "건강검진 결과 조회 메뉴로 들어가요." },
      { text: "등록할 검진 회차를 골라요." },
      { text: "결과지를 PDF로 저장해요. 비밀번호가 걸려 있으면 보통 생년월일 6자리예요." },
      { text: "WELLOOP에서 '결과지 PDF 올리기'로 올리거나, 결과지를 보며 '직접 입력하기'로 넣어요." },
    ],
  },
  {
    id: "myhealth",
    name: "나의건강기록 앱",
    can: "보건복지부 앱 · 검진 결과 조회만 (PDF 받기 안 돼요)",
    device: "phone",
    pdf: false,
    steps: [
      { text: "나의건강기록 앱을 열고 로그인해요." },
      { text: "건강검진 이력에서 등록할 검진을 골라요." },
      { text: "LDL 콜레스테롤(mg/dL), 중성지방, 검사일을 확인해요." },
      { text: "WELLOOP에서 '직접 입력하기'로 확인한 값을 넣어요." },
    ],
  },
];
