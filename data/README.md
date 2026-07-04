# Dataset

This project uses the [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) (2016–2018).

The raw CSVs are not committed to this repo (they total ~120MB). To run the ingestion pipeline locally:

1. Download the dataset from Kaggle (link above).
2. Extract the CSVs into this `data/` folder so it contains:
   - `olist_customers_dataset.csv`
   - `olist_geolocation_dataset.csv`
   - `olist_order_items_dataset.csv`
   - `olist_order_payments_dataset.csv`
   - `olist_order_reviews_dataset.csv`
   - `olist_orders_dataset.csv`
   - `olist_products_dataset.csv`
   - `olist_sellers_dataset.csv`
   - `product_category_name_translation.csv`
3. Run `python scripts/run_schema.py` then `python scripts/ingest_data.py` (see the root [README](../README.md) for full setup instructions).
