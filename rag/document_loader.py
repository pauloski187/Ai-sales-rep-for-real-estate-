import json
from pathlib import Path


DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "properties.json"


def load_property_documents() -> list[dict]:
    with open(DATA_PATH, "r", encoding="utf-8") as f:
        rows = json.load(f)

    docs: list[dict] = []
    for row in rows:
        text = (
            f"{row['title']}. Located at {row['location']}. "
            f"{row['bedrooms']} bed, {row['bathrooms']} bath, {row['sqft']} sqft. "
            f"Price ${row['price']}. Features: {', '.join(row.get('features', []))}. "
            f"{row['description']}"
        )
        docs.append(
            {
                "id": str(row["id"]),
                "document": text,
                "metadata": {
                    "property_id": str(row["id"]),
                    "title": row["title"],
                    "location": row["location"],
                    "neighborhood": row.get("neighborhood"),
                    "price": float(row["price"]),
                    "bedrooms": int(row["bedrooms"]),
                    "bathrooms": float(row["bathrooms"]),
                    "sqft": int(row["sqft"]),
                    "property_type": row.get("property_type"),
                },
            }
        )
    return docs
