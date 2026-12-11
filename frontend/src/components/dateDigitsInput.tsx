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
        // 붙임표(-) 바로 뒤에서 지우면 숫자가 그대로라 붙임표가 다시 생긴다 → 앞 숫자 하나를 같이 지운다
        if (raw.length < value.length && next === value) next = formatDateDigits(next.replace(/\D/g, "").slice(0, -1));
        onChange(next);
      }}
    />
  );
}
