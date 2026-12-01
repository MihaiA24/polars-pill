import polars as pl

pd_schema = {
    "event_time": "str",
    "event_type": "str",
    "product_id": "int32",
    "category_id": "int64",
    "category_code": "str",
    "brand": "str",
    "price": "float32",
    "user_id": "int32",
    "user_session": "str",
}

pl_schema = {
    "event_time": pl.String(),
    "event_type": pl.String(),
    "product_id": pl.Int32(),
    "category_id": pl.Int64(),
    "category_code": pl.String(),
    "brand": pl.String(),
    "price": pl.Float32(),
    "user_id": pl.Int32(),
    "user_session": pl.String(),
}

zone_schema = {"LocationID": pl.Int32, "Borough": pl.String, "Zone": pl.String, "service_zone": pl.String}

spark_schema = """
event_time STRING NOT NULL, event_type STRING NOT NULL, product_id INT NOT NULL,
category_id BIGINT NOT NULL, category_code STRING NOT NULL, brand STRING,
price FLOAT NOT NULL, user_id INT NOT NULL, user_session STRING NOT NULL
"""

default_schema = {
    "VendorID": pl.Int16,
    "tpep_pickup_datetime": pl.Datetime(time_unit="ms", time_zone=None),
    "tpep_dropoff_datetime": pl.Datetime(time_unit="ms", time_zone=None),
    "passenger_count": pl.UInt16,
    "trip_distance": pl.Float32,
    "RatecodeID": pl.UInt8,
    "store_and_fwd_flag": pl.String,
    "PULocationID": pl.UInt16,
    "DOLocationID": pl.UInt16,
    "payment_type": pl.UInt8,
    "fare_amount": pl.Float32,
    "extra": pl.Float32,
    "mta_tax": pl.Float32,
    "tip_amount": pl.Float32,
    "tolls_amount": pl.Float32,
    "improvement_surcharge": pl.Float32,
    "total_amount": pl.Float32,
    "congestion_surcharge": pl.Float32,
    "airport_fee": pl.Float32,
}
