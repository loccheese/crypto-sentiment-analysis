# Đối chiếu Thực nghiệm Tài chính TRƯỚC và SAU khi Mở rộng Lịch sử Kraken (Mục 3)

- **Thời điểm đối chiếu**: `2026-12-22 05:58:05 UTC`
- **Cam kết phương pháp luận**: Giữ nguyên 100% quy tắc ghép giá zero-look-ahead (src/analytics/alignment.py), Bootstrap phân cụm theo bài báo, và hiệu chỉnh đa kiểm định Holm — chỉ mở rộng lịch sử nến 1 phút thật từ Kraken public/Trades.
- **Bản lưu kết quả gốc (Trước mở rộng)**: `docs/evidence/snapshot_before_backfill_expansion/`.

## 1. So sánh độ phủ mẫu theo từng đồng coin (Trước → Sau)

| Coin | Tổng cặp text-verified | Khớp `+15m` (Trước → Sau) | Khớp `+60m` (Trước → Sau) | Đủ `Vol Ratio ±15m` (Trước → Sau) | Phân loại cỡ mẫu (Trước → Sau) |
| :--- | ---: | ---: | ---: | ---: | :--- |
| `BTC` | 115 | 61 → **111** | 47 → **109** | 49 → **111** | Đạt ngưỡng tối thiểu (N>=30) → **Đạt ngưỡng tối thiểu (N>=30)** |
| `ETH` | 66 | 35 → **66** | 28 → **66** | 28 → **66** | Đạt ngưỡng tối thiểu (N>=30) → **Đạt ngưỡng tối thiểu (N>=30)** |
| `SOL` | 44 | 11 → **44** | 8 → **44** | 8 → **44** | Thăm dò (N=11 < 30) → **Đạt ngưỡng tối thiểu (N>=30)** |
| `XRP` | 41 | 12 → **41** | 7 → **41** | 7 → **41** | Thăm dò (N=12 < 30) → **Đạt ngưỡng tối thiểu (N>=30)** |
| `HYPE` | 41 | 6 → **41** | 5 → **41** | 5 → **41** | Thăm dò (N=6 < 30) → **Đạt ngưỡng tối thiểu (N>=30)** |

## 2. So sánh các chỉ tiêu định lượng & kiểm định chính (Trước → Sau)

| Chỉ tiêu | Trước mở rộng (Giới hạn 10 ngày / 18 cửa sổ) | Sau mở rộng (Toàn bộ lịch sử Kraken `public/Trades`) |
| :--- | :--- | :--- |
| Tổng nến 1 phút Kraken trong SQLite | `17,594` | **`49,768`** |
| Mẫu khớp `+15m` (text-verified) | `125/307` (40.7%) | **`303/307` (98.7%)** |
| Mẫu đủ `Volume Ratio ±15m` | `97/307` (31.6%) | **`303/307` (98.7%)** |
| Chênh lệch `Pos − Neg` (+15m, Bootstrap 95% CI) | `+0.1236%` (`[+0.0025%, +0.2481%]`) | **`-0.0021%` (`[-0.1078%, +0.1015%]`)** |
| Số kiểm định đạt `p_Holm < 0.05` | `0/13` | **`0/13`** |
| Trung vị `Volume Ratio ±15m` | `1.1028x` | **`1.0351x`** |
| Kiểm định thiên lệch ngày đăng (Mann–Whitney `p`) | `0.0` | **`0.523569`** |
| Số mẫu không chồng lấn cho Đối chứng ML | `83` | **`286`** |
