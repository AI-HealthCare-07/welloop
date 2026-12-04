# WELLOOP 건강검진 PDF 자동 매핑 기술 검증(PoC)

- 작성자: 시윤
- 검증일: 2026.12.04
- 문서 성격: 일회성 기술 검증 기록

본 문서는 2026.12.04 기준 PDF 자동 매핑의 기술적 구현 가능성을 검증한 기록이다. 실제 서비스 구현 명세나 확정 정책을 정의하지 않으며, 백엔드 구현 시 참고 자료로 활용한다.

## 1. 검증 목적

건강검진 PDF의 내장 텍스트에서 검사 항목과 측정값을 추출하여 구조화할 수 있는지 검증하였다. 암호화 PDF 처리, 발급 경로 간 일관성, 원본 대비 정확도 및 참고치 오추출 위험을 확인하였다.

## 2. 검증 환경 및 데이터

| 구분 | 내용 |
|---|---|
| 환경 | Python, VS Code, Jupyter Notebook |
| 라이브러리 | PyMuPDF(fitz), re, pandas, json |
| 데이터 | 국민건강보험공단 홈페이지·앱 발급 PDF 각 1개(각 3페이지) |
| 독립 검진 결과 | 1건(동일 결과의 두 발급 형식) |
| 암호화 | 앱 발급 PDF에서 확인 |
| 평가 대상 | 12개 필드, 가상 LDL 예외 사례 6개 |
| OCR 및 LLM | 사용하지 않음 |

원본 PDF, 실제 검사값, 검진일, 비밀번호 및 개인 실험 노트북은 공유하지 않는다.

## 3. PDF 추출 및 자동 매핑 방식

### 3.1 PDF 텍스트 추출 및 암호화 처리

처리 순서: PDF 열기 → 암호화 여부 확인 및 인증 → 페이지별 내장 텍스트 추출 → 공백 정규화 → 정규표현식 매핑 → JSON 구조화.

다음 코드는 실험 로직을 개인정보 없이 재구성한 구현 참고용 예시이다. 원본 노트북의 코드 전체를 그대로 복제한 것은 아니다.

```python
import fitz
import re
import json


def extract_pdf_text(file_path, password=None):
    with fitz.open(file_path) as doc:
        if doc.needs_pass:
            if not password or not doc.authenticate(password):
                raise ValueError("PDF 인증 실패")
        return "\n".join(page.get_text() for page in doc)


def normalize_text(text):
    return re.sub(r'\s+', ' ', text).strip()
```

홈페이지 및 앱 발급 PDF에서 내장 텍스트 추출이 가능했으며, 앱 PDF는 올바른 비밀번호로 인증한 뒤 추출하였다. 비밀번호는 코드에 하드코딩하거나 로그에 남기지 않는다. 이미지 기반 PDF에는 이 방식만으로 충분하지 않을 수 있다.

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

필드명과 자료형은 PoC 기준이며 확정 API 명세가 아니다.

### 3.3 정규표현식 및 파싱 함수

아래는 개선 후 패턴과 파싱 로직이다. 숫자 뒤에 참고치 표기 문자가 이어지는 경우를 제외하도록 제약 조건을 적용하였다.

```python
NUMBER = r'\d+(?:\.\d+)?'
SAFE_NUMBER = (
    rf'{NUMBER}'
    r'(?![\d.])'
    r'(?!\s*(?:미만|이상|이하|초과|~|–|-))'
)
VALUE = rf'({SAFE_NUMBER}|비해당|미실시)'

PATTERNS = {
    'exam_date': r'검진일\s*(\d{4}\.\d{2}\.\d{2})',
    'height_weight': rf'키\(cm\)\s*및\s*몸무게\(kg\)\s*({NUMBER})\s*/\s*({NUMBER})',
    'bmi': rf'체질량지수\(kg/m2\)\s*{VALUE}',
    'waist': rf'허리둘레\(cm\)\s*{VALUE}',
    'blood_pressure': rf'\(수축기/이완기\)\s*({NUMBER})\s*/\s*({NUMBER})',
    'fasting_glucose': rf'공복혈당\(mg/dL\)\s*{VALUE}',
    'total_cholesterol': rf'총콜레스테롤\(mg/dL\)\s*{VALUE}',
    'hdl': rf'고밀도\s*콜레스테롤\(mg/dL\)\s*{VALUE}',
    'ldl': rf'저밀도\s*콜레스테롤\(mg/dL\)\s*{VALUE}',
    'triglyceride': rf'중성지방\(mg/dL\)\s*{VALUE}',
}


def parse_health_report(raw_text):
    text = normalize_text(raw_text)
    result = {}

    def convert_value(value):
        return None if value in ('비해당', '미실시') else float(value)

    for field, pattern in PATTERNS.items():
        match = re.search(pattern, text)
        if field == 'height_weight':
            result['height'] = float(match.group(1)) if match else None
            result['weight'] = float(match.group(2)) if match else None
        elif field == 'blood_pressure':
            result['sbp'] = int(match.group(1)) if match else None
            result['dbp'] = int(match.group(2)) if match else None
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
| extracted | 측정값 또는 검진일 패턴 인식 |
| not_applicable | 검사 비해당 |
| not_performed | 검사 미실시 |
| not_found | 추출 가능한 패턴을 찾지 못함 |

측정값은 12개 필드, 상태는 키·체중 및 혈압을 각각 묶은 10개 패턴 단위로 별도 반환한다. `extracted`는 임상적 유효성이나 정확성을 보장하지 않는다.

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

발급 형식 간 일치율은 100%(12/12)였다. 실제 PDF의 지질검사 항목은 비해당 상태였으므로 지질검사 실측값 추출 성능은 검증하지 못하였다.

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

최종 통과는 기대값과 기대 상태가 모두 일치한 경우로 정의하였다. 개선에 사용한 동일 사례를 재평가한 결과이다.

### 5.3 회귀 테스트

| 대상 | 개선 전 | 개선 후 |
|---|---:|---:|
| 홈페이지 PDF | 100% (12/12) | 100% (12/12) |
| 앱 PDF | 100% (12/12) | 100% (12/12) |

검증 대상에서 기존 추출 정확도가 유지되었다.

## 6. 기술적 주의사항 및 검증 한계

- 검사 비해당, 미실시, 추출 실패를 측정값 0으로 처리하지 않는다.
- 참고치를 실제 검사값으로 확정하지 않으며, 자동 추출 결과는 사용자 확인·수정 및 별도의 입력값 검증이 필요하다.
- PDF 비밀번호, 원본 의료정보 및 전체 추출 텍스트가 로그 등에 노출되지 않도록 주의한다.
- 실제 독립 검진 결과는 1건이며 실제 지질검사 측정값 포함 PDF, 타 기관 양식, 이미지 기반 PDF 및 OCR은 미검증이다.
- 가상 LDL 사례는 6개이며 독립적인 일반화 성능을 입증하지 않는다.
- 공백 정규화 과정에서 표의 위치 정보가 손실된다. 숫자 단독 참고치, 중복 항목, 다른 단위 및 표기 방식은 오추출 가능성이 있다.
- 키·체중 및 혈압의 쌍 형태 패턴에는 참고치 방어 조건이 적용되지 않았다. 소수 혈압 입력의 정수 변환, 날짜 유효성 및 임상적 입력 범위 검증도 별도로 필요하다.
- 처리 시간, 서비스 API 및 화면 연동은 검증하지 않았다.

## 7. 결론

검증 대상인 국민건강보험공단 텍스트 기반 PDF에서는 OCR 및 LLM 없이 검사 항목별 자동 매핑과 JSON 구조화가 가능하였다. 암호화 PDF도 올바른 비밀번호 인증 후 텍스트를 추출할 수 있었다.

동일 검진 결과의 두 발급 형식에서 각각 12/12 필드가 원본 기준 정답과 일치하였다. 가상 LDL 예외 테스트에서는 참고치 오추출 오류 개선 후 통과율이 83.33%에서 100%로 향상되었으며 기존 PDF 추출 정확도가 유지되었다.

본 결과는 제한된 데이터에 대한 기술적 타당성 검증이며, 실제 서비스 구현 완료 또는 서비스 수준의 정확도와 안전성을 의미하지 않는다.

## 8. 변경 이력

| 날짜 | 버전 | 작성자 | 변경 내용 |
|---|---|---|---|
| 2026.12.04 | v1.0 | 시윤 | PDF 자동 매핑 기술 검증, 정량적 성능 평가, 참고치 오추출 개선, 회귀 테스트 결과 및 서비스 구현 고려사항 최초 작성 |
| 2026.12.04 | v1.1 | 시윤 | 일회성 기술 검증 기록으로 정리, 구현 참고 코드 추가 및 후속 작업·정책 제안 제거 |
