# Benchmark retrieval với ViRE EduCoQA

EduCoQA là benchmark ngoài dành cho truy vấn tư vấn giáo dục tiếng Việt. Benchmark này
được dùng để so sánh thuật toán retrieval; nó **không thay thế** bộ HaUI Golden dùng làm
release gate theo dữ liệu và cấu hình triển khai thực tế của RagHub.

## Giấy phép

EduCoQA dùng giấy phép [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/).
Chỉ chạy benchmark sau khi đã xác nhận mục đích sử dụng phù hợp, đặc biệt không dùng dữ
liệu cho mục đích thương mại. Mã nguồn ViRE dùng giấy phép MIT.

## Chuẩn bị ViRE đã pin

```bash
git clone https://github.com/longstnguyen/ViRE.git /tmp/vire
git -C /tmp/vire checkout 60ea7155134eaa426ab1d0a82d2bbbf327d1b470
python3.12 -m venv /tmp/vire/.venv
/tmp/vire/.venv/bin/pip install \
  -c backend/benchmarks/educoqa-vire-constraints.txt \
  -e '/tmp/vire[all]'
```

Runner từ chối chạy nếu checkout ViRE có thay đổi tracked, revision hoặc SHA-256 của
`data/EduCoQA.csv` khác với
[manifest benchmark](../backend/benchmarks/educoqa-vire.json). Dataset không được chép
vào fixture của RagHub.

## Chạy benchmark

Baseline BM25 không cần model embedding:

```bash
python backend/scripts/run_educoqa_benchmark.py \
  --vire-dir /tmp/vire \
  --vire-python /tmp/vire/.venv/bin/python \
  --output-dir artifacts/educoqa-vire \
  --methods bm25 \
  --accept-noncommercial-license
```

So sánh BM25, dense và hybrid với model mặc định `intfloat/multilingual-e5-large`:

```bash
python backend/scripts/run_educoqa_benchmark.py \
  --vire-dir /tmp/vire \
  --vire-python /tmp/vire/.venv/bin/python \
  --output-dir artifacts/educoqa-vire \
  --methods bm25,dense,hybrid \
  --accept-noncommercial-license
```

Runner dùng cap tối đa 1.000 dòng, seed 42, `prefer-unique`, dedup và các mốc K
`1,10,20`; EduCoQA ở revision đang pin thực tế có 511 hàng. Các cờ tiền xử lý bám theo
`scripts/eval_full.sh` của revision ViRE đã pin;
không thêm normalization ngoài protocol công bố. Hybrid mặc định là score fusion với
α=0,7. Có thể kiểm tra lệnh mà không chạy model bằng `--dry-run`.

## Đọc kết quả

- `report.md`: bảng P@1, Recall@10, MRR@10, nDCG@10 và Recall@20.
- `summary.json`: revision, checksum, cấu hình, lệnh đầy đủ và metrics máy đọc được.
- `runs/<execution-id>/<method>/run.log`: log riêng của từng phương pháp.
- `runs/<execution-id>/<method>/**/errors/fail@20.csv`: truy vấn lỗi để phân tích định tính.

ViRE còn ghi `sampled.csv` và các file error chứa nội dung từ EduCoQA. Đây là dữ liệu
CC BY-NC 4.0: không đưa artifact lên production hoặc commit vào kho phân phối nếu chưa
đảm bảo điều kiện giấy phép và attribution. Mỗi lần chạy dùng execution ID riêng để
không trộn metrics cũ; `status.json` cho biết lần chạy mới nhất thành công hay thất bại.

Theo công bố ViRE, mốc tham khảo trên EduCoQA là MRR@10 23,09% cho BM25, 34,22% cho
dense tốt nhất và 35,24% cho hybrid tốt nhất. Chỉ so sánh kết quả khi dataset, sample,
model và protocol khớp. `summary.json` lưu cả phiên bản Python và các thư viện retrieval
vì ViRE chưa cung cấp lockfile; sai khác dependency có thể làm lệch tie-breaking. Không
gộp điểm EduCoQA với điểm HaUI thành một con số chung.
