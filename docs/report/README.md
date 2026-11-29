# Báo cáo LaTeX tiếng Việt

`quantum_studio_research_report_vi.tex` là bản thảo đầy đủ, `references.bib` là thư mục tài liệu tham khảo. Hai file đủ để biên dịch; hình pipeline và biểu đồ được vẽ bằng TikZ/PGFPlots, không phụ thuộc ảnh hoặc raw run cục bộ.

Báo cáo trình bày bài toán và phạm vi, input/output, mười bước logic của Studio, prompt/LLM/guard/review, ba hard constraints, năm chi phí thiết kế, Pareto và ranking, UNKNOWN/minimax, MCS/protected repair, enumerator/CP-SAT, scenario/target, LLM thật, before/after, 12 prepared oracle và benchmark tổng hợp. Phụ lục đối chiếu công thức với module và toàn bộ S01–S24; bổ sung QuickXplain và nguồn thuật ngữ architectural quantum. Citation ghi rõ phần tham khảo và phần repo tự thiết kế.

Snapshot kết quả ngày **29/11/2026**, mã `0937b315bf60ebe81aa71c5ad4776be0b9e7f55d`. R10 có hai call LLM thật; correction do agent thử ghi PREPARED_FIXTURE. Không có semantic accuracy, nhãn độc lập hoặc phép đo chất lượng production mới. G5 là giới hạn được người dùng chấp nhận; deploy và xác thực danh tính ngoài phạm vi.

## Biên dịch

Cần XeLaTeX và Biber (MiKTeX hoặc TeX Live), các package nêu trong preamble. Từ thư mục gốc:

```powershell
.\docs\report\build_report.ps1
```

Script biên dịch XeLaTeX → Biber → XeLaTeX hai lượt, kiểm log không còn unresolved citations/references, mất glyph hoặc overfull box, rồi xuất `output/pdf/quantum_studio_research_report_vi.pdf`.

File phụ nằm trong `build/latex-report/` đã được Git bỏ qua; PDF sinh ra không stage. Nếu thiếu package, cài dependency được compiler nêu bằng package manager của MiKTeX/TeX Live.

Trên Overleaf: tải hai file nguồn cùng thư mục, chọn XeLaTeX và file chính `quantum_studio_research_report_vi.tex`; dùng Biber cho biblatex. Nếu thiếu Times New Roman/Arial/Consolas, bản thảo có fallback TeX Gyre/Latin Modern.

## Kiểm tra PDF

Sau khi sửa, cần đọc bản render; script không thay thế kiểm tra trực quan:

```powershell
pdfinfo output/pdf/quantum_studio_research_report_vi.pdf
pdftotext -layout output/pdf/quantum_studio_research_report_vi.pdf build/latex-report/report.txt
pdftoppm -r 90 -png output/pdf/quantum_studio_research_report_vi.pdf build/latex-report/page
```

Kiểm font tiếng Việt, công thức, bảng qua trang, hình/legend, TOC và bibliography. Các số liệu phải đối chiếu code/artifacts; không chạy lại Ollama chỉ để lấy output thuận lợi hơn. Không gộp raw local runs vào gói nguồn LaTeX hoặc biến chúng thành reference labels độc lập.

## Kết quả kiểm bản xuất ngày 29/11/2026

- XeLaTeX/Biber biên dịch thành công: **26 trang A4**, 283.732 byte; 31/31 entry bibliography được cite, không thiếu key.
- Log cuối không còn overfull box, undefined citation/reference, missing glyph, font warning hoặc ignored error. Sáu font được nhúng, có Unicode mapping; trích text không có replacement glyph.
- Đã render toàn bộ 26 trang và đọc hình tổng quan; kiểm riêng trang công thức target, input, kết quả và bibliography. Hình/bảng không chồng lấn hoặc tràn lề.
- Tính lại 64 vector của tám input benchmark D2 bằng mã hiện tại: mọi vector, tám điểm best-found và hard constraints khớp artifact lịch sử. Ca nhỏ, before/after, OC-10 và các bảng target được đối chiếu riêng; không suy phép kiểm này thành semantic accuracy hoặc benchmark runtime mới.
- Regression của code snapshot `0937b31`: [CI 46280613194](https://github.com/Achitechture-suggestive-system/quantumn-sync-char/actions/runs/46280613194) success, 370 tests. Mốc báo cáo chỉ thêm tài liệu và script biên dịch, không đổi ứng dụng, prompt hoặc fixture.

SHA-256 của PDF đã kiểm:

```text
36c87251180887ab5c29752716e9729611ba0ef413cc153c435153ada4baa98b
```

Hash nhận diện đúng bản local đã kiểm; biên dịch lại có thể đổi metadata/PDF hash dù nội dung nguồn không đổi. PDF/build logs/ảnh render không đưa vào Git.
