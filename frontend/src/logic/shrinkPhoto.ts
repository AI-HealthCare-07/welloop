// 식단 사진을 보내기 전에 화면에서 줄인다 (API 51-1).
// - 긴 변 1024px JPEG로 다시 그린다. 다시 그리면 EXIF(촬영 위치·시각·기기)가 따라가지 않는다(서버도 한 번 더 지운다).
// - 10MB 넘는 사진도 대개 200~400KB가 되어 느린 휴대폰 회선에서도 빨리 간다. 인식 정확도는 1024px이면 충분하다.
// - 사진 방향(EXIF Orientation)은 브라우저가 그릴 때 반영한다(image-orientation: from-image 기본값).
const MAX_SIDE = 1024;
const QUALITY = 0.85;

export async function shrinkPhoto(file: File): Promise<Blob> {
  const bitmap = await createImageBitmap(file).catch(() => null);
  if (!bitmap) throw new Error("사진을 열 수 없어요. 다른 사진을 골라 주세요.");
  const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height));
  const w = Math.max(1, Math.round(bitmap.width * scale));
  const h = Math.max(1, Math.round(bitmap.height * scale));
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("사진을 열 수 없어요. 다른 사진을 골라 주세요.");
  ctx.fillStyle = "#fff"; // 투명 PNG는 흰 바탕으로
  ctx.fillRect(0, 0, w, h);
  ctx.drawImage(bitmap, 0, 0, w, h);
  bitmap.close();
  const blob = await new Promise<Blob | null>((res) => canvas.toBlob(res, "image/jpeg", QUALITY));
  canvas.width = canvas.height = 0;
  if (!blob) throw new Error("사진을 줄이지 못했어요. 다른 사진을 골라 주세요.");
  return blob;
}
