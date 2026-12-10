// 공통 응급 증상 상시 안내 (12/10 증상 확인 구조 변경, SR-035).
// 응급 증상은 혈압을 잴 때만 생기지 않으므로 혈압 입력 문진에서 떼어 첫 화면에 늘 둔다.
// 판정·저장·챌린지 제한은 하지 않는 순수 안내 카드다(보는 것만으로 상태가 바뀌지 않게 /emergency 화면으로 보내지 않는다).
// 2026-12-10 인터페이스 개선 2단계: 증상을 아이콘 타일로 보여 준다. 문구는 그대로다.
import { ICONS, type IconKey } from "./vizIcons";
import "./viz2.css";

export const COMMON_EMERGENCY_SYMPTOMS = [
  "갑작스러운 흉통",
  "심한 호흡곤란",
  "갑작스러운 한쪽 얼굴 또는 한쪽 팔다리의 마비나 근력 저하",
  "갑작스러운 언어장애",
  "갑작스러운 시야 이상",
  "실신",
  "급격한 의식 변화",
];

const EMERGENCY_ICON: IconKey[] = ["chest", "breath", "face", "speech", "eye", "faint", "mind"];

export function EmergencyInfoCard() {
  return (
    <details className="card">
      <summary style={{ cursor: "pointer", fontWeight: 700 }}>
        🚑 이런 증상이 있으면 바로 119에 연락하세요
        <span className="em-peek" aria-hidden="true">{EMERGENCY_ICON.map((k) => <span key={k}>{ICONS[k]}</span>)}</span>
      </summary>
      <ul className="em-grid" aria-label="응급 의심 증상">
        {COMMON_EMERGENCY_SYMPTOMS.map((s, i) => (
          <li key={s} className={i === 2 ? "wide" : ""}><span className="em-ico">{ICONS[EMERGENCY_ICON[i]]}</span><span>{s}</span></li>
        ))}
      </ul>
      <a className="primary call" href="tel:119" style={{ display: "block", textAlign: "center" }}>119 전화하기</a>
      <p className="sub" style={{ margin: "8px 0 0" }}>전화 버튼이 동작하지 않으면 휴대폰에서 직접 119를 눌러 주세요. 이 앱은 응급 진단을 하지 않아요.</p>
    </details>
  );
}
