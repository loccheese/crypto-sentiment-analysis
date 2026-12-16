# syntax=docker/dockerfile:1
# Flink 1.20 with the Kafka connector, which Redpanda speaks.
FROM flink:1.20
ADD --chmod=644 https://repo.maven.apache.org/maven2/org/apache/flink/flink-sql-connector-kafka/3.4.0-1.20/flink-sql-connector-kafka-3.4.0-1.20.jar /opt/flink/lib/
