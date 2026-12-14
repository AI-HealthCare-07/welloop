// 검진 결과 조회·PDF 받기 안내 내용 (REQ-ASMT-010). 화면 틀은 components/guideSlides.tsx.
//
// ■ 내용 채우는 법 (시윤님 정리 → 이 파일만 고치면 화면에 반영돼요)
//   1) 실제 화면 캡처: src/assets/guide/ 폴더에 `<서비스 id>-<단계 번호>.png`로 넣어요.
//      예) nhis-web-1.png, nhis-app-3.png, myhealth-2.png (jpg·webp도 돼요). 코드는 안 고쳐도 자동으로 붙어요.
//      캡처에 이름·주민번호·검사값 같은 개인정보가 보이면 가리고 넣어요.
//   2) path: 그 단계에서 누를 메뉴 이름을 순서대로 적어요. 예) ["건강검진", "검진결과 조회"]
//      실제 화면에서 확인한 이름만 적어요. 모르면 비워 둬요 (화면에 "메뉴 이름 확인 중"으로 나와요).
//   3) tap: 캡처에서 누를 곳의 위치(가로·세로 %, 왼쪽 위가 0,0). 동그라미가 그 자리에 깜빡여요. 없으면 비워 둬요.
//      여러 곳을 표시하려면 marks를 써요(tap보다 우선). tools/welloop-guide-editor.html에서 드래그로 만들고 코드를 복사해요.
//   4) text: 50·60대가 읽기 쉬운 한 문장. 한 단계에 한 동작만.
//   5) 서비스 하나를 실제 화면으로 다 확인했으면 checkedOn에 확인한 날짜를 적어요. 비어 있으면 "실제 화면 확인 전" 표시가 나와요.
//      (REQ-ASMT-010: 안내 콘텐츠는 실제 서비스의 최신 메뉴·발급 절차를 확인한 뒤 작성)

/** 캡처 위 강조 표시 하나. 모두 그림 자체 영역 기준 %라 해상도·비율이 달라도 같은 자리를 가리킨다 */
export type GuideMark = {
  /** 모양. 생략하면 사각형 */
  shape?: "rect" | "circle";
  /** 왼쪽 위 모서리 (가로 x%, 세로 y%) */
  x: number;
  y: number;
  /** 크기 (그림 너비 대비 w%, 높이 대비 h%) */
  w: number;
  h: number;
};

export type GuideStep = {
  text: string;
  /** 누를 메뉴 이름 순서. 확인 전이면 비워 둔다 */
  path?: string[];
  /** 캡처 위에 누를 곳 표시 (가로 x%, 세로 y%). marks가 있으면 쓰지 않는다 */
  tap?: { x: number; y: number };
  /** 여러 곳 강조 표시. 배열 순서가 번호 순서 */
  marks?: GuideMark[];
  /** 번호 표시 여부. 생략하면 marks가 2개 이상일 때만 번호를 붙인다 */
  numbered?: boolean;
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
  /** 안내 아래에 "결과지에서 볼 칸"을 접힌 상태로 보여 줄지 (PDF 없이 값을 보고 직접 적는 경로만) */
  sheetHint?: boolean;
  steps: GuideStep[];
};

export const GUIDE_SERVICES: GuideService[] = [
  {
    id: "nhis-web",
    name: "국민건강보험 홈페이지",
    can: "휴대폰·컴퓨터 브라우저 · 검진 결과 조회 · PDF 받기",
    device: "browser",
    pdf: true,
    // 캡처: nhis-web-1.png ~ nhis-web-8.png (tools/welloop-guide-editor.html로 표시)
    steps: [
      {
        text: "로그인 진행",
        path: ["홈페이지 첫 화면", "로그인"],
        marks: [
          { shape: "rect", x: 26.7, y: 53.3, w: 26.4, h: 6.9 },
          { shape: "rect", x: 69.2, y: 6.6, w: 15.3, h: 4.9 },
        ],
        numbered: false,
      },
      {
        text: "간편 인증 로그인시 간편하게 로그인 가능",
        path: ["로그인"],
        marks: [
          { shape: "rect", x: 32.8, y: 47.8, w: 15.6, h: 7.4 },
          { shape: "rect", x: 33.1, y: 71.5, w: 19.1, h: 6.4 },
        ],
        numbered: false,
      },
      {
        text: "건강검진 결과조회 클릭",
        path: ["건강모아", "건강검진 결과조회"],
        marks: [
          { shape: "rect", x: 14.8, y: 15, w: 8.1, h: 9 },
          { shape: "rect", x: 78, y: 40.5, w: 12.4, h: 8.4 },
        ],
        numbered: false,
      },
      {
        text: "보안문자 입력 후 확인 클릭",
        path: ["보안문자 입력", "확인"],
        marks: [
          { shape: "rect", x: 28, y: 65.3, w: 65.1, h: 34.6 },
        ],
      },
      {
        text: "검진결과 클릭",
        path: ["검진결과 목록", "검진결과"],
        marks: [
          { shape: "rect", x: 74, y: 80.8, w: 8.4, h: 7.8 },
        ],
      },
      {
        text: "저장 아이콘 클릭하면 건강검진 결과 pdf 다운",
        path: ["다운(저장) 아이콘"],
        marks: [
          { shape: "rect", x: 51.9, y: 15.7, w: 4.8, h: 6.4 },
        ],
      },
      {
        text: "다운 받은 검진결과 pdf 올리기",
        path: ["검진결과 넣기", "결과지 pdf 올리기"],
        marks: [
          { shape: "rect", x: 16.4, y: 53.3, w: 70.1, h: 25.1 },
        ],
      },
      {
        text: "내 컴퓨터의 다운로드에서 검진결과 pdf 열기",
        path: ["내컴퓨터", "다운로드", "검진결과 pdf"],
        marks: [
          { shape: "rect", x: 20.1, y: 46.8, w: 25.1, h: 5.7 },
          { shape: "rect", x: 82.4, y: 74.7, w: 10.8, h: 6.8 },
        ],
        numbered: false,
      },
    ],
  },
  {
    id: "nhis-app",
    name: "건강보험25시 앱",
    can: "국민건강보험공단 앱 · 검진 결과 조회 · PDF 받기",
    device: "phone",
    pdf: true,
    // 캡처: nhis-app-1.png ~ nhis-app-6.png (5는 홈페이지 7번과 같은 WELLOOP 화면) (앱은 화면 캡처가 막혀 있어 사진을 보고 다시 그린 그림, tools/welloop-guide-editor.html로 표시)
    steps: [
      {
        text: "건강검진 결과조회 클릭",
        path: ["앱 첫 화면", "건강검진 결과조회"],
        marks: [
          { shape: "rect", x: 1.2, y: 66.5, w: 96, h: 7.9 },
        ],
      },
      {
        text: "결과서 발급 클릭",
        path: ["일반건강검진", "결과서 발급"],
        marks: [
          { shape: "rect", x: 64.2, y: 43.6, w: 29.7, h: 7.5 },
          { shape: "rect", x: 0.8, y: 24, w: 96.3, h: 29.7 },
        ],
        numbered: false,
      },
      {
        text: "저장(다운로드) 아이콘에서 pdf 다운 클릭",
        path: ["저장 아이콘", "pdf 다운"],
        marks: [
          { shape: "rect", x: 45.8, y: 9.8, w: 20.4, h: 7.3 },
        ],
      },
      {
        text: "확인 클릭 (pdf 파일 비밀번호: 생년월일 6자리)",
        path: ["확인"],
        marks: [
          { shape: "rect", x: 10.6, y: 45.6, w: 80, h: 13.9 },
        ],
      },
      {
        text: "WELLOOP으로 돌아와 결과지 PDF 올리기 클릭",
        path: ["WELLOOP 검진 결과 넣기", "결과지 PDF 올리기"],
        marks: [
          { shape: "rect", x: 16.4, y: 53.3, w: 70.1, h: 25.1 },
        ],
      },
      {
        text: "'다운로드' 또는 '최근 파일'에서 검진결과 pdf 선택 후 완료 클릭",
        path: ["검진결과서 pdf", "완료"],
        marks: [
          { shape: "rect", x: 1.1, y: 29.4, w: 98.6, h: 14.5 },
          { shape: "rect", x: 50.4, y: 89.1, w: 23.7, h: 8.3 },
        ],
      },
    ],
  },
  {
    id: "myhealth-app",
    name: "나의건강기록 앱",
    can: "보건복지부 앱 · 검진 결과 조회만 (PDF 받기 안 돼요)",
    device: "phone",
    pdf: false,
    sheetHint: true,
    // 캡처: myhealth-app-1.png ~ myhealth-app-2.png (앱은 화면 캡처가 막혀 있어 사진을 보고 다시 그린 그림, tools/welloop-guide-editor.html로 표시)
    steps: [
      {
        text: "검진 이력 클릭",
        path: ["앱 첫 화면", "검진 이력"],
        marks: [
          { shape: "rect", x: 49.5, y: 44.1, w: 48.4, h: 11 },
        ],
      },
      {
        text: "일반 건강 검진의 검진결과 더보기 클릭",
        path: ["일반건강검진", "검진결과 더보기"],
        marks: [
          { shape: "rect", x: 5.6, y: 22.1, w: 27.1, h: 6.2 },
          { shape: "rect", x: 57.4, y: 38.1, w: 39.6, h: 7.3 },
        ],
      },
    ],
  },
];
