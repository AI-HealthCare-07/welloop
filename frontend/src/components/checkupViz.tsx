// 검진 결과 입력 시각화 (2026-12-10 인터페이스 개선 2단계, REQ-ASMT-010·IN-032).
// - ResultSheetHint: 결과지에서 볼 다섯 칸(LDL·중성지방·허리둘레·혈압·검사일)을 이름 없는 가상 양식에 표시한다. 그림 속 숫자는 없다.
import { useReveal } from "./motion";
import "./viz2.css";

/** 결과지에서 볼 칸: 이름 없는 가상 양식에 읽는 칸 5개만 강조하고, 무엇을 보면 되는지 칸 오른쪽에 적는다 (값은 없음). */
const HINT_ROWS: { label: string; look?: string }[] = [
  { label: "검진일", look: "검사일 (날짜)" },
  { label: "허리둘레", look: "cm" },
  { label: "혈압", look: "위/아래 두 숫자" },
  { label: "공복혈당" },
  { label: "총콜레스테롤" },
  { label: "중성지방", look: "400 미만인지" },
  { label: "LDL 콜레스테롤", look: "mg/dL 숫자" },
];

export function ResultSheetHint() {
  const on = useReveal([]);
  const top = 50, h = 24;
  return (
    <svg viewBox="0 0 320 236" className={`sample-sheet hint ${on ? "on" : ""}`} role="img"
      aria-label="결과지에서 볼 칸: 검사일, 허리둘레, 혈압 두 숫자, 중성지방 400 미만인지, LDL 콜레스테롤 숫자. 이름 칸은 보지 않아요.">
      <rect x="6" y="6" width="308" height="224" rx="10" fill="var(--card)" stroke="var(--line)" />
      <text x="20" y="30" fontSize="11" fill="var(--muted)">성명</text>
      <rect x="56" y="19" width="64" height="15" rx="3" fill="var(--line)" />
      <text x="88" y="30" fontSize="9" textAnchor="middle" fill="var(--muted)">안 봐도 돼요</text>
      {HINT_ROWS.map((r, i) => {
        const y = top + i * h;
        return (
          <g key={r.label} style={{ transitionDelay: `${i * 70}ms` }} className="row">
            {r.look && <rect className="read" x="14" y={y - 13} width="292" height="20" rx="4" />}
            <text x="22" y={y + 1} fontSize="11.5" fill={r.look ? "var(--ink)" : "var(--muted)"} fontWeight={r.look ? 700 : 400}>{r.label}</text>
            {r.look
              ? <text x="296" y={y + 1} fontSize="11" textAnchor="end" fill="var(--accent)">{r.look}</text>
              : <rect x="236" y={y - 6} width="60" height="6" rx="3" fill="var(--line)" />}
          </g>
        );
      })}
      <text x="20" y="220" fontSize="10" fill="var(--muted)">칸 이름은 기관마다 조금 달라요. 강조한 다섯 칸만 보면 돼요.</text>
    </svg>
  );
}

/** 검진 입력 첫 화면 맨 위: 읽는 것과 안 읽는 것 (결과지 처리 동의 문구와 같은 범위, REQ-ASMT-008) */
