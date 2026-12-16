# infra

Redpanda (1 broker), Redpanda Console và bước tạo 4 topic. Flink sẽ được thêm vào đây sau.

## Chạy

Cần Docker Desktop.

```
docker compose -f infra/docker-compose.yml up -d     # bật
docker compose -f infra/docker-compose.yml ps        # xem trạng thái
docker compose -f infra/docker-compose.yml down      # tắt, giữ dữ liệu
```

- Kafka từ máy (shipper): `localhost:19092` · từ container khác (Flink): `redpanda-0:9092`
- Console: http://localhost:8080

| Topic | Producer | Consumer | Giữ dữ liệu |
|---|---|---|---|
| `trades_raw` | price_collector (qua shipper) | flink_job | 7 ngày |
| `candles_1m` | flink_job | sqlite_writer | 30 ngày |
| `news_raw` | news_collector (qua shipper) | sentiment | không xóa |
| `news_scored` | sentiment | sqlite_writer | không xóa |

Xem vài bản ghi (Consumer):

```
docker exec redpanda-0 rpk topic consume news_raw -n 3
```

Gửi dữ liệu của hai collector vào topic (chạy khi Redpanda đang bật, Ctrl+C để dừng):

```
python src/shipper/ship.py
```

Shipper nhớ đã gửi tới đâu trong `data/shipper_offsets.json`, nên tắt bật lại không gửi trùng; phần ghi lúc Redpanda tắt được gửi bù khi bật lại. Xóa file đó để gửi lại từ đầu.
