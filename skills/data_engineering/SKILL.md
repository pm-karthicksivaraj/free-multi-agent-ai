# Data Engineering Skill

## Pipeline Design
- Idempotent by default — safe to re-run
- Partition data by date for all large tables
- Checkpoint intermediate results for long pipelines
- Dead letter queue for failed records

## Python ETL
- Use Polars over Pandas for > 1M rows (10x faster)
- Batch inserts: never row-by-row
- Use generators for memory-efficient streaming
- Always profile before optimizing

## PostgreSQL / Aurora
- Explain Analyze before every new query in prod
- Partial indexes for filtered queries
- BRIN indexes for time-series data
- Vacuum + Analyze schedule: daily for hot tables

## Data Quality
- Validate schema on ingest (Great Expectations / Pydantic)
- Null checks on all non-nullable business fields
- Referential integrity checks before load
- Row count reconciliation source vs destination

## Airflow / Scheduling
- Atomic tasks — one task, one responsibility
- Retry: 3 attempts, 5-minute backoff
- SLA alerts for business-critical pipelines
- Never use PythonOperator for heavy work — use DockerOperator

## Storage
- Parquet for analytics (columnar, compressed)
- Delta Lake / Iceberg for ACID on data lake
- Partition pruning: always filter on partition key first
- Archive data > 2 years to S3 Glacier

## Agritech Specific
- Time-series: TimescaleDB or InfluxDB for sensor data
- Geospatial: PostGIS + GeoJSON standard
- Satellite data: Cloud-Optimised GeoTIFF (COG) format
- NDVI, NDWI index calculations: always include metadata
