import emptyImg from "../assets/retro/lb_empty.webp";
import riceImg from "../assets/retro/lb_rice.png";
import mainImg from "../assets/retro/lb_main.png";
import vegImg from "../assets/retro/lb_veg.png";
import soupImg from "../assets/retro/lb_soup.png";

// 양은 도시락 그림 (챌린지 설계서 v0.3 5.1 화면 ②). 확인 항목에서 "지켰어요"를 누르면 그 칸이 채워진다.
// 밥 칸 DIT-03 잡곡밥 · 큰 반찬 칸 DIT-01 두부조림·콩자반 · 작은 반찬 칸 DIT-04 나물·김치 · 국통 DIT-06 반만 채운 국 ·
// 도시락 뚜껑 DIT-02 "참 잘했어요" 도장. 빈 칸은 빈 칸으로 두고 붉게 칠하지 않는다 (SR-034).
// 그림 조각의 위치(%)는 빈통 그림(lb_empty.webp, 760×493) 기준이다. 출처는 assets/retro/SOURCES.md.

type Layer = { code: string; src: string; box: [number, number, number, number]; hint: string; hintAt: [number, number] };
const LAYERS: Layer[] = [
  { code: "DIT-03", src: riceImg, box: [4.59, 42.5, 24.19, 40], hint: "잡곡밥", hintAt: [16.7, 62.5] },
  { code: "DIT-01", src: mainImg, box: [30.95, 40.21, 23.85, 15.83], hint: "두부·콩", hintAt: [42.8, 48.4] },
  { code: "DIT-04", src: vegImg, box: [31.08, 64.06, 23.72, 18.44], hint: "나물·김치", hintAt: [42.9, 73.3] },
  { code: "DIT-06", src: soupImg, box: [66.42, 43.96, 27.03, 23.65], hint: "국", hintAt: [79.9, 58] },
];
const LID = { code: "DIT-02", at: [46, 20] as [number, number], hint: "튀김·과자·빵 쉬는 날" };

const pos = (b: [number, number, number, number]) => ({ left: `${b[0]}%`, top: `${b[1]}%`, width: `${b[2]}%`, height: `${b[3]}%` });
const at = (p: [number, number]) => ({ left: `${p[0]}%`, top: `${p[1]}%` });

export function Lunchbox({ items }: { items: Record<string, boolean | null> }) {
  const on = (c: string) => items[c] === true;
  const parts = [...LAYERS.filter((l) => on(l.code)).map((l) => l.hint), ...(on(LID.code) ? ["뚜껑에 참 잘했어요 도장"] : [])];
  return (
    <div className="lb" role="img" aria-label={parts.length ? `양은 도시락: ${parts.join(", ")}` : "빈 양은 도시락"}>
      <img src={emptyImg} alt="" className="lb-base" />
      {LAYERS.map((l) => <img key={l.code} src={l.src} alt="" className={`lb-food ${on(l.code) ? "on" : ""}`} style={pos(l.box)} />)}
      {LAYERS.map((l) => <span key={l.code} className={`lb-hint ${on(l.code) ? "gone" : ""}`} style={at(l.hintAt)}>{l.hint}</span>)}
      <span className={`lb-hint lid ${on(LID.code) ? "gone" : ""}`} style={at(LID.at)}>{LID.hint}</span>
      <span className={`lb-stamp ${on(LID.code) ? "on" : ""}`} style={at(LID.at)}><b>참</b>잘했어요</span>
    </div>
  );
}
