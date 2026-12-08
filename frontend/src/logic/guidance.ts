// 실제 서비스 화면의 건강관리 안내. 모델 예측 확률·등급·점수는 절대 만들지 않는다
// (REQ-PRED-006 실제 서비스 비활성화, SR-012). 분기 판정은 백엔드가 하고,
// 여기서는 연결 전까지 화면 확인용으로 같은 규칙을 흉내 낸다.
import type { Assessment, GuidanceItem } from "../types";
import { bpLevel } from "./challenges";

export function stageUndetermined(a: Assessment): boolean {
  return a.menstrual_confounder !== "NONE" || a.last_period === "NONE_OR_UNKNOWN" || a.cycle_change === "UNKNOWN";
}

export function buildGuidance(a: Assessment): GuidanceItem[] {
  const items: GuidanceItem[] = [];
  const c = a.checkup;

  if (!a.consent_health_data) {
    items.push({ icon: "info", text: "건강정보에 동의하지 않아 초기 평가·건강 기록·맞춤 안내를 쓸 수 없어요. 설정 › 동의 관리에서 동의할 수 있어요." });
    return items;
  }
  // 검진 혈압은 과거 값이라 응급으로 보지 않고 다시 재 보도록만 안내한다 (SR-035)
  const level = bpLevel(c?.sbp);
  if (level === "HIGH") {
    items.push({ icon: "warn", text: "검진 혈압이 매우 높게 적혀 있어요. 지금 다시 재 보고, 계속 높으면 가능한 한 빨리 의료진에게 연락하세요." });
  } else if (level === "LOW") {
    items.push({ icon: "warn", text: "검진 혈압이 낮게 적혀 있어요. 지금 다시 재 보고, 어지러움 같은 증상이 계속되면 진료를 받아 보세요." });
  }
  if (a.lipid_med === "YES") {
    items.push({ icon: "info", text: "콜레스테롤 약을 드시고 있어 약 복용은 의료진 안내를 따라 주세요. 생활습관 챌린지는 함께 할 수 있어요." });
  }
  if (!c || c.ldl == null) {
    items.push({ icon: "info", text: "검사 결과가 없어도 생활습관 챌린지와 기록을 쓸 수 있어요. 정기 건강검진을 받으면 결과를 등록할 수 있어요." });
  } else {
    items.push({ icon: "check", text: "검사 결과를 기록했어요. 해석은 의료진과 상의해 주세요." });
    // LDL-C 안내 문구 (챌린지 설계서 v0.3 4.2). 분류 이름(경계·높음)은 판정처럼 보여주지 않는다.
    if (c.ldl >= 190) items.push({ icon: "warn", text: "가까운 시일 안에 진료를 받아 보세요." });
    else if (c.ldl >= 160) items.push({ icon: "warn", text: "검사 결과는 의료진과 상의해 보세요." });
    if (c.tg_status === "GE_400") items.push({ icon: "info", text: "중성지방이 400 이상이라 의료진 상담을 먼저 권해요." });
  }
  if (stageUndetermined(a)) {
    items.push({ icon: "info", text: "폐경 단계를 알기 어려워 단계별 안내는 하지 않아요." });
  }
  return items;
}
