# Agritech Development Skill

## Sensor & IoT Data
- Protocols: MQTT for real-time, HTTP for batch
- Edge processing: aggregate at device, send summaries
- Data cadence: soil sensors 15min, weather 5min, cameras on-event
- Offline-first: queue locally, sync when connected

## Geospatial (GIS)
- Standard: GeoJSON for APIs, Shapefile for GIS tools
- EPSG:4326 (WGS84) for storage, reproject for display
- Google Earth Engine: JavaScript API for batch, Python for pipelines
- NDVI formula: (NIR - Red) / (NIR + Red) — range -1 to +1
- Healthy vegetation: NDVI > 0.3, stressed: 0.1-0.3, bare soil: < 0.1

## Computer Vision (Crop/Pest Detection)
- YOLOv8/v12: best for real-time field detection
- Dataset: minimum 500 images per class, balanced
- Augmentation: flip, rotate, brightness — always for field images
- Deployment: ONNX for edge devices (Jetson, RPi)

## Traceability
- Blockchain: Hyperledger Fabric for B2B, Polygon for B2C
- QR standard: GS1 Digital Link
- Minimum trace fields: farm_id, harvest_date, batch_id, geo_point
- Vietnamese compliance: VietGAP, GlobalGAP traceability requirements

## Vietnamese Agritech Market
- Key buyers: VinEco, Lotte Mart, Co.opmart sourcing teams
- Certifications that matter: VietGAP, GlobalGAP, Organic Vietnam
- Mekong Delta: rice, shrimp, fruit — highest digitization opportunity
- Carbon credits: Verra VCS standard, Gold Standard for premium
- Government programs: NTM (Nông Thôn Mới) digital agriculture grants
