# Benchmark retrieval RAGHub: có và không có reranking

Ngày chạy UTC: 2026-11-21T01:33:35.145697+00:00. Deployment: `develop-53fd26b`.

## Kết quả

Trên 32 câu hỏi chẩn đoán, reranker cải thiện thứ hạng của bằng chứng đúng ở 11 câu; 21 câu giữ nguyên MRR, không có câu giảm MRR. Hit@5 giữ nguyên 30/32 câu. Đổi lại, độ trễ retrieval tăng khoảng một giây ở trung vị.

| Chỉ số | Không reranking | Có reranking | Chênh lệch |
|---|---:|---:|---:|
| hit@5 | 93.75% | 93.75% | +0.00 điểm % |
| recall@5 | 84.24% | 88.41% | +4.17 điểm % |
| mrr@5 | 70.16% | 85.94% | +15.78 điểm % |
| ndcg@5 | 71.24% | 83.82% | +12.57 điểm % |
| Retrieval p50 | 45.4 ms | 1140.5 ms | +1095.1 ms |
| Retrieval p95 | 129.7 ms | 1838.8 ms | +1709.1 ms |

Reranker chạy thành công 64/64 lượt bật; không có timeout/fallback hay request lỗi. Kết quả xếp hạng giống nhau giữa hai lần lặp. Mỗi chế độ có 64 quan sát độ trễ, nhưng chỉ có 32 câu hỏi độc lập.

## Phạm vi và phương pháp

- Workspace: **RAGHub**, `1ae44a74-bf01-4cbf-9077-24916c42afb5`; 21 tài liệu READY, 370 chunks.
- Index: `raghub_chunks_1ae44a74bf014cbf907724916c42afb5_v837a52092255`; embedding Gemini `gemini-embedding-2`, 3072 chiều.
- Cùng bộ 32 câu hỏi, cùng index, cùng vector câu hỏi cho hai chế độ. Cloud embedding chỉ được gọi một lần/câu, đặt quota bằng cơ chế runtime; không gọi model chat.
- Dùng trực tiếp retrieval use case của bản đang deploy. Chế độ off bỏ resolver rerank trên object benchmark trong bộ nhớ; không sửa JSON workspace trong database.
- Hai lần lặp, đảo thứ tự on/off bằng seed 71. Warm model trước phép đo để tách thời gian nạp model.
- Cấu hình retrieval: 15 ứng viên mỗi nhánh, RRF k=90, tối đa 5 chunk/tài liệu. Workspace yêu cầu rerank 25 → 5, timeout 10 giây; profile lite_cpu giới hạn thực tế **12 → 5**.
- Model local: `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`, revision `1427fd652930e4ba29e8149678df786c240d8825`, chạy CPU. Relevance gate, adaptive rerank, evidence selection và neighbor expansion đều tắt.
- Latency là retrieval trong process (search, readiness, resolver rerank và inference nếu bật), không gồm HTTP, thời gian gọi embedding hay sinh câu trả lời.
- Embedding đo riêng: p50 228.9 ms, p95 302.4 ms. Không cộng hai số p95 để suy ra p95 end-to-end.
- Warmup model ở process benchmark: 51.4 giây, không tính vào bảng warm latency. Đây là một quan sát cold-start; truy vấn đầu sau khi process chưa nạp model có thể fallback theo timeout.
- Kiểm tra sau đo: corpus hash, active index và cấu hình workspace đều không đổi.

## Độ tin cậy của bộ câu hỏi

Chưa có bộ nhãn chuẩn riêng cho workspace RAGHub. Các câu hỏi được lập từ snapshot tài liệu RAGHub đang READY; evidence là các chunk chứa đầy đủ cụm fact anchors đã chốt trước khi quan sát kết quả retrieval. Không dùng bộ tuyển sinh HaUI của workspace khác. Nhãn được lưu kèm nguyên văn evidence để người dùng review.

## Minh chứng bộ câu hỏi

Bộ đo gồm **32 câu hỏi** (`raghub-001` đến `raghub-032`). Mỗi bản ghi trong `questions.json` lưu câu hỏi, các `evidence_anchors`, ID chunk hỗ trợ, tên tài liệu nguồn và nguyên văn nội dung evidence. Vì vậy có thể đối chiếu độc lập từng kết quả trong bảng bên dưới với bằng chứng gốc, thay vì chỉ dựa vào điểm tổng hợp.

- Nguồn câu hỏi/nhãn rút gọn: `question-spec.json` — SHA-256 `3146911e20942069c040489dc70a03a50b8d2cb77494f267a41f97d9a6a578c2`.
- Hồ sơ evidence đầy đủ: `questions.json` — SHA-256 `6922463bfdffac63393f9f71afbe1a15ae393bb63ce85f1ba5ad8ad89a8bceeb`.
- Kết quả request và ranking theo từng lượt: `results.json`; bảng trích xuất theo câu: `per-question.csv`.

Các checksum trên định danh đúng snapshot bộ câu hỏi/evidence đã dùng cho báo cáo này. Khi chạy lại trên corpus mới, cần review lại evidence và cập nhật checksum trước khi so sánh xu hướng.

**Đây là benchmark chẩn đoán với nhãn draft, không phải release gate.** Nhãn có thể chưa bao quát mọi đoạn diễn đạt tương đương. Recall@5 đo độ phủ các chunk đã liệt kê, không đo tỷ lệ sự thật trong câu trả lời; một số câu có nhiều chunk thay thế nên recall không nhất thiết đạt 100% dù đã đủ bằng chứng trả lời.

Không đo faithfulness, độ đúng của câu trả lời do LLM sinh, từ chối câu ngoài phạm vi, multi-turn hay hành vi khi tải đồng thời. Kết quả không so trực tiếp với benchmark HaUI trước đây vì khác corpus và bộ câu hỏi.

Bootstrap ghép cặp theo 32 câu (4.000 mẫu, seed 71): MRR tăng 15.78 điểm %, khoảng 95% [7.45; 24.48]. Khoảng này chỉ mô tả tập draft, không khắc phục sai lệch nhãn hay chứng minh chất lượng trên câu hỏi ngoài bộ đo.

## Kết quả từng câu

| ID | Câu hỏi | MRR không rerank | MRR có rerank |
|---|---|---:|---:|
| raghub-001 | Tôi có tự đăng ký tài khoản RAGHub từ màn hình đăng nhập được không? | 1.000 | 1.000 |
| raghub-002 | Access token và phiên refresh mặc định tồn tại bao lâu? | 1.000 | 1.000 |
| raghub-003 | Mật khẩu của tài khoản Owner tạo qua setup phải dài bao nhiêu ký tự? | 1.000 | 1.000 |
| raghub-004 | Đổi mật khẩu xong thì các phiên đăng nhập cũ có còn dùng được không? | 1.000 | 1.000 |
| raghub-005 | Người có role WORKSPACE_ADMIN có tự nhìn thấy tất cả workspace không? | 0.333 | 0.333 |
| raghub-006 | Muốn gán và sửa quyền thành viên trong workspace thì cần quyền nào? | 0.500 | 1.000 |
| raghub-007 | RAGHub đang chia mỗi chunk bao nhiêu token và overlap bao nhiêu? | 0.333 | 1.000 |
| raghub-008 | Một PDF tối đa bao nhiêu trang và được OCR nhiều nhất bao nhiêu trang? | 1.000 | 1.000 |
| raghub-009 | File Excel được phép có tối đa bao nhiêu sheet và bao nhiêu ô dữ liệu? | 0.500 | 1.000 |
| raghub-010 | Tại sao nút tải tài liệu lên bị khóa khi workspace chưa chọn model embedding? | 1.000 | 1.000 |
| raghub-011 | Sau khi upload, tài liệu đi qua những trạng thái nào trước khi sẵn sàng để chat? | 0.000 | 0.000 |
| raghub-012 | Nguồn trích dẫn trong câu trả lời do backend quản lý hay do model tự tạo? | 0.250 | 1.000 |
| raghub-013 | Một stream SSE chat thành công gửi các loại sự kiện theo thứ tự nào? | 1.000 | 1.000 |
| raghub-014 | Chatbot còn ở trạng thái bản nháp có thử chat nội bộ được không? | 1.000 | 1.000 |
| raghub-015 | Origin cho widget có cho phép wildcard hoặc URL có đường dẫn không, và giới hạn bao nhiêu website? | 1.000 | 1.000 |
| raghub-016 | Reload trang rồi có đọc lại raw embed key từ database được không? | 0.500 | 1.000 |
| raghub-017 | Trong RAGHub thì PostgreSQL, MinIO, Elasticsearch và Redis lưu những loại dữ liệu nào? | 1.000 | 1.000 |
| raghub-018 | Mất PROVIDER_MASTER_KEY có ảnh hưởng gì đến các API key đã lưu? | 0.500 | 1.000 |
| raghub-019 | Health ready đã xanh thì có chắc worker, Ollama và SMTP đều hoạt động không? | 1.000 | 1.000 |
| raghub-020 | Bật OCR cần image hỗ trợ ngôn ngữ nào và giới hạn xử lý mấy trang? | 1.000 | 1.000 |
| raghub-021 | Trong lúc đổi embedding model và xây index mới, hệ thống có giữ index cũ để chat không? | 0.250 | 0.333 |
| raghub-022 | Hai embedding model có cùng dimension thì có chắc không cần reindex không? | 0.200 | 0.333 |
| raghub-023 | Một bản backup RAGHub gồm những dump và archive nào? | 1.000 | 1.000 |
| raghub-024 | Nếu đang bật OCR thì trước khi backup có cần dừng worker-ocr riêng không? | 0.250 | 0.500 |
| raghub-025 | APP_SECRET_KEY và PROVIDER_MASTER_KEY có nên dùng cùng một giá trị không? | 0.000 | 0.000 |
| raghub-026 | Provider Connection và Model Registry khác nhau ở chỗ nào? | 0.500 | 1.000 |
| raghub-027 | Muốn đổi embedding model của workspace thì model và connection phải ở trạng thái nào? | 0.333 | 1.000 |
| raghub-028 | Model mặc định khi chạy ollama-init được lấy từ biến cấu hình nào? | 1.000 | 1.000 |
| raghub-029 | Nguyễn Mạnh Thi có thuộc nhóm DoubleT thực hiện RAGHub không? | 1.000 | 1.000 |
| raghub-030 | Cố vấn của dự án là ai và có nên liệt kê người cố vấn như developer không? | 1.000 | 1.000 |
| raghub-031 | Ai là backend developer hoặc trưởng nhóm RAGHub, tài liệu đã công bố chưa? | 1.000 | 1.000 |
| raghub-032 | RAGHub tham gia chương trình nào, có thể suy ra dự án đã đạt giải từ thông tin đó không? | 1.000 | 1.000 |

Hai câu chưa tìm được evidence đã gán trong top 5 ở cả hai chế độ:

- `raghub-011`: chuỗi trạng thái ingestion sau upload.
- `raghub-025`: phân biệt APP_SECRET_KEY và PROVIDER_MASTER_KEY.

Reranking cải thiện vị trí trong tập ứng viên, nhưng không bảo đảm lấy lại bằng chứng đã bị mất trước bước rerank. Cần review nhãn và top candidates của hai câu này trước khi điều chỉnh retrieval.

## Artifacts

- `results.json`: cấu hình, nhãn chốt trước run, evidence, từng request, timings và kiểm tra sau đo.
- `questions.json`: bộ câu hỏi và bằng chứng để review hoặc chạy lại.
- `analysis.json`: thống kê ghép cặp và tính ổn định giữa lần lặp.
- `per-question.csv`: kết quả từng câu.
- `run_benchmark.py`: runner dùng trong API image, không thay đổi cấu hình workspace.

Bộ spec đầu vào nằm trong artifact `question-spec.json`. Để chạy lại, copy spec vào `/tmp/raghub-benchmark-spec.json` trong API container và chạy runner với `PYTHONPATH=/app`; kết quả ghi vào `/tmp/raghub-paired-benchmark.json`. Runner hiện ghim workspace UUID của lần đo này. Lần chạy lại sẽ tạo nhãn theo corpus mới nếu corpus thay đổi; muốn so sánh lâu dài cần dùng nhãn đã review và kiểm tra corpus hash.

Giữ reranking khi ưu tiên thứ hạng bằng chứng và chấp nhận thêm khoảng 1 giây retrieval. Nếu ưu tiên độ trễ, baseline hiện cũng đạt cùng Hit@5. Không thay đổi cấu hình production trong lượt benchmark này.
