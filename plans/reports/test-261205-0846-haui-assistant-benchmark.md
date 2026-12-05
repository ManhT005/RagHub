# Benchmark truy xuất HaUI Assistant ngày 05/12/2026

Đã đo 200 lượt truy xuất trên deployment `develop-dac5b4d`: 100 câu theo cấu hình hiện hành và cùng 100 câu khi tắt rerank trong tiến trình benchmark. Index live có 52 tài liệu, 1.332 chunk và đủ 75 UUID bằng chứng. Reranker hiện hành là `mmarco-minilm-reranker` với 30 ứng viên, top 5 và timeout 20 giây.

Điểm chất lượng tính trên 90 câu có nhãn bằng chứng nháp. Hai lượt của mỗi câu dùng chung embedding. Độ trễ bên dưới đo từ lúc gọi retrieval với vector đã chuẩn bị sẵn.

| Chỉ số | Tắt rerank | Cấu hình hiện hành | Chênh lệch |
| --- | ---: | ---: | ---: |
| Hit@5 | 41,11% | 72,22% | +31,11 điểm % |
| Recall@5 | 41,11% | 71,11% | +30,00 điểm % |
| MRR@5 | 23,89% | 59,30% | +35,41 điểm % |
| nDCG@5 | 28,15% | 61,98% | +33,83 điểm % |
| Retrieval p50 | 46,9 ms | 9.036,4 ms | +8.989,5 ms |
| Retrieval p95 | 126,7 ms | 10.091,0 ms | +9.964,3 ms |

Hit@5 tăng từ 37/90 lên 65/90. MRR@5 tăng ở 47 câu, giảm ở 7 câu và giữ nguyên ở 36 câu. Cả 100 lượt rerank trả `OK`, 0 fallback và 0 lỗi trong 200 lượt. P95 của riêng bước tạo embedding là 250,7 ms.

| Nhóm | Câu có nhãn | Hit@5 tắt | Hit@5 hiện hành | MRR@5 tắt | MRR@5 hiện hành |
| --- | ---: | ---: | ---: | ---: | ---: |
| Holdout | 27 | 37,04% | 66,67% | 17,65% | 57,72% |
| Tuyển sinh 2026 | 30 | 53,33% | 80,00% | 28,44% | 64,72% |
| Chương trình và đợt bổ sung | 30 | 46,67% | 66,67% | 28,78% | 59,00% |
| Điểm chuẩn và tuyển sinh các năm | 30 | 23,33% | 70,00% | 14,44% | 54,17% |

## Phân tích

- Cấu hình hiện hành vẫn trượt 25/90 câu theo UUID đã gắn nhãn. Holdout trượt 9/27 câu.
- Câu `haui-100-033` hỏi lệ phí đợt 2 năm 2026 nhưng kết quả đầu là thông báo đợt 2 năm 2025. Nên ưu tiên metadata năm và đợt khi câu hỏi ghi rõ.
- Câu `haui-100-018` bị tính trượt theo UUID dù một tài liệu khác trong top 5 chứa đúng công thức. Cần rà và bổ sung bằng chứng tương đương trước khi dùng điểm làm mốc chính thức.
- P95 trên VPS là 10,09 giây khi bật rerank. Nên thử giới hạn 12–20 ứng viên trên tập calibration và đo cả Hit@5 lẫn p95 trước khi chọn cấu hình.
- Cả 10 câu thiếu thông tin đều nhận context ở hai chế độ. Hành vi hỏi lại, từ chối và độ đúng của câu trả lời cần được đo ở bước sinh câu trả lời.

[Kết quả từng lượt và UUID trả về](../../artifacts/haui-assistant-100-261205.json).
