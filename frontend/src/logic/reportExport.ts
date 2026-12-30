// 건강관리 리포트 PDF 받기 (REQ-RPT-003, P2).
// 지금: 브라우저 인쇄 창을 열어 사용자가 "PDF로 저장"을 고른다. 파일은 기기에만 생기고 서버에 남지 않는다 (SR-037).
// 나중: API 51번(GET /reports/{report_id}/pdf)이 생기면 이 함수 안만 서버 다운로드로 바꾼다. 화면(Report)은 그대로 둔다.
export function exportReportPdf() {
  window.print();
}
