# Bộ benchmark HaUI Assistant — 100 câu

Bộ này dùng snapshot ngày 04/12/2026 của workspace HaUI Assistant, gồm 52 tài liệu và
1.332 chunk. `manifest.json` ghi workspace, index và checksum của snapshot.
Có 90 câu có đáp án theo tài liệu và 10 tình huống cần hỏi lại hoặc thiếu dữ liệu.
Tập `calibration` có 70 câu, tập `holdout` có 30 câu. Dùng tập calibration để
chỉnh cấu hình rồi đo trên holdout.

- [questions.json](questions.json): câu hỏi, đáp án kỳ vọng, tên tài liệu và trạng thái duyệt.
- [evidence-map.json](evidence-map.json): ánh xạ ID câu có đáp án đến UUID chunk của snapshot.
- [manifest.json](manifest.json): revision bộ câu hỏi và thông tin corpus.

Chạy từ thư mục `backend/` với UUID tổ chức sở hữu workspace. Ví dụ dưới đây
chạy tập holdout. Khi tinh chỉnh, đổi `holdout` thành `calibration` ở cả lệnh lọc
và tên output, rồi khóa cấu hình trước khi chạy holdout.

```bash
qa_file=$(mktemp)
jq '[.[] | select(.split == "holdout")]' \
  tests/fixtures/benchmark/haui_active_v1/questions.json > "$qa_file"
python3 scripts/run_retrieval_ablation.py \
  --organization-id <organization-uuid> \
  --workspace-id 76aa2470-9b82-4572-a8e5-a20023e9ea66 \
  --qa "$qa_file" \
  --evidence-map tests/fixtures/benchmark/haui_active_v1/evidence-map.json \
  --out ../artifacts/haui-assistant-100-holdout-retrieval.json
```

Runner chỉ tra evidence theo ID câu đang chạy, nên có thể dùng map đầy đủ cho cả hai tập.

Đối chiếu UUID với index hiện tại trước khi chạy. Nếu workspace đã lập chỉ mục
lại hoặc thay tài liệu, cần ánh xạ lại bằng chứng. Nhãn đang ở trạng thái nháp
và cần người có chuyên môn xác nhận trước khi dùng cho release gate. Các chỉ số
retrieval của runner tính trên câu có đáp án. Dùng trường `expected_behavior`
để rà riêng cách chatbot xử lý 10 câu còn lại.
