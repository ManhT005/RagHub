# EduCoQA retrieval benchmark

- ViRE revision: `60ea7155134eaa426ab1d0a82d2bbbf327d1b470`
- Dataset SHA-256: `61160c0482ef211471acbd8bee3aacbc636867e6e2b210707f33a0b4b5e20ac4`
- Dữ liệu thực tế: 511 hàng (cap 1000, seed 42)
- License: CC BY-NC 4.0 — chỉ dùng phi thương mại
- Python: 3.12.16
- Nguồn: https://github.com/longstnguyen/ViRE.git
- Bài báo: https://aclanthology.org/2026.findings-eacl.110/

| Method | P@1 | Recall@10 | MRR@10 | nDCG@10 | Recall@20 |
|---|---:|---:|---:|---:|---:|
| bm25 | 15.85% | 47.55% | 24.98% | 30.34% | 59.88% |
| dense | 23.87% | 53.82% | 32.69% | 37.71% | 65.56% |
| hybrid | 25.24% | 60.47% | 35.24% | 41.19% | 70.06% |

> MRR@10 BM25 công bố: 23.09%; lần chạy này chênh +1.89 điểm phần trăm. ViRE chưa có lockfile nên cần đọc cùng metadata dependency trước khi kết luận.

Kết quả này là benchmark retrieval bên ngoài, không thay thế release gate HaUI.
