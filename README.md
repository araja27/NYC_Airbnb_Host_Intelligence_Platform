# NYC Airbnb | Host Intelligence & Guest Concierge

This project helps Airbnb hosts in New York City explore market prices, compare their properties with competing listings, and make more informed pricing decisions. Guests can ask questions about listings and receive answers that are supported by listing descriptions and guest reviews through a RAG implementation. Both of these features are available on one Streamlit app using two pipelines built on the same [Inside Airbnb](https://insideairbnb.com/get-the-data/) snapshot.

**[Try the offline example](#try-it-offline)** · **[Explore host analytics](warehouse/)** · **[Explore guest concierge](concierge/)** · **[Run Streamlit](RUN.md)**

## Choose a path

| | Host Intelligence & Warehouse Analytics | Guest Concierge & RAG |
|---|---|---|
| Start with | [How prices are compared](warehouse/README.md) | [How answers are grounded](concierge/README.md) |
| Follow the code | [Extract](warehouse/src/airbnb_warehouse/extract_oltp.py) → [Transform](warehouse/src/airbnb_warehouse/transforms.py) → [Benchmark](warehouse/sql/streamlit_listing_benchmark.sql) | [Load documents](concierge/load_mongo.py) → [Build vectors](concierge/build_index.py) → [Retrieve and answer](concierge/rag.py) |
| See the result | Dashboard, Listings & Reviews, Warehouse Analytics | Guest Concierge with listing and review IDs |

```mermaid
flowchart TD
    I["Inside Airbnb NYC • listings, reviews, calendar"] --> O["Operational MySQL"]
    subgraph H["1 · Host Intelligence"]
      P["JDBC → Parquet on HDFS"] --> S["PySpark transformations"] --> W["MySQL warehouse and views"]
    end
    subgraph G["2 · Guest Concierge"]
      M["MongoDB documents"] --> E["MiniLM embeddings"] --> C["ChromaDB"]
    end
    O --> P
    O --> M
    W --> A["Streamlit Warehouse Analytics"]
    C --> R["Retrieval and OpenAI answer"]
    W -. "Superhost status" .-> R
    R --> B["Streamlit Guest Concierge"]
```

[Shared data preparation](source/) builds the operational database. Explore the [database diagram](source/docs/schema.png) and [data dictionary](source/docs/data_dictionary.csv). Both paths use the same listing and host IDs. When a guest compares host groups, the concierge looks up Superhost status in the warehouse and uses it to group retrieved reviews.

## Try it offline

From the repository root, run this with Python 3.11 or newer. No packages, accounts or downloads are needed after cloning.

```bash
python demo.py
```

The [demo](demo.py) runs the actual benchmark SQL in SQLite against fictional listings. A $75 studio has 21 priced peers and a $101 median. Then it shows the filter and prompt the concierge builds from a fictional review. Retrieval is simulated and no model is called.

## What the project found

In the September 2026 NYC snapshot, the mean listed nightly price was **$310.17** and the median was **$182.44**. Expensive listings pull the mean upward. A host can narrow the comparison further by matching similar homes.

For listing **10452**, the listed price was **$68.84** and the median of 463 priced peers was **$98.43**. That gap is worth investigating before changing price. It does not predict how a price increase would affect bookings.

| Reference snapshot | Warehouse | Searchable documents |
|---|---:|---:|
| Listings | 29,918 | 29,917 |
| Reviews | 999,099 | 998,658 |

The warehouse also covers 16,148 hosts and 10,920,077 listing-nights. The index skips records without usable text or required links. Calendar unavailability can include blocked dates. Occupancy and revenue are estimates.

The [retrieval evaluation](concierge/evaluation_summary.csv) compared 15 settings across four questions. Whole reviews at K = 5 tied for the highest score (4.50/5) and required fewer excerpts than the other top setting.

## Running the full application

[Setup and validation](RUN.md) covers configuration, testing and the original AWS deployment. The repository includes code and example settings. It excludes data exports, vector stores, private endpoints and credentials. The original deployment was private.
