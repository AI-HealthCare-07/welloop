// 시연용 예시 결과지 (가짜 데이터 모드 전용). 결과지 인식(OCR) 연결 전에도 "올리면 이렇게 읽는다"를 보여 준다.
// - 그림은 실제 기관 양식을 흉내 내지 않은 가상 양식이고, 인물·수치도 모두 가상이다.
// - 읽는 칸(LDL·중성지방·허리둘레·혈압·검사일)만 강조하고 이름 칸은 가린다(필요한 값만 읽는다는 결과지 처리 동의 문구와 같게).
import type { CheckupDraft } from "../screens/Checkup";
import { useReveal } from "./motion";
import "./viz2.css";

export const SAMPLE_SHEET: Pick<CheckupDraft, "ldl" | "exam_date" | "tg_status" | "waist" | "sbp" | "dbp"> = {
  ldl: "148",
  exam_date: "2026-09-15",
  tg_status: "LT_400",
  waist: "82",
  sbp: "128",
  dbp: "82",
};

const ROWS: { label: string; value: string; read: boolean }[] = [
  { label: "허리둘레", value: "82 cm", read: true },
  { label: "혈압(수축기/이완기)", value: "128 / 82 mmHg", read: true },
  { label: "공복혈당", value: "94 mg/dL", read: false },
  { label: "총콜레스테롤", value: "226 mg/dL", read: false },
  { label: "HDL 콜레스테롤", value: "58 mg/dL", read: false },
  { label: "중성지방", value: "142 mg/dL", read: true },
  { label: "LDL 콜레스테롤", value: "148 mg/dL", read: true },
];

export function SampleSheet() {
  const on = useReveal([]);
  const top = 92, h = 26;
  return (
    <svg viewBox="0 0 320 300" className={`sample-sheet ${on ? "on" : ""}`} role="img"
      aria-label="가상 예시 결과지. LDL 콜레스테롤, 중성지방, 허리둘레, 혈압, 검사일 칸만 읽어요.">
      <rect x="6" y="6" width="308" height="288" rx="10" fill="var(--card)" stroke="var(--line)" />
      <text x="20" y="32" fontSize="14" fontWeight="700" fill="var(--ink)">건강검진 결과 (예시)</text>
      <text x="300" y="32" fontSize="10" textAnchor="end" fill="var(--muted)">가상 데이터</text>
      <text x="20" y="56" fontSize="11" fill="var(--muted)">성명</text>
      <rect x="60" y="45" width="70" height="15" rx="3" fill="var(--line)" />
      <text x="95" y="56" fontSize="9" textAnchor="middle" fill="var(--muted)">읽지 않음</text>
      <text x="150" y="56" fontSize="11" fill="var(--muted)">검진일</text>
      <rect className="read" x="190" y="44" width="100" height="17" rx="4" />
      <text x="240" y="56" fontSize="11" textAnchor="middle" fill="var(--ink)">2026-09-15</text>
      <line x1="20" y1="76" x2="300" y2="76" stroke="var(--line)" />
      {ROWS.map((r, i) => {
        const y = top + i * h;
        return (
          <g key={r.label} style={{ transitionDelay: `${i * 70}ms` }} className={r.read ? "row read-row" : "row"}>
            {r.read && <rect className="read" x="14" y={y - 13} width="292" height="20" rx="4" />}
            <text x="22" y={y + 1} fontSize="11" fill={r.read ? "var(--ink)" : "var(--muted)"}>{r.label}</text>
            <text x="296" y={y + 1} fontSize="11" textAnchor="end" fill={r.read ? "var(--ink)" : "var(--muted)"} fontWeight={r.read ? 700 : 400}>{r.value}</text>
          </g>
        );
      })}
      <text x="20" y="282" fontSize="10" fill="var(--muted)">강조한 칸만 읽고, 원본 그림은 저장하지 않아요.</text>
    </svg>
  );
}
