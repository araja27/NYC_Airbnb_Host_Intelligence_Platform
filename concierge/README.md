# Path 2 · Guest Concierge and retrieval-augmented generation

[Overview](../README.md) · [Shared source](../source/) · [Host Intelligence](../warehouse/) · [Streamlit](../RUN.md)

**Guest question** — What did guests say about noise at night in Brooklyn homes under $150?

1. [Load documents](load_mongo.py) copies hosts, listings and reviews from MySQL into MongoDB. A review points to its listing through `listing_id`. The listing points to its host through `host_id`.
2. [Build the index](build_index.py) cleans listing names, descriptions and review text. The all-MiniLM-L6-v2 model embeds each listing text and each whole review into 384 dimensions. ChromaDB uses cosine distance. Listing metadata accompanies each review so search can apply price and location filters.
3. [Retrieve evidence](rag.py) applies the selected filters and searches for semantically similar text. For the example, choose Brooklyn, enter 150 as the maximum price and ask about noise. Text in the question alone does not set a filter.
4. [Build the answer](rag.py) sends the question and retrieved excerpts to OpenAI. The app displays evidence with IDs. A few relevant reviews cannot establish the prevalence of a problem across the market.

**Where the paths meet** — In comparison mode, the app retrieves up to 300 candidate reviews and looks up host status from the warehouse view `vw_listing_details`. It keeps up to five reviews per group. Status reflects the snapshot and may have changed since the stay.

## Build your own collections

Run these commands from the **repository root** in Bash. Use the app environment from [setup](../RUN.md), a fresh MongoDB database and the source MySQL CA bundle at `certs/global-bundle.pem`. The source loader expects the database `airbnb_nyc` on port 3306. Both MySQL connections must trust the configured CA bundle.

```bash
python -m pip install -r concierge/requirements.txt
export AIRBNB_MYSQL_HOST='source.example.org'
export AIRBNB_OLTP_USER='your_source_reader'
export MONGODB_DATABASE='airbnb_final'
read -rsp 'MongoDB connection URI: ' MONGODB_URI
export MONGODB_URI
python concierge/load_mongo.py
python concierge/build_index.py
python concierge/query_index.py
chroma run --path data/airbnb_chroma_db --host 127.0.0.1 --port 8000
```

Supply your authorized MongoDB URI at the prompt. The loader prompts separately for the MySQL password. It skips populated collections, so verify counts after any interruption. The index builder skips existing IDs. For a changed snapshot, use a fresh database and index directory. Allow time and disk space for around one million embeddings. Finish local index writes and checks before starting the Chroma server. Leave it running in its own terminal.

## Optional retrieval evaluation

[The experiment](evaluate.py) compares whole reviews, character chunks and sentence chunks at five values of K across four questions. Across 60 cases, whole reviews at K = 5 and two-sentence chunks at K = 12 tied at 4.50/5. The selection rule favored the smaller K. [Compare all 15 configurations](evaluation_summary.csv). The experiment uses a sample and a snapshot-specific listing ID. It writes its own test index and results under `data/`.

Run `python concierge/evaluate.py` only if you want to send excerpts to the configured model for generation and judging. It requires the MongoDB settings, `OPENAI_MODEL` and an API key at the prompt. These calls can incur charges. Building the main index does not run the experiment.

Run the offline retrieval checks from the repository root with `python -m unittest concierge.test_rag`.
