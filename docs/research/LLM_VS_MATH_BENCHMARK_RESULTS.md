# Kết quả benchmark mẫu: LLM và tối ưu toán học

Ngày chạy: 30/11/2026. Đây là **benchmark mẫu có giới hạn**, theo yêu cầu giữ lượng inference khoảng 50 prompt và dừng nếu GPU nóng. Kết quả không đại diện cho toàn bộ corpus 36 ca và không phải đánh giá ngữ nghĩa.

## Phạm vi đã chạy

Corpus `quantum-v1` được đóng băng gồm 36 ca lõi và 6 ca chẩn đoán không khả thi. Sáu ca development, sáu validation và 24 test được chia cân bằng theo cỡ và họ ca. Toàn bộ nội dung là `PREPARED_FIXTURE`; không phải đặc tả do chuyên gia độc lập viết. Witness trong corpus chỉ chứng minh có ít nhất một cách chia thỏa hard rules, không phải nhãn đúng hay nghiệm tối ưu. Không có semantic reference labels.

Trong lượt thực nghiệm này:

- Chạy đủ sáu ca development: L1 một lần/case, L5 một episode/case, seed và CP-SAT một giây/case; oracle exhaustive ở các ca có tối đa tám component.
- Chọn trước khi inference hai test case: `QBM-F1-N06` (6 component, có exact oracle) và `QBM-F5-N50` (50 component, hard-rule closure). Chạy cả hai hướng LLM trên cùng sơ đồ khi nhiệt độ cho phép, cùng seed và CP-SAT ở hạn mức 1/5/15 giây.
- Không chạy validation, 22 test còn lại hoặc sáu diagnostic. L5 của ca 50 component bị hủy trước khi gửi prompt vì GPU chạm ngưỡng dừng.
- Không lặp lại cùng case; không có kiểm định thống kê hoặc tuyên bố độ ổn định.

Các nguồn và kết quả có provenance như sau:

| Đầu ra | Provenance | Cách hiểu |
|---|---|---|
| Requirement text, component scope, ISO allocation, edge mode/weight, store policy và hard rule | `PREPARED_FIXTURE` | Input tổng hợp từ generator; không phải kết quả LLM hay nhãn chuyên gia |
| Witness groups | `PREPARED_FIXTURE` | Chỉ là chứng minh khả thi; không gửi vào prompt |
| Nhóm Quantum, rationale, trade-off và `evidence_ids` | `LLM_PROPOSAL` | Payload do `qwen3:4b` trả về trực tiếp qua Ollama |
| Kiểm ID, coverage, hard constraints, canonical partition, vector chi phí và J | `DETERMINISTIC_TRANSFORMATION` | Tính sau khi nhận payload; không tin score do model tự viết |
| Weights `(3,6,1,2,2)`, `WEIGHTED`, prompt focus, split và ngưỡng dừng 82°C | `ARCHITECTURAL_POLICY` | Cấu hình đóng băng cho lượt này; 82°C là stop cap của lần chạy, không phải giới hạn nhà sản xuất |
| Human approval/correction hoặc semantic gold labels | Không có | Chưa có reviewer decision; không tạo nhãn giả |

## Cấu hình và lưu vết

- Model thật: `qwen3:4b`, digest `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`, lượng tử hóa `Q4_K_M`, Ollama `0.40.18`, prompt `STUDIO-QUANTUM-PARTITION@3`.
- Máy: Windows 11, Python 3.13.13, OR-Tools `9.15.6755`, NVIDIA GeForce RTX 3060 Laptop GPU, 6 GiB VRAM.
- Objective: \(J=3S+6D+A+2C+2M\), với `S` là SYNC cut, `D` là chi phí tách kho, `A` là ASYNC giữ nội bộ, `C` là characteristic spread, `M` là characteristic mix. SYNC thường là chi phí mềm; chỉ `LOCAL_TRANSACTION`, `KEEP_SHARED` và `KEEP_APART` là hard rules.
- Corpus SHA-256: `9b29f5d055ce668b2f20a54fd6aeac2afb092e1d32cbda10966d73b796847436`. Xem [manifest](../../benchmarks/quantum-v1/manifest.json), [36 input](../../benchmarks/quantum-v1/cases.jsonl), [6 diagnostics](../../benchmarks/quantum-v1/diagnostics.jsonl), [generator](../../eqcr/studio_benchmark_cases.py) và [oracle độc lập](../../eqcr/studio_benchmark_oracle.py).
- Run development: `runs/quantum-studio/benchmarks/quantum-v1-20261130T140507Z-03123539`.
- Run test mẫu: `runs/quantum-studio/benchmarks/quantum-v1-20261130T142247Z-ffaee667`.
- Hai thư mục `runs/` là artifacts local, không đưa vào Git. Chúng chứa request/response thô, hash, model/stage metadata, candidate, CP-SAT attempts, episode rows, summary và GPU telemetry. Tên run cùng corpus hash trong tài liệu giúp đối chiếu bản local đã chạy.

## Kết quả development

Sáu ca này dùng để đo khả năng chạy và chi phí recipe; chúng không phải held-out test.

| Phương pháp | Episodes | Model calls | Hard-feasible candidates | Episode có ít nhất một phương án hợp lệ | Median thời gian/episode | Output token |
|---|---:|---:|---:|---:|---:|---:|
| L1: một call | 6 | 6 | 3/6 | 3/6 | 20,48 s | 3.396 |
| L5: recipe hiện hành, tối đa năm call | 6 | 30 | 25/30 | 6/6 | 63,25 s | 11.380 |

L5 tạo tổng cộng 8 phương án riêng trong sáu pool episode; không episode nào đạt ba phương án riêng. Duplicate rate gộp theo từng episode là \((25-8)/25=68\%\). Không lấy 30 call hay sáu episode làm mẫu độc lập để tuyên bố chất lượng tổng quát. CP-SAT và seed có nghiệm khả thi ở cả sáu case; ba case nhỏ có exact oracle. Bảng per-method và mọi status nằm trong raw run summary.

## Test mẫu đã quan sát

### `QBM-F1-N06`: 6 component, oracle exhaustive

Oracle độc lập duyệt 203 phân hoạch, xác định 151 phân hoạch khả thi, J tối ưu là 8 với vector `(0,0,0,2,2)`. Seed và CP-SAT ở cả 1/5/15 giây đều đạt J=8; các status CP-SAT là `OPTIMAL`.

| Phương pháp | J tốt nhất | Vector `(S,D,A,C,M)` | Gap tới exact optimum |
|---|---:|---|---:|
| L1, một candidate | 14 | `(1,0,3,2,2)` | 6 |
| L5, ba candidate hợp lệ trong bốn proposal | 13 | `(3,0,0,1,1)` | 5 |
| Seed / CP-SAT 1/5/15 giây | 8 | `(0,0,0,2,2)` | 0 |

Một proposal L5 thứ tư bị checker loại vì vi phạm `KEEP_APART` giữa `C01` và `C04`. Ba proposal còn lại là ba phân hoạch riêng. Trong pool này, L5 chạm một trong ba global Pareto cost vectors của oracle; L1 không chạm vector Pareto toàn cục. Đây là coverage trên một case fixture, không phải chất lượng ngữ nghĩa.

### `QBM-F5-N50`: 50 component, CP-SAT có certificate

| Phương pháp | J tốt nhất | Vector `(S,D,A,C,M)` | Gap tới CP-SAT primary optimum |
|---|---:|---|---:|
| L1, một candidate | 59 | `(5,2,0,10,6)` | 36 |
| Seed | 23 | `(1,2,0,2,2)` | 0 |
| CP-SAT 1/5/15 giây | 23 | `(1,2,0,2,2)` | 0 |

CP-SAT báo `OPTIMAL` cho primary weighted objective ở cả ba hạn mức; pipeline tính lại vector ứng viên bằng Python và independent checker cũng xác nhận hard feasibility/cost vector. Gap 36 dùng nghiệm objective có certificate của CP-SAT trong mô hình đã mã hóa, **không phải** oracle exhaustive 50 component. Không lấy bound mã hóa radix làm scalar gap.

L5 cho `QBM-F5-N50` bị hủy trước prompt vì nhiệt độ đạt ngưỡng dừng. Ca này không có L5 output và không bị tính là lỗi nội dung của model.

## Kiểm tra căn cứ và giới hạn giải thích

Trong test mẫu, mọi `evidence_id` trả về đều tồn tại trong source catalog: 2/2 candidate L1 và 4/4 payload L5. Đây chỉ là kiểm tra ID có tồn tại, không chứng minh rationale được nguồn hỗ trợ.

Kiểm tra nguồn sau lượt inference cho thấy rationale L1 của case N50 nói NFR-01 áp dụng cho “all components”, trong khi allocation của input chỉ bao gồm 34/50 component. Đây là một mâu thuẫn cụ thể có thể kiểm trực tiếp trên fixture, không phải nhãn expert, không đưa thành precision/recall hoặc semantic accuracy. Nó minh họa vì sao citation có thật và group hard-feasible vẫn chưa đủ xác nhận lời giải thích.

Không có reviewer nào approve/correct proposal trong benchmark này. Vì vậy các nhóm LLM luôn là `REVIEW_REQUIRED`; các điểm J không được diễn giải thành kiến trúc production tốt hơn.

## Nhiệt độ và số prompt

Benchmark dùng tổng cộng **44 API request**: 42 prompt sinh ứng viên và hai warm-up. Development pilot chạy trước khi có sampling nhiệt độ nên nhiệt của pilot là `NOT_MEASURED`. Ở test run, `nvidia-smi` lấy 23 mẫu cách nhau 5 giây trong 107 giây: GPU từ 55°C lên stop cap 82°C, VRAM khoảng 4,2 GiB, không lỗi cảm biến. Runner dừng xếp lịch, ghi `QBM-F5-N50-llm5-r01` là `CANCELLED_BY_GPU_THERMAL_CAP` với 0 prompt. Một HTTP request đang chạy được phép trả xong; runner không gửi stage kế tiếp hay task mới sau khi nhận ngưỡng. Sau khi GPU nhàn, spot check ghi 51°C, 0% utilization và 0 MiB memory. Không chạy thêm LLM sau đó.

## Kết luận trong phạm vi mẫu

Trên cùng typed input, LLM trực tiếp tạo được các cấu trúc nhóm riêng và một số proposal bị bộ kiểm hard rules loại. Tuy nhiên, trong test nhỏ nó để gap J=5–6 ở case có exact oracle; ở case lớn, L1 cách 36 điểm so với CP-SAT primary optimum đã chứng minh. Recipe L5 đạt ba phương án khác nhau ở một ca 6 component sau bốn call, nhưng không đo được L5 cho case 50 do stop nhiệt.

Kết quả chỉ minh họa pipeline và trade-off trên hai input fixture đã chọn. Chưa chạy đủ held-out test, chưa chạy validation/diagnostics, chỉ có một lượt mỗi case và không có nhãn ngữ nghĩa độc lập. Vì vậy không báo semantic accuracy, generalization, human-review benefit hoặc độ ổn định giữa các lần chạy. CP-SAT certificate chỉ nói về hàm mục tiêu/constraints đã khai báo; nó không xác nhận trọng số J phản ánh chất lượng kiến trúc ngoài đời.

Benchmark plan có nguồn phương pháp và các lệnh triển khai ở [LLM_VS_MATH_BENCHMARK_PLAN.md](LLM_VS_MATH_BENCHMARK_PLAN.md). Regression và CI của thay đổi được ghi ở [GitHub publish log](../development/GITHUB_PUBLISH_LOG.md) sau khi commit/push.
