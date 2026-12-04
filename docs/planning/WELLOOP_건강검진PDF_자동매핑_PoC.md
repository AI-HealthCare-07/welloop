# WELLOOP 건강검진 PDF 자동 매핑 기술 검증(PoC)

- 작성자: 시윤
- 검증일: 2026.12.04
- 문서 성격: 일회성 기술 검증 기록

본 문서는 2026.12.04 기준 PDF 자동 매핑의 기술적 구현 가능성을 검증한 기록이다. 실제 서비스 구현 명세나 확정 정책을 정의하지 않으며, 백엔드 구현 시 참고 자료로 활용한다.

## 1. 검증 목적

건강검진 PDF의 내장 텍스트에서 검사 항목과 측정값을 추출하여 구조화할 수 있는지 검증하였다. 암호화 PDF 처리, 발급 경로 간 일관성, 원본 대비 정확도 및 참고치 오추출 위험을 확인하였다. PR #91 리뷰에 따라 메모리 스트림 처리, 비밀번호 인증 실패 처리, BMI 단위 표기 및 소수 혈압 예외 처리를 보완하고 재검증하였다.

## 2. 검증 환경 및 데이터

| 구분 | 내용 |
|---|---|
| 환경 | Python, VS Code, Jupyter Notebook |
| 라이브러리 | PyMuPDF(fitz), re, pandas, json |
| 데이터 | 국민건강보험공단 홈페이지·앱 발급 PDF 각 1개(각 3페이지) |
| 독립 검진 결과 | 1건(동일 결과의 두 발급 형식) |
| 암호화 | 앱 발급 PDF에서 확인 |
| 평가 대상 | 12개 필드, 가상 LDL 예외 사례 6개, BMI·혈압 가상 사례 10개, 비밀번호 인증 차단 사례 2개 |
| OCR 및 LLM | 사용하지 않음 |

원본 PDF, 실제 검사값, 검진일, 비밀번호 및 개인 실험 노트북은 공유하지 않는다.

## 3. PDF 추출 및 자동 매핑 방식

### 3.1 PDF 텍스트 추출 및 암호화 처리

처리 순서: PDF 바이트 읽기 → 메모리 스트림에서 PDF 열기 → 암호화 여부 확인 및 인증 → 페이지별 내장 텍스트 추출 → 문서 객체 닫기 → 공백 정규화 → 정규표현식 매핑 → JSON 구조화.

다음 코드는 실험 로직을 개인정보 없이 재구성한 구현 참고용 예시이다. 원본 노트북의 코드 전체를 그대로 복제한 것은 아니다.

```python
import fitz
import re
import json


def extract_pdf_text(file_bytes, password=None):
    with fitz.open(stream=file_bytes, filetype="pdf") as doc:
        if doc.needs_pass:
            if not password:
                raise ValueError("암호화된 PDF입니다. 비밀번호를 입력해 주세요.")

            if not doc.authenticate(password):
                raise ValueError("PDF 비밀번호 인증에 실패했습니다.")

        text = "\n".join(page.get_text() for page in doc)

    return text


def normalize_text(text):
    return re.sub(r'\s+', ' ', text).strip()
```

홈페이지 및 앱 발급 PDF에서 내장 텍스트 추출이 가능했으며, 앱 PDF는 올바른 비밀번호로 인증한 뒤 추출하였다. 로컬 검증에서는 파일을 바이너리 모드(`rb`)로 읽어 함수에 전달하고, 비밀번호는 `getpass`로 입력받았다. 기본 비밀번호 하드코딩을 제거하였으며, 미입력 또는 인증 실패 시 `ValueError`를 발생시킨다. 이미지 기반 PDF에는 이 방식만으로 충분하지 않을 수 있다.

메모리 스트림 방식은 별도 디스크 파일을 생성하지 않고 PyMuPDF에서 바이트를 처리할 수 있으며, `with` 블록 종료 시 문서 객체를 닫는다. 단, 로컬 원본 파일의 삭제, 메모리의 즉각적인 물리적 소거, 업로드 계층의 임시 파일 생성 방지 또는 서버 로그 미저장을 보장하거나 검증한 것은 아니다.

### 3.2 자동 매핑 대상

| 필드 | 항목 | 단위/형식 | 자료형 |
|---|---|---|---|
| exam_date | 검진일 | YYYY.MM.DD | str |
| height | 키 | cm | float |
| weight | 체중 | kg | float |
| bmi | 체질량지수 | kg/m² | float |
| waist | 허리둘레 | cm | float |
| sbp | 수축기 혈압 | mmHg | int |
| dbp | 이완기 혈압 | mmHg | int |
| fasting_glucose | 공복혈당 | mg/dL | float |
| total_cholesterol | 총콜레스테롤 | mg/dL | float |
| hdl | HDL 콜레스테롤 | mg/dL | float |
| ldl | LDL 콜레스테롤 | mg/dL | float |
| triglyceride | 중성지방 | mg/dL | float |

필드명과 자료형은 PoC 기준이며 확정 API 명세가 아니다. 위 12개 필드는 기술 검증 범위로 유지한다.

**실제 서비스 매핑 범위(기존 요구사항 참조)**

REQ-ASMT-004·008·009, REQ-LOG-003, IN-032, DR-021 및 SR-039에 따라 검진 결과지 자동 매핑 대상은 검진일·허리둘레·수축기 혈압·LDL-C·TG 상태의 5개 항목으로 제한한다. PoC의 12개 필드 반환 코드를 서비스에 그대로 적용하지 않는다. 키·체중·BMI·이완기 혈압·공복혈당·총콜레스테롤·HDL-C는 이 검진 결과지 자동 매핑 경로의 대상에서 제외한다. 이는 다른 서비스 입력 경로의 수집 정책을 변경하는 것이 아니다.

TG는 LDL-C와 동일 검사 시점의 값임을 확인하고 다음 상태로 변환한다.

| 추출 결과 | 서비스 TG 상태 |
|---|---|
| 유효한 TG 수치 400 mg/dL 미만 | 400 미만 |
| 유효한 TG 수치 400 mg/dL 이상 | 400 이상 |
| 비해당·미실시·추출 실패·값 또는 검사 시점 확인 불가 | 미확인 |

TG 원시 수치는 상태 변환 후 폐기하며 DB·로그·캐시에 지속 저장하지 않는다. 미확인을 400 미만으로 간주하지 않는다. 최종 사용자 확인 전 저장하거나 판정·분석에 사용하지 않으며, 누락 또는 잘못된 값은 직접 입력·수정할 수 있도록 한다. TG 미확인 시 확인을 권장한다. 위 서비스 매핑 및 상태 변환은 기존 정책을 설명한 것으로 본 PoC에서 구현·검증한 기능은 아니다.

### 3.3 정규표현식 및 파싱 함수

아래는 개선 전 패턴 정의와 개선 후 패턴 생성 및 파싱 로직을 실행 순서에 맞게 정리한 예시이다. 숫자 뒤에 참고치 표기 문자가 이어지는 경우를 제외하도록 제약 조건을 적용하였다. BMI는 두 단위 표기를 지원하며, 소수 혈압은 임의 절삭·반올림 없이 해당 필드만 `None`으로 처리한다.

```python
NUMBER = r'\d+(?:\.\d+)?'
VALUE = rf'({NUMBER}|비해당|미실시)'

PATTERNS = {
    'exam_date': r'검진일\s*(\d{4}\.\d{2}\.\d{2})',
    'height_weight': rf'키\(cm\)\s*및\s*몸무게\(kg\)\s*({NUMBER})\s*/\s*({NUMBER})',
    'bmi': rf'체질량지수\(kg/m(?:2|²)\)\s*{VALUE}',
    'waist': rf'허리둘레\(cm\)\s*{VALUE}',
    'blood_pressure': rf'\(수축기/이완기\)\s*({NUMBER})\s*/\s*({NUMBER})',
    'fasting_glucose': rf'공복혈당\(mg/dL\)\s*{VALUE}',
    'total_cholesterol': rf'총콜레스테롤\(mg/dL\)\s*{VALUE}',
    'hdl': rf'고밀도\s*콜레스테롤\(mg/dL\)\s*{VALUE}',
    'ldl': rf'저밀도\s*콜레스테롤\(mg/dL\)\s*{VALUE}',
    'triglyceride': rf'중성지방\(mg/dL\)\s*{VALUE}',
}

baseline_patterns = PATTERNS.copy()
SAFE_NUMBER = (
    rf"{NUMBER}"
    r"(?![\d.])"
    r"(?!\s*(?:미만|이상|이하|초과|~|–|-))"
)
SAFE_VALUE = rf"({SAFE_NUMBER}|비해당|미실시)"
PATTERNS = {
    field: pattern.replace(VALUE, SAFE_VALUE)
    for field, pattern in baseline_patterns.items()
}


def convert_bp_value(value):
    # 혈압은 정수(mmHg)만 유효값으로 인정
    # 소수는 임의 절삭·반올림 없이 해당 필드만 None 처리
    return int(value) if value.isdecimal() else None


def parse_health_report(raw_text):
    text = normalize_text(raw_text)
    result = {}

    def convert_value(value):
        if value in ("비해당", "미실시"):
            return None
        return float(value)

    for field, pattern in PATTERNS.items():
        match = re.search(pattern, text)
        if field == 'height_weight':
            result['height'] = float(match.group(1)) if match else None
            result['weight'] = float(match.group(2)) if match else None
        elif field == 'blood_pressure':
            result['sbp'] = convert_bp_value(match.group(1)) if match else None
            result['dbp'] = convert_bp_value(match.group(2)) if match else None
        elif field == 'exam_date':
            result[field] = match.group(1) if match else None
        else:
            result[field] = convert_value(match.group(1)) if match else None
    return result
```

### 3.4 추출 상태 분류 및 결과 구조

```python
def check_extraction_status(raw_text):
    text = normalize_text(raw_text)
    statuses = {}
    for field, pattern in PATTERNS.items():
        match = re.search(pattern, text)
        if match is None:
            status = 'not_found'
        elif field == 'blood_pressure':
            valid_count = sum(
                convert_bp_value(value) is not None
                for value in match.groups()
            )
            if valid_count == 2:
                status = 'extracted'
            elif valid_count == 1:
                status = 'partially_extracted'
            else:
                status = 'invalid_value'
        elif match.group(1) == '비해당':
            status = 'not_applicable'
        elif match.group(1) == '미실시':
            status = 'not_performed'
        else:
            status = 'extracted'
        statuses[field] = status
    return statuses
```

| 상태 | 의미 |
|---|---|
| extracted | 측정값 또는 검진일 패턴 인식(혈압은 두 값 모두 정수) |
| not_applicable | 검사 비해당 |
| not_performed | 검사 미실시 |
| not_found | 추출 가능한 패턴을 찾지 못함 |
| partially_extracted | 혈압 쌍 중 한 값만 정수로 변환 가능 |
| invalid_value | 혈압 쌍은 인식했으나 두 값 모두 소수로 정수 변환 대상에서 제외 |

측정값은 12개 필드, 상태는 키·체중 및 혈압을 각각 묶은 10개 패턴 단위로 별도 반환한다. `extracted`는 임상적 유효성이나 정확성을 보장하지 않는다. 추가된 두 상태는 PoC 내부 상태이며 실제 서비스 API 및 ERD 상태값을 확정하지 않는다. 실제 서비스에서는 SBP의 개별 추출값을 확인하여 누락·변환 실패 시 직접 입력을 지원한다.

가상 텍스트를 이용한 실행 예시:

```python
text = '저밀도 콜레스테롤(mg/dL) 110.0 130.0미만'
values = parse_health_report(text)
statuses = check_extraction_status(text)
print(json.dumps({'ldl': values['ldl']}, ensure_ascii=False))
print(json.dumps({'ldl': statuses['ldl']}, ensure_ascii=False))
```

예상 출력(전체 반환 결과 중 LDL만 표시):

```json
{"ldl": 110.0}
```

```json
{"ldl": "extracted"}
```

## 4. 정량적 성능 평가

원본 PDF를 직접 확인하여 정답 데이터를 정의하고 항목별 완전 일치 여부를 비교하였다. 값 존재 필드 8개(검진일 포함), 결측 필드 4개를 구분하여 평가하였다.

| 지표 | 산출 기준 | 홈페이지 | 앱 |
|---|---|---:|---:|
| 전체 추출 정확도 | 정답 일치 / 전체 | 100% (12/12) | 100% (12/12) |
| 유효값 추출 성공률 | 값 존재 항목 중 비결측 추출 / 값 존재 항목 | 100% (8/8) | 100% (8/8) |
| 유효값 추출 정확도 | 값 존재 항목 중 정답 일치 / 값 존재 항목 | 100% (8/8) | 100% (8/8) |
| 결측값 처리 정확도 | 올바른 결측 반환 / 결측 항목 | 100% (4/4) | 100% (4/4) |
| 결측 항목 오추출률 | 잘못된 비결측 반환 / 결측 항목 | 0% (0/4) | 0% (0/4) |

**검증 범위:** 위 표는 독립 검진 결과 n=1건(2개 발급 형식)의 기존 평가 결과이다. 별도의 가상 LDL 6건, BMI·혈압 10건 및 인증 차단 2건은 5장에서 구분하여 보고하며, 실제 PDF 정확도의 분모에 합산하지 않는다.

발급 형식 간 일치율은 100%(12/12)였다. 실제 PDF의 지질검사 항목은 비해당 상태였으므로 지질검사 실측값 추출 성능은 검증하지 못하였다. PR 리뷰 반영 후 전체 추출 정확도와 형식 간 일치율도 동일하게 유지되었다(5.3절).

## 5. 참고치 오추출 오류 및 개선

### 5.1 오류 원인 및 개선 방식

기존 숫자 패턴은 검사명 직후의 숫자를 측정값으로 인식하여, 측정값이 없고 참고치만 존재할 때 오추출할 수 있었다.

가상 입력: `저밀도 콜레스테롤(mg/dL) 130.0미만`

| 구분 | 기대 결과 | 개선 전 | 개선 후 |
|---|---|---|---|
| 측정값 | None | 130.0 | None |
| 상태 | not_found | extracted | not_found |

3.3절의 `SAFE_NUMBER`에 부정형 전방 탐색(Negative Lookahead)을 적용하였다. 숫자 일부만 매칭되는 현상과 미만·이상·이하·초과 및 범위 기호가 뒤따르는 숫자의 오추출을 방지하도록 구성하였다. 이 제약은 단일 측정값 패턴에 적용되며 모든 참고치 형식을 구분하지는 못한다.

### 5.2 가상 LDL 예외 테스트

| 가상 테스트 상황 | 기대값 | 기대 상태 | 개선 전 | 개선 후 |
|---|---:|---|---|---|
| 정상 측정값 | 110.0 | extracted | 통과 | 통과 |
| 높은 측정값 | 165.0 | extracted | 통과 | 통과 |
| 비해당 | None | not_applicable | 통과 | 통과 |
| 미실시 | None | not_performed | 통과 | 통과 |
| 항목 누락 | None | not_found | 통과 | 통과 |
| 측정값 누락 및 참고치만 존재 | None | not_found | 실패 | 통과 |

위 수치는 가상 파싱 테스트용이며 임상 판정 기준을 검증한 것이 아니다.

| 지표 | 개선 전 | 개선 후 | 변화 |
|---|---:|---:|---:|
| 값 일치율 | 83.33% | 100% | +16.67%p |
| 상태 일치율 | 83.33% | 100% | +16.67%p |
| 최종 통과율 | 83.33% (5/6) | 100% (6/6) | +16.67%p |
| 참고치 오추출 건수 | 1건 | 0건 | -1건 |

최종 통과는 기대값과 기대 상태가 모두 일치한 경우로 정의하였다. 개선에 사용한 동일 사례를 재평가한 결과이다. PR 리뷰 반영 후에도 위 값·상태·최종 통과율이 동일하게 유지되었다.

### 5.3 회귀 테스트

| 대상 | 개선 전 | 개선 후 |
|---|---:|---:|
| 홈페이지 PDF | 100% (12/12) | 100% (12/12) |
| 앱 PDF | 100% (12/12) | 100% (12/12) |

검증 대상에서 기존 추출 정확도가 유지되었다. 여기서 개선 전·후는 참고치 방어 패턴 적용 전·후를 의미한다. 메모리 스트림, BMI 및 혈압 처리 변경 전·후를 뜻하지 않는다.

PR #91 리뷰 반영 후 동일 PDF와 기존 가상 LDL 사례를 재실행한 결과, 위 네 가지 PDF 정확도 및 5.2절의 통과율이 유지되었으며 홈페이지·앱 간 일치율도 100%(12/12)였다. 새로운 독립 검진 결과를 추가한 것은 아니다.

### 5.4 BMI 단위 및 소수 혈압 추가 검증

모든 사례는 가상 텍스트이며, 참고치 방어 패턴 적용 후의 파싱 함수와 상태 분류 함수를 사용하였다.

| 가상 테스트 상황 | 기대값 | 기대 상태 | 결과 |
|---|---|---|---|
| BMI kg/m2 표기 | BMI 22.5 | extracted | 통과 |
| BMI kg/m² 표기 | BMI 22.5 | extracted | 통과 |
| BMI kg/m2, 참고치만 존재 | BMI None | not_found | 통과 |
| BMI kg/m², 참고치만 존재 | BMI None | not_found | 통과 |
| 혈압 모두 정수 | SBP 120, DBP 80 | extracted | 통과 |
| SBP만 소수 | SBP None, DBP 80 | partially_extracted | 통과 |
| DBP만 소수 | SBP 120, DBP None | partially_extracted | 통과 |
| 혈압 모두 소수 | SBP None, DBP None | invalid_value | 통과 |
| 혈압 항목 누락 | SBP None, DBP None | not_found | 통과 |
| 소수 혈압 포함 시 다른 항목 추출 유지 | SBP None, DBP 80 및 BMI·허리둘레·공복혈당·LDL 기대값 유지 | 혈압 partially_extracted, 나머지 extracted | 통과 |

| 지표 | 결과 |
|---|---:|
| 값 일치율 | 100% (10/10) |
| 상태 일치율 | 100% (10/10) |
| 최종 통과율 | 100% (10/10) |
| 실행 오류 | 0건 |

최종 통과는 실행 오류가 없고 해당 사례의 기대값과 기대 상태가 모두 일치한 경우로 정의하였다. BMI 단위 지원 및 소수 혈압 개별 처리의 제한된 가상 사례 검증이며 임상적 혈압 유효성이나 모든 PDF 양식에 대한 검증은 아니다.

### 5.5 암호화 PDF 인증 차단 검증

| 테스트 상황 | 기대 결과 | 결과 |
|---|---|---|
| 잘못된 비밀번호 입력 | ValueError 발생 | PASS |
| 비밀번호 미입력 | ValueError 발생 | PASS |

두 사례 모두 예외 발생을 확인하였다(2/2). 올바른 비밀번호를 사용한 앱 PDF 추출은 5.3절의 재검증에 포함된다. 이 테스트는 인증 실패 경로에 대한 기능 검증이며 서버 보안, 로그 노출 방지 또는 메모리 파기 검증은 아니다.

## 6. 기술적 주의사항 및 검증 한계

- 검사 비해당, 미실시, 추출 실패를 측정값 0으로 처리하지 않는다.
- 참고치를 실제 검사값으로 확정하지 않으며, 자동 추출 결과는 사용자 확인·수정 및 별도의 입력값 검증이 필요하다.
- PDF 비밀번호, 원본 의료정보 및 전체 추출 텍스트가 로그 등에 노출되지 않도록 주의한다.
- 실제 독립 검진 결과는 1건이며 실제 지질검사 측정값 포함 PDF, 타 기관 양식, 이미지 기반 PDF 및 OCR은 미검증이다.
- 가상 LDL 사례는 6개이며 추가 BMI·혈압 사례 10개도 독립적인 일반화 성능을 입증하지 않는다.
- 공백 정규화 과정에서 표의 위치 정보가 손실된다. 숫자 단독 참고치, 중복 항목, 다른 단위 및 표기 방식은 오추출 가능성이 있다.
- 키·체중 및 혈압의 쌍 형태 패턴에는 참고치 방어 조건이 적용되지 않았다. 소수 혈압의 개별 제외 처리는 검증하였으나 모든 비정상 숫자 형식, 날짜 유효성 및 임상적 입력 범위 검증은 별도로 필요하다.
- 처리 시간, 서비스 API 및 화면 연동은 검증하지 않았다.

### 6.1 서비스 구현 시 기존 정책 참조 및 별도 협의 사항

- **원본 및 인식 데이터:** REQ-ASMT-008 및 SR-039에 따라 원본·전체 추출 텍스트·임시 파일을 확인·취소·실패 시 즉시 파기하고 비정상 종료 시 최대 30분 이내 파기한다. 캐시 및 요청 본문의 불필요한 지속 저장을 방지한다. 사전 고지·동의와 최소 수집 원칙을 적용한다. 파싱 직후 조기 파기 가능 여부와 구체적인 처리 방식은 백엔드 설계에서 검토하며 기존 파기 정책을 본 문서에서 변경하지 않는다.
- **비밀번호:** 인증 후 즉시 폐기하고 DB·로그에 저장하지 않으며, Nginx 및 애플리케이션 요청 본문 로그와 오류 메시지·스택트레이스에 비밀번호 및 개인 파일 경로가 노출되지 않도록 하는 보완 사항은 요구사항 정의서에서 별도로 관리한다. 본 PoC는 해당 서버 정책의 구현 완료를 의미하지 않는다.
- **업로드 제한:** 파일 크기 상한, 처리 시간 제한 및 업로드 임시 파일 관리 방식은 백엔드 담당자와 협의한다. 구체적인 수치는 본 문서에서 확정하지 않는다.
- **검진일:** 추출 실패 시 직접 입력하고 사용자 확인을 거친다(REQ-ASMT-008·009). 검사 유효기간 및 연구 모델 적용 기준은 REQ-ASMT-004·REQ-PRED-001을 참조한다. 현재 dev의 모델 1은 2년, 모델 2 연구 기준은 1년이며, 리뷰에서 제시된 4년 기준은 변경 여부 확인 전 적용하지 않는다. PoC에서 모델 분기를 수행하거나 실제 사용자 대상 모델 적용을 승인하지 않는다.
- **LDL 측정 방법:** 직접 측정·계산값 표기 추출은 실제 지질검사 결과 포함 PDF를 확보하지 못하여 미검증이다. PR #84 관련 MVP 수집 여부는 팀 결정 사항이며, 결정 및 추가 자료 확보 후 패턴 검토가 가능하다. 본 문서에서 수집 항목으로 확정하거나 LDL을 자동 계산하지 않는다.

## 7. 결론

검증 대상인 국민건강보험공단 텍스트 기반 PDF에서는 OCR 및 LLM 없이 검사 항목별 자동 매핑과 JSON 구조화가 가능하였다. 암호화 PDF도 올바른 비밀번호 인증 후 텍스트를 추출할 수 있었다.

동일 검진 결과의 두 발급 형식에서 각각 12/12 필드가 원본 기준 정답과 일치하였다. 가상 LDL 예외 테스트에서는 참고치 오추출 오류 개선 후 통과율이 83.33%에서 100%로 향상되었으며 기존 PDF 추출 정확도가 유지되었다.

PR #91 리뷰 반영 후에도 동일 PDF 추출 정확도 및 형식 간 일치율(12/12), 기존 LDL 가상 테스트 결과(개선 후 6/6)가 유지되었다. BMI·혈압 추가 가상 테스트 10/10 및 비밀번호 인증 차단 2/2를 확인하였다.

본 결과는 제한된 데이터에 대한 기술적 타당성 검증이며, 실제 서비스 구현 완료 또는 서비스 수준의 정확도와 안전성을 의미하지 않는다. 실제 서비스에서는 기존 요구사항에 따른 최소 매핑 범위와 사용자 확인 절차를 적용한다.

## 8. 변경 이력

| 날짜 | 버전 | 작성자 | 변경 내용 |
|---|---|---|---|
| 2026.12.04 | v1.0 | 시윤 | PDF 자동 매핑 기술 검증, 정량적 성능 평가, 참고치 오추출 개선, 회귀 테스트 결과 및 서비스 구현 고려사항 최초 작성 |
| 2026.12.04 | v1.1 | 시윤 | 일회성 기술 검증 기록으로 정리, 구현 참고 코드 추가 및 후속 작업·정책 제안 제거 |
| 2026.12.04 | v1.2 | 시윤 | PR #91 리뷰 반영: 메모리 스트림 및 비밀번호 인증 예외 처리, BMI 단위 확장, 소수 혈압 개별 처리 및 상태 분류 보완, 기존 성능 재검증 및 추가 테스트 결과 기록, 서비스 최소 매핑 범위와 기존 개인정보 정책 참조 및 미확정 사항 구분 |
