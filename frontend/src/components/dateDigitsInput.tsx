import { formatDateDigits } from "../logic/dates";

/** 숫자 8자리만 넣으면 YYYY-MM-DD로 맞춰 주는 날짜 칸.
 *  브라우저 날짜 칸("연도-년 월-월 일-일")은 글자가 어색하고 연도 칸에 5자리가 들어가서, 생년월일처럼
 *  달력으로 고르기 먼 날짜는 이 칸을 쓴다. 값은 쓰는 중이면 "1985-05"처럼 덜 찬 문자열로 올라간다. */
export function DateDigitsInput({ value, onChange, placeholder = "예: 1975-03-15", ariaLabel }: {
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
  ariaLabel?: string;
}) {
  return (
    <input
      type="text"
      inputMode="numeric"
      autoComplete="bday"
      // 글자 수는 막지 않는다: "1985년 1월 25일"을 붙여 넣으면 10글자에서 잘려 "1985-01-02"가 됐다 (#169 리뷰).
      // 숫자는 formatDateDigits가 8자리에서 자른다.
      placeholder={placeholder}
      aria-label={ariaLabel}
      value={value}
      onChange={(e) => {
        const raw = e.target.value;
        // 붙여넣기(전체 바꿔 붙이기 포함)나 두 글자 넘게 한꺼번에 늘면 "1985-5-5" 같은 붙임표 구분도 읽는다
        const pasted = (e.nativeEvent as InputEvent).inputType === "insertFromPaste" || raw.length - value.length > 1;
        let next = formatDateDigits(raw, pasted);
        // 붙임표(-) 바로 뒤에서 지우면 숫자가 그대로라 붙임표가 다시 생긴다 → 커서 바로 앞 숫자 하나를 같이 지운다.
        // 끝에서만이 아니라 가운데 붙임표를 지울 때도 커서 자리 숫자를 지우고 커서를 그 자리에 둔다 (#169 명석님 리뷰)
        const el = e.target;
        let caretDigits: number | null = null;
        if (raw.length < value.length && next === value) {
          const caret = el.selectionStart ?? raw.length;
          const before = raw.slice(0, caret).replace(/\D/g, "").length;
          const digits = raw.replace(/\D/g, "");
          caretDigits = Math.max(0, before - 1);
          next = formatDateDigits(digits.slice(0, caretDigits) + digits.slice(before));
        }
        onChange(next);
        if (caretDigits != null && caretDigits < next.replace(/\D/g, "").length) {
          // 커서 앞 숫자 개수가 같은 자리로 커서를 옮긴다 (끝에서 지울 때는 원래대로 끝)
          let pos = 0;
          for (let n = 0; pos < next.length && n < caretDigits; pos++) if (/\d/.test(next[pos])) n++;
          requestAnimationFrame(() => el.setSelectionRange(pos, pos));
        }
      }}
    />
  );
}
