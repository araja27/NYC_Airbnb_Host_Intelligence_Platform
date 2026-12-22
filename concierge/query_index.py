from pathlib import Path
DB_DIR = Path(__file__).resolve().parents[1] / "data" / "airbnb_chroma_db"
#list query test
import chromadb
from chromadb.utils import embedding_functions

client = chromadb.PersistentClient(path=str(DB_DIR))
embed_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
    model_name="all-MiniLM-L6-v2"
)
listing_collection = client.get_collection(name="airbnb_listing", embedding_function=embed_fn)
print("total:", listing_collection.count())

questions = [
    "Find quiet, walkable Brooklyn listings that families with young children liked.",
]

for query_text in questions:
    print("=" * 60)
    print(query_text)

    results = listing_collection.query(
        query_texts=[query_text],
        n_results=3,
        where={"borough": "Brooklyn"},
    )

    for doc, meta, dist in zip(
        results["documents"][0],
        results["metadatas"][0],
        results["distances"][0],
    ):
        print(f"dist={dist:.4f} | listing_id={meta['listing_id']} | {meta['listing_name']} ({meta['borough']})")
        print(doc[:300])
        print("-" * 60)


#review query test

import chromadb
from chromadb.utils import embedding_functions

client = chromadb.PersistentClient(path=str(DB_DIR))
embed_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
    model_name="all-MiniLM-L6-v2"
)
collection = client.get_collection(name="airbnb_review", embedding_function=embed_fn)
print("total:", collection.count())

questions = [
    "clean room close to the subway",
    "quiet room at night",
    "kind host",
    "complaints about noise",
]

for query_text in questions:
    print("=" * 60)
    print(query_text)

    results = collection.query(
        query_texts=[query_text],
        n_results=3,
        where={"$and": [{"borough": "Manhattan"}, {"price": {"$lt": 200}}]},
    )

    for doc, meta, dist in zip(
        results["documents"][0],
        results["metadatas"][0],
        results["distances"][0],
    ):
        print(f"dist={dist:.4f} | listing_id={meta['listing_id']} | ${meta['price']} | {meta['listing_name']} ({meta['borough']})")
        print(doc)
        print("-" * 60)

