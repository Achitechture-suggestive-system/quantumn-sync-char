# Báo cáo kết hợp DACN và EQCR + QAME

Đây là báo cáo LaTeX mới theo yêu cầu ngày 30/11/2026, độc lập với `docs/report/` và PDF ngày 29/11. Không sửa mã nguồn, bibliography, script, hướng dẫn hoặc PDF của báo cáo cũ; đã đối chiếu SHA-256 của cả năm file trước/sau.

## Nội dung và nguồn

- Structured BA requirements → clarification → operation/data/rule/workflow → initial component, responsibility, mapping, dependency, quality và review trong [DACN_new](https://github.com/XuanSang2005/DACN_new/tree/06c7a24836fb2d2fbb7872d019aa5038ae761e31).
- Contract bàn giao giữ nguồn, revision, scope, assumption và review. Dependency chưa là SYNC/ASYNC; data logic chưa là policy kho; QualityKind chưa là vocabulary ISO đồng nhất.
- Toàn bộ công thức downstream: hard constraints, năm chi phí, ranking/Pareto, UNKNOWN, repair, CP-SAT, Quality Profiles và target integer. Giữ các kết quả R10, OC-10, C3 và D2 của báo cáo trước với provenance/phạm vi riêng.
- Một phép nối clinic gold chạy trên optimizer hiện tại: preview UNKNOWN có 5/5 nghiệm; policy thử để lại 3/5. Before có P004/P005/P002 với điểm 8/11/13; đổi REL2 ASYNC → SYNC làm P002 đứng đầu, ba điểm theo cùng thứ tự là 14/17/11.

DACN được pin ở `06c7a24836fb2d2fbb7872d019aa5038ae761e31`; downstream ở `3cde83c1aa8caa201d5b5ac1b1b4f0f288569e48`. Bản tổng hợp có 15 phần chính, ba phụ lục, **37 tài liệu tham khảo**, 58 equation và 10 align environments. Có 31 nguồn của báo cáo trước cùng DACN source/report/ADR 0001/ADR 0003, UML 2.5.1 và chính báo cáo trước.

## Phạm vi kết quả

Phép nối là harness nghiên cứu offline, chưa là importer trong hai UI. Clinic gold và câu trả lời đi kèm tự khai là viết tay/minh họa. ISO allocations, mode, trọng số và isolation rule của phép thử có provenance **PREPARED_FIXTURE**; output là **DETERMINISTIC_TRANSFORMATION**. Không có lời gọi LLM mới hoặc quyết định human mới. REL3 thiếu source được giữ unresolved trong sidecar; R5 local/data residency chưa được bộ giải partition kiểm.

Số liệu biking2 trong README upstream là tác giả công bố từ LLM judges, chưa tái kiểm raw trong lần này. Không đổi chúng thành nhãn người hoặc accuracy của chuỗi kết hợp. Upstream CI [46265375094](https://github.com/XuanSang2005/DACN_new/actions/runs/46265375094) ghi 755 tests qua, 5 skipped, typecheck/build qua; downstream CI [46284862873](https://github.com/Achitechture-suggestive-system/quantumn-sync-char/actions/runs/46284862873) ghi 370 tests qua. Hai bộ kiểm có scope riêng.

## Biên dịch PDF

Hai file `integrated_dacn_quantum_report_vi.tex` và `references.bib` đủ để biên dịch; hình dùng TikZ/PGFPlots, không cần ảnh hoặc raw run. Cần XeLaTeX, Biber và các package trong preamble. Từ thư mục gốc:

```powershell
.\docs\integrated-report\build_report.ps1
```

Output: `output/pdf/integrated_dacn_quantum_report_vi.pdf`. File phụ ở `build/integrated-latex-report/`; cả hai nằm ngoài Git. Script chỉ ghi output mới, không gọi script hoặc ghi đè PDF của báo cáo cũ. Trên Overleaf, tải hai file nguồn, chọn XeLaTeX/Biber và file chính; font có fallback nếu không có Times New Roman/Arial/Consolas.

## Tái lập phép nối fixture

Chuẩn bị một checkout DACN riêng ở đúng SHA; không chuyển branch của một checkout đang có thay đổi:

```powershell
git clone https://github.com/XuanSang2005/DACN_new.git build/report-integration/DACN_new
git -C build/report-integration/DACN_new checkout --detach 06c7a24836fb2d2fbb7872d019aa5038ae761e31
.\.venv\Scripts\python.exe -X utf8 docs/integrated-report/reproduce_clinic_bridge.py --dacn-root build/report-integration/DACN_new
```

Nếu checkout riêng đã tồn tại ở đúng revision thì bỏ hai lệnh Git. Harness dùng môi trường Python hiện tại của ứng dụng; không cần Node, PostgreSQL, Ollama hoặc credential. Nó kiểm SHA, đọc bảy source files, ghi source hashes/input/result/sidecar/manifest ở `build/integrated-report-evidence/`. Không sửa dữ liệu upstream, raw LLM hoặc review history.

## Kiểm bản bàn giao

- XeLaTeX → Biber → XeLaTeX hai lượt qua, **38 trang A4**, 341.107 byte.
- 37/37 bibliography keys được cite; không unresolved citations/references, overfull box, mất glyph hoặc font warning. Sáu font đều nhúng và có Unicode mapping; text không chứa replacement glyph.
- Đã render và xem toàn bộ 38 trang, kiểm riêng sơ đồ tổng thể, contract, năm chi phí và phép tính before/after. Không có bảng/hình chồng lấn hoặc tràn lề.
- Harness chạy qua các assertion của ba input; giữ đủ năm phân hoạch ở preview và ba nghiệm thỏa policy ở before/after. Các số tính tay trong bảng khớp vector/điểm output.
- Kiểm hash xác nhận báo cáo cũ và PDF cũ nguyên byte; không sửa ứng dụng, prompt hoặc fixture P0.

SHA-256 của PDF đã kiểm:

```text
00006833dc385f3ba290c5419c46c8ffe8be81a283c3abfc74eb98b8ff35b011
```

Hash chỉ nhận diện bản PDF local này. Metadata khi biên dịch lại có thể đổi hash dù nội dung không đổi. Không stage PDF, source clone, build logs, ảnh render hoặc JSON kết quả sinh ra.
