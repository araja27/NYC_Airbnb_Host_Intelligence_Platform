#!/usr/bin/env python
# coding: utf-8

# connecting to the source RDS

import mysql.connector
from getpass import getpass
import os
from pathlib import Path

# AWS RDS certificate
CA_FILE = str(Path(__file__).resolve().parents[1] / "certs" / "global-bundle.pem")

# Connect to the source RDS
password = getpass("MySQL password: ")

conn = mysql.connector.connect(
    host=os.environ["AIRBNB_MYSQL_HOST"],
    port=3306,
    user=os.environ["AIRBNB_OLTP_USER"],
    password=password,
    database="airbnb_nyc",
    ssl_disabled=False,
    ssl_ca=CA_FILE,
    ssl_verify_cert=True,
    ssl_verify_identity=True,
    connection_timeout=10
)

print("RDS connected!")

cursor = conn.cursor()
cursor.execute("SELECT COUNT(*) FROM listings")
print("Total listings:", cursor.fetchone()[0])
cursor.close()


from pymongo import MongoClient

mongo = MongoClient(os.environ["MONGODB_URI"], serverSelectionTimeoutMS=10000)
db = mongo[os.getenv("MONGODB_DATABASE", "airbnb_final")]
print("MongoDB collections:", db.list_collection_names())


from decimal import Decimal
from datetime import date, datetime

# Get hosts data from the source RDS
cursor = conn.cursor(dictionary=True)
cursor.execute("SELECT * FROM hosts")
hosts = cursor.fetchall()
cursor.close()

# Convert data for MongoDB
for host in hosts:
    host["_id"] = str(host["host_id"])

    for key, value in host.items():
        if isinstance(value, Decimal):
            host[key] = float(value)
        elif isinstance(value, date) and not isinstance(value, datetime):
            host[key] = str(value)

# Insert data into MongoDB
if db["hosts"].count_documents({}) == 0:
    db["hosts"].insert_many(hosts)
else:
    print("Hosts already exist.")

print("Total hosts:", db["hosts"].count_documents({}))


import json

# Get listings data from the source RDS
cursor = conn.cursor(dictionary=True)
cursor.execute("SELECT * FROM listings")
listings = cursor.fetchall()
cursor.close()

# Convert data for MongoDB
for listing in listings:
    listing["_id"] = str(listing["listing_id"])

    for key, value in listing.items():
        if isinstance(value, Decimal):
            listing[key] = float(value)
        elif isinstance(value, date) and not isinstance(value, datetime):
            listing[key] = str(value)

    # Convert amenities from JSON text to a list
    if isinstance(listing.get("amenities"), str):
        try:
            listing["amenities"] = json.loads(listing["amenities"])
        except json.JSONDecodeError:
            pass

# Insert data into MongoDB
if db["listings"].count_documents({}) == 0:
    db["listings"].insert_many(listings)
else:
    print("Listings already exist.")

print("Total listings:", db["listings"].count_documents({}))


# Get reviews data from the source RDS
if db["reviews"].count_documents({}) == 0:
    cursor = conn.cursor(dictionary=True, buffered=False)
    cursor.execute("SELECT review_id, listing_id, date, comments FROM reviews")


    while True:
        reviews = cursor.fetchmany(500)

        if not reviews:
            break

        for review in reviews:
            review["_id"] = str(review["review_id"])

            if isinstance(review["date"], date):
                review["date"] = str(review["date"])

        db["reviews"].insert_many(reviews)

    cursor.close()
else:
    print("Reviews already exist.")

print("Total reviews:", db["reviews"].count_documents({}))


# Check relationships between collections

review = db["reviews"].find_one()

listing = db["listings"].find_one({
    "listing_id": review["listing_id"]
})

host = db["hosts"].find_one({
    "host_id": listing["host_id"]
}) if listing else None

print("Review ID:", review["review_id"])
print("Listing found:", listing is not None)
print("Host found:", host is not None)


# Create indexes for faster searches
db["listings"].create_index("listing_id")
db["listings"].create_index("host_id")
db["reviews"].create_index("listing_id")

print("Indexes created")


conn.close()
mongo.close()
