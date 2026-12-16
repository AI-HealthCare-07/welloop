// 공통 건강관리 안내 (REQ-PRED-003·004, SR-014, SR-035). 모든 분기(A/B/C)에 같이 보여 준다.
// 연구용 예측 확률과 SHAP은 여기서 만들지 않고 결과 카드(Today.tsx, logic/judgeUser.ts)가 따로 보여 준다
// (현재 프로젝트는 B 분기에 표시, 실제 출시 때 PREDICTION_ENABLED=false로 끈다 — SR-040).
// 확률을 등급·점수로 바꾸지 않는다(SR-012). 분기 판정은 백엔드가 하고, 여기서는 연결 전까지 같은 규칙을 흉내 낸다.
import type { Assessment, GuidanceItem, Sex } from "../types";
import { bpBand } from "./challenges";
import { todayKey } from "./dates";
import { isExpired, stageFromAnswers } from "./judgeUser";

/** Q0~Q2로 폐경 단계를 정할 수 없는지 (Q2는 Q1=3개월 미만일 때만 본다) */
export function stageUndetermined(a: Assessment): boolean {
  return stageFromAnswers(a) === "unknown";
}

export function buildGuidance(a: Assessment, sex?: Sex): GuidanceItem[] {
  const items: GuidanceItem[] = [];
  const c = a.checkup;

  if (!a.consent_health_data) {
    items.push({ icon: "info", text: "건강정보에 동의하지 않아 초기 평가·건강 기록·맞춤 추천·내 건강을 쓸 수 없어요. 설정 › 동의 관리에서 동의할 수 있어요." });
    return items;
  }
  // 검진 혈압은 지난 값이라 그 수치만으로 응급 판정·챌린지 제한을 하지 않는다. 일반 범위 밖이면 지금 다시 재 보도록,
  // 필요하면 상담하도록만 안내하고, 다시 잰 가정혈압에 SR-035 구간별 대응을 적용한다 (요구사항 담당 확인 2026-12-10).
  // 수축기·이완기를 함께 봐서 이완기만 높거나 낮은 경우와 고·저 동시 충족(#179)도 놓치지 않는다 (#185 리뷰).
  const band = bpBand(c?.sbp, c?.dbp);
  if (band === "EXTREME_HIGH" || band === "MIXED_EXTREME_HIGH" || band === "VERY_HIGH" || band === "HIGH" || band === "ELEVATED") {
    items.push({ icon: "warn", text: "검진 혈압이 높게 적혀 있어요. 지금 혈압을 다시 재서 기록해 보고, 필요하면 진료 상담을 받아 보세요." });
  } else if (band === "MIXED") {
    items.push({ icon: "warn", text: "검진 혈압이 위는 높고 아래는 낮게(또는 반대로) 적혀 있어요. 지금 혈압을 다시 재서 기록해 보고, 필요하면 진료 상담을 받아 보세요." });
  } else if (band === "LOW" || band === "EXTREME_LOW") {
    items.push({ icon: "warn", text: "검진 혈압이 낮게 적혀 있어요. 지금 혈압을 다시 재서 기록해 보고, 필요하면 진료 상담을 받아 보세요." });
  }
  if (a.high_ldl_dx === "YES") {
    items.push({ icon: "info", text: "고LDL콜레스테롤혈증 진단을 받으셨다면 관리 방법은 의료진 안내를 따라 주세요. 생활습관 챌린지는 함께 할 수 있어요." });
  }
  if (a.lipid_med === "YES") {
    items.push({ icon: "info", text: "콜레스테롤 약을 드시고 있어 약 복용은 의료진 안내를 따라 주세요. 생활습관 챌린지는 함께 할 수 있어요." });
  }
  if (!c || c.ldl == null) {
    items.push({ icon: "info", text: "검사 결과가 없어도 생활습관 챌린지와 기록을 쓸 수 있어요. 정기 건강검진을 받으면 결과를 등록할 수 있어요.", kind: "no_checkup" });
  } else {
    const expired = !!c.exam_date && c.exam_date <= todayKey() && isExpired(c.exam_date);
    items.push({ icon: "check", text: "검사 결과를 기록했어요. 해석은 의료진과 상의해 주세요.", kind: "ldl_result" });
    if (expired) {
      // 유효기간(2년)은 모델 적용 운영 기준이라 재검사를 권고하지 않는다 (REQ-PRED-003·007)
      items.push({ icon: "info", text: "등록한 검사가 검사일로부터 2년이 지났어요. 새 검사 결과가 있으면 등록해 주세요.", kind: "ldl_result" });
    }
    // LDL-C 안내 문구 (챌린지 설계서 v0.3 4.2). 분류 이름(경계·높음)은 판정처럼 보여주지 않는다.
    if (c.ldl >= 190) items.push({ icon: "warn", text: "가까운 시일 안에 진료를 받아 보세요.", kind: "ldl_result" });
    else if (c.ldl >= 160) items.push({ icon: "warn", text: "검사 결과는 의료진과 상의해 보세요.", kind: "ldl_result" });
    if (c.tg_status === "GE_400") items.push({ icon: "info", text: "중성지방이 400 이상이라 의료진 상담을 먼저 권해요.", kind: "ldl_result" });
    else if (c.tg_status === "UNKNOWN" && !expired) {
      // TG 미확인은 이상 소견이 아니며 재검사를 권고하지 않는다 (REQ-PRED-004)
      items.push({ icon: "info", text: "같은 검사의 중성지방 400 미만 확인이 필요해요. 결과지에 중성지방이 있으면 검진 결과 고치기에서 바꿀 수 있어요." });
    }
  }
  // 남성은 폐경 단계를 묻지 않으므로(가입 시 Q0~Q2 생략) 단계 안내를 하지 않는다
  if (sex !== "MALE" && stageUndetermined(a)) {
    items.push({ icon: "info", text: "폐경 단계를 알기 어려워 단계별 안내는 하지 않아요." });
  }
  return items;
}
