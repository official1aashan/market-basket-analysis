import numpy as np
import pandas as pd
import pyodbc
from unidecode import unidecode
import re

# ==========================================
# 1. DATABASE CONNECTION & CUSTOMERS
# ==========================================
# Updated server and database names as requested
server = 'aashan'                
database = 'aashanproject'   

connection_string = (
    "DRIVER={ODBC Driver 17 for SQL Server};"
    f"SERVER={server};"
    f"DATABASE={database};"
    "Trusted_Connection=yes;"
)

conn = pyodbc.connect(connection_string)

def remove_numbers(s):
    return re.sub(r'\d+', '', str(s)) [cite: 2]

# CUSTOMERS TABLE
query = "SELECT * FROM olist_customers_dataset;" [cite: 2]
customers = pd.read_sql(query, conn) [cite: 2]
customers["customer_city"] = customers["customer_city"].str.title() [cite: 2]
customers.drop(columns="customer_unique_id", inplace=True) [cite: 2]

# Geographic Normalization logic
customers["customer_city"] = customers["customer_city"].apply(lambda x: unidecode(x)) [cite: 2]
customers["customer_city"] = customers["customer_city"].apply(remove_numbers) [cite: 2]
customers["customer_city"] = customers["customer_city"].str.replace("'", "", regex=False) [cite: 2]
customers["customer_city"] = customers["customer_city"].apply(
    lambda x: x[3:] if str(x).startswith("...") else x
) [cite: 2]
customers["customer_city"] = customers["customer_city"].apply(
    lambda x: x[1:] if str(x).startswith("*") else x
) [cite: 2]

# ==========================================
# 2. GEOLOCATION
# ==========================================
query = "SELECT * FROM olist_geolocation_dataset" [cite: 3]
geo = pd.read_sql(query, conn) [cite: 3]
geo.drop(columns=["geolocation_lat", "geolocation_lng"], inplace=True) [cite: 3]
geo["geolocation_city"] = geo["geolocation_city"].apply(lambda x: unidecode(x)) [cite: 3]
geo["geolocation_city"] = geo["geolocation_city"].apply(remove_numbers) [cite: 3]
geo['geolocation_city'] = geo['geolocation_city'].str.replace("'", "", regex=False) [cite: 3]
geo['geolocation_city'] = geo['geolocation_city'].apply(
    lambda x: x[3:] if str(x).startswith("...") else x
) [cite: 3]
geo['geolocation_city'] = geo['geolocation_city'].apply(
    lambda x: x[1:] if str(x).startswith("*") else x
) [cite: 3]
geo['geolocation_city'] = geo['geolocation_city'].str.title() [cite: 3]

# ==========================================
# 3. PRODUCTS AND SELLERS
# ==========================================
# PRODUCTS TABLE
query = "select * from olist_products_dataset" [cite: 4]
products = pd.read_sql(query, conn) [cite: 4]
products.drop(columns=['product_name_lenght', 'product_description_lenght', 'product_weight_g',
                       'product_length_cm', 'product_height_cm', 'product_width_cm'], inplace=True) [cite: 4]

query = "select * from product_category_name_translation" [cite: 4]
product_name = pd.read_sql(query, conn) [cite: 4]
products = pd.merge(products, product_name, left_on="product_category_name", right_on="column1", how="left") [cite: 4]

# Manual mapping for specific categories
products.loc[products["product_category_name"] == "pc_gamer", "column2"] = "computers" [cite: 4]
products.loc[products["product_category_name"] == "portateis_cozinha_e_preparadores_de_alimentos", "column2"] = "small_appliances_home_oven_and_coffee" [cite: 5]

products["product_category_name"] = products["column2"] [cite: 5]
products.drop(columns=['column1','column2'], inplace=True) [cite: 5]

# SELLER DATASET
query = "select * from olist_sellers_dataset" [cite: 5]
seller = pd.read_sql(query, conn) [cite: 5]
seller["seller_city"] = seller["seller_city"].str.title() [cite: 5]

# ==========================================
# 4. ORDERS, PAYMENTS, AND REVIEWS
# ==========================================
# ORDERS TABLE
query = "SELECT * FROM olist_orders_dataset" [cite: 6]
orders = pd.read_sql(query, conn) [cite: 6]
date_cols = ['order_purchase_timestamp', 'order_approved_at', 'order_delivered_carrier_date',
             'order_delivered_customer_date', 'order_estimated_delivery_date'] [cite: 6]

for c in date_cols:
    orders[c] = pd.to_datetime(orders[c], errors='coerce', infer_datetime_format=True) [cite: 6]

# Temporal Integrity and Logic Filtering
orders = orders[
    ((orders['order_approved_at'] - orders['order_purchase_timestamp']).dt.total_seconds()/86400 >= 0) &
    ((orders['order_delivered_carrier_date'] - orders['order_approved_at']).dt.days >= 0)
] [cite: 6]
to_remove = orders[(orders['order_delivered_customer_date'].notna()) & (orders["order_status"] == "canceled")].index [cite: 6]
orders = orders.drop(to_remove) [cite: 6]

# PAYMENTS TABLE
query = "select * from olist_order_payments_dataset" [cite: 6]
payments = pd.read_sql(query, conn) [cite: 6]
payments.drop(columns=["payment_sequential", "payment_installments"], inplace=True) [cite: 6]
payments = payments.groupby(["order_id","payment_type"]).sum("payment_value").reset_index() [cite: 6]
orders = pd.merge(orders, payments, on="order_id", how="inner") [cite: 6]

# ORDER ITEMS
query = "select * from olist_order_items_dataset" [cite: 6]
olist_items = pd.read_sql(query, conn) [cite: 6]
orders = pd.merge(orders, olist_items, on="order_id", how="left") [cite: 7]

# Logical Shipping Constraints
orders = orders[
    (orders["shipping_limit_date"] > orders["order_purchase_timestamp"]) &
    (orders["shipping_limit_date"] > orders["order_approved_at"]) &
    (orders["shipping_limit_date"] < orders["order_delivered_customer_date"])
] [cite: 7]
orders.sort_values(by=["order_item_id","order_id"], ascending=False) [cite: 7]
orders.drop(columns="order_item_id", inplace=True) [cite: 7]

# Final Grouping for Power BI consumption
orders = orders.groupby(['order_id', 'customer_id', 'order_status', 'order_purchase_timestamp',
       'order_approved_at', 'order_delivered_carrier_date',
       'order_delivered_customer_date', 'order_estimated_delivery_date',
       'payment_type', 'payment_value', 'product_id', 'seller_id',
       'shipping_limit_date']).sum(['price', 'freight_value']).reset_index() [cite: 7]

# ORDER REVIEWS
query = "select * from olist_order_reviews_dataset" [cite: 7]
reviews = pd.read_sql(query, conn) [cite: 7]
reviews = reviews[reviews["order_id"].isin(orders["order_id"])] [cite: 7]
reviews.drop(columns="review_comment_title", inplace=True) [cite: 7]
reviews['review_answer_timestamp'] = reviews['review_answer_timestamp'].dt.date [cite: 7]














-- ORDERS AND REVIEWS
#IMPORTING LIBRARIES
import numpy as np
import pandas as pd
import pyodbc
from unidecode import unidecode
import re



# CREATING CONNECTION

server = 'Aashan'                
database = 'aashan_database'   

connection_string = (
    "DRIVER={ODBC Driver 17 for SQL Server};"
    f"SERVER={server};"
    f"DATABASE={database};"
    "Trusted_Connection=yes;"
)

conn = pyodbc.connect(connection_string)


#ORDERS TABLE
query = "SELECT  * FROM olist_orders_dataset"
orders= pd.read_sql(query, conn)
date_cols = [
    'order_purchase_timestamp',
    'order_approved_at',
    'order_delivered_carrier_date',
    'order_delivered_customer_date',
    'order_estimated_delivery_date'
]

for c in date_cols:
    orders[c] = pd.to_datetime(orders[c], errors='coerce', infer_datetime_format=True)
orders = orders[
    ((orders['order_approved_at'] - orders['order_purchase_timestamp']).dt.total_seconds()/86400 >= 0) &
    ((orders['order_delivered_carrier_date'] - orders['order_approved_at']).dt.days >= 0)
]
to_remove = orders[(orders['order_delivered_customer_date'].notna()) & 
                         (orders["order_status"] == "canceled")].index

orders= orders.drop(to_remove)


#PAYMENTS TABLE
query= "select * from olist_order_payments_dataset"
payments= pd.read_sql(query, conn)
payments.drop(columns=["payment_sequential"], inplace=True)
payments.drop(columns=["payment_installments"], inplace=True)
payments= payments.groupby(["order_id","payment_type"]).sum("payment_value").reset_index()
orders= pd.merge(orders, payments, on="order_id", how="inner")


#ORDER_ITEMS_DATASET
query= "select * from olist_order_items_dataset"
olist_items= pd.read_sql(query, conn)
orders= pd.merge(orders, olist_items, on="order_id", how="left")
orders=  orders[
    (orders["shipping_limit_date"] > orders["order_purchase_timestamp"]) &
    (orders["shipping_limit_date"] > orders["order_approved_at"]) &
    (orders["shipping_limit_date"] < orders["order_delivered_customer_date"])
]
orders.sort_values(by=["order_item_id","order_id"], ascending=False)
orders.drop(columns="order_item_id", inplace=True)
orders= orders.groupby(['order_id', 'customer_id', 'order_status', 'order_purchase_timestamp',
       'order_approved_at', 'order_delivered_carrier_date',
       'order_delivered_customer_date', 'order_estimated_delivery_date',
       'payment_type', 'payment_value', 'product_id', 'seller_id',
       'shipping_limit_date']).sum(['price', 'freight_value']).reset_index()





#ORDER REVIEWS
query="select * from olist_order_reviews_dataset"
reviews= pd.read_sql(query, conn)
reviews= reviews[reviews["order_id"].isin(orders["order_id"])]
reviews.drop(columns="review_comment_title", inplace=True)
reviews['review_answer_timestamp'] = reviews['review_answer_timestamp'].dt.date


