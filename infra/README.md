# infra

Đặt `docker-compose.yml` ở đây: Redpanda, Flink 1.20 (JobManager + TaskManager).

Topic cần tạo (tên trùng tên file trong `contracts/`):

| Topic | Producer | Consumer |
|---|---|---|
| `trades_raw` | price_collector | flink_job |
| `candles_1m` | flink_job | sqlite_writer |
| `news_raw` | news_collector | sentiment |
| `news_scored` | sentiment | sqlite_writer |

## TODO
- [ ] `docker compose up` dựng được Redpanda, tạo đủ 4 topic
- [ ] Minh chứng Producer gửi / Consumer nhận bản ghi thật (ảnh chụp hoặc log → `docs/evidence/`)
