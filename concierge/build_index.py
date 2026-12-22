import os
from pymongo import MongoClient

mongo = MongoClient(os.environ["MONGODB_URI"], serverSelectionTimeoutMS=10000)
db = mongo[os.getenv("MONGODB_DATABASE", "airbnb_final")]


# Listing embedding from MongoDB

import html
import re
import chromadb
from pathlib import Path
from chromadb.utils import embedding_functions

KEYS = [
    "listing_id", "host_id", "listing_name",
    "borough", "neighbourhood", "room_type",
    "price", "review_scores_rating"
]

# Get listing data from MongoDB
data = list(db["listings"].find({}, {
    "_id": 0,
    "listing_id": 1,
    "host_id": 1,
    "listing_name": 1,
    "description": 1,
    "borough": 1,
    "neighbourhood": 1,
    "room_type": 1,
    "price": 1,
    "review_scores_rating": 1
}))

print("MongoDB listings:", len(data))

# Create final ChromaDB
base = Path(__file__).resolve().parents[1] / "data"
DB_DIR = base / "airbnb_chroma_db"

client = chromadb.PersistentClient(path=str(DB_DIR))

embed_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
    model_name="all-MiniLM-L6-v2"
)

listing_collection = client.get_or_create_collection(
    name="airbnb_listing",
    embedding_function=embed_fn,
    metadata={"hnsw:space": "cosine"}
)

print("already saved:", listing_collection.count())

# Embed listing descriptions
for start in range(0, len(data), 1000):
    batch = data[start:start + 1000]

    batch_ids = [
        str(row["listing_id"])
        for row in batch
        if row.get("listing_id") is not None
    ]

    saved = set(
        listing_collection.get(
            ids=batch_ids,
            include=[]
        )["ids"]
    )

    ids, docs, metas = [], [], []

    for row in batch:
        if row.get("listing_id") is None:
            continue

        listing_id = str(row["listing_id"])

        if listing_id in saved:
            continue

        parts = []

        for column in ["listing_name", "description"]:
            value = row.get(column) or ""
            value = re.sub(r"<[^<>]+>", " ", str(value))
            value = " ".join(html.unescape(value).split())

            if value.lower() not in ["", "na", "n/a", "none"]:
                parts.append(value)

        if not parts:
            continue

        meta = {"listing_id": listing_id}

        for key in KEYS:
            if key == "listing_id":
                continue

            value = row.get(key)

            if value is None:
                continue

            if key == "host_id":
                meta[key] = str(value)
            elif isinstance(value, (str, int, float, bool)):
                if isinstance(value, float) and value != value:
                    continue
                meta[key] = value

        ids.append(listing_id)
        docs.append(". ".join(parts))
        metas.append(meta)

    if ids:
        listing_collection.add(
            ids=ids,
            documents=docs,
            metadatas=metas
        )

    print(
        f"read {start + len(batch):,} / {len(data):,} "
        f"| saved {listing_collection.count():,}"
    )

print("DONE:", listing_collection.count())


# Review embedding from MongoDB - Whole Review

import html
import re
import math
import chromadb
from chromadb.utils import embedding_functions

KEYS = [
    "review_id", "date", "listing_id", "host_id",
    "listing_name", "borough", "neighbourhood",
    "room_type", "price", "review_scores_rating"
]

# Connect to final ChromaDB
client = chromadb.PersistentClient(path=str(DB_DIR))

embed_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
    model_name="all-MiniLM-L6-v2"
)

collection = client.get_or_create_collection(
    name="airbnb_review",
    embedding_function=embed_fn,
    metadata={"hnsw:space": "cosine"}
)

print("already saved:", collection.count())

# Get listing information from MongoDB
lookup = {}

for listing in db["listings"].find({}, {
    "_id": 0,
    "listing_id": 1,
    "host_id": 1,
    "listing_name": 1,
    "borough": 1,
    "neighbourhood": 1,
    "room_type": 1,
    "price": 1,
    "review_scores_rating": 1
}):
    if listing.get("listing_id") is not None:
        lookup[str(listing["listing_id"])] = listing

print("MongoDB listings loaded:", len(lookup))

# Embed reviews from MongoDB
total = db["reviews"].count_documents({})
read_rows = 0
last_id = None

while True:
    query = {} if last_id is None else {"_id": {"$gt": last_id}}

    reviews = list(
        db["reviews"]
        .find(query)
        .sort("_id", 1)
        .limit(1000)
    )

    if not reviews:
        break

    last_id = reviews[-1]["_id"]
    read_rows += len(reviews)

    batch_ids = [
        str(row["review_id"])
        for row in reviews
        if row.get("review_id") is not None
    ]

    saved = set(
        collection.get(ids=batch_ids, include=[])["ids"]
    )

    ids, docs, metas = [], [], []

    for row in reviews:
        if row.get("review_id") is None:
            continue

        review_id = str(row["review_id"])

        if review_id in saved:
            continue

        listing_id = str(row.get("listing_id", ""))
        listing = lookup.get(listing_id)

        if listing is None:
            continue

        if listing.get("host_id") is None or not listing.get("borough"):
            continue

        comments = row.get("comments")

        if not isinstance(comments, str):
            continue

        text = re.sub(r"<br\s*/?>", " ", comments)
        text = " ".join(html.unescape(text).split())

        if text.lower() in ["", "na", "n/a", "none"]:
            continue

        meta = {
            "review_id": review_id,
            "listing_id": listing_id,
            "host_id": str(listing["host_id"])
        }

        if row.get("date") is not None:
            meta["date"] = str(row["date"])

        for key in [
            "listing_name", "borough", "neighbourhood",
            "room_type", "price", "review_scores_rating"
        ]:
            value = listing.get(key)

            if isinstance(value, (str, int, float, bool)):
                if isinstance(value, float) and not math.isfinite(value):
                    continue
                meta[key] = value

        ids.append(review_id)
        docs.append(text)
        metas.append(meta)

    if ids:
        collection.add(
            ids=ids,
            documents=docs,
            metadatas=metas
        )

    if read_rows % 10000 == 0 or read_rows == total:
        print(
            f"read {read_rows:,} / {total:,} "
            f"| saved {collection.count():,}",
            flush=True
        )

print("DONE:", collection.count())


