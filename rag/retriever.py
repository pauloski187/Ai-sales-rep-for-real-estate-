import re


def _extract_address(content: str | None, metadata: dict | None) -> str | None:
    meta = metadata or {}
    direct = meta.get("address") or meta.get("location") or meta.get("title") or meta.get("name")
    if direct:
        return str(direct).strip()

    text = content or ""
    match = re.search(r"Located at\s+(.+?)\.", text, re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return None


def _extract_features(content: str | None, metadata: dict | None) -> list[str]:
    meta = metadata or {}
    raw_features = meta.get("features") or meta.get("amenities")
    if isinstance(raw_features, list):
        return [str(item).strip() for item in raw_features if str(item).strip()]
    if isinstance(raw_features, str):
        return [item.strip() for item in raw_features.split(",") if item.strip()]

    text = content or ""
    match = re.search(r"Features:\s*(.+?)(?:\.|$)", text, re.IGNORECASE)
    if not match:
        return []
    return [item.strip() for item in match.group(1).split(",") if item.strip()]


def semantic_property_search(
    query: str,
    *,
    k: int = 5,
    min_price: int | None = None,
    max_price: int | None = None,
    bedrooms: int | None = None,
    neighborhood: str | None = None,
) -> list[dict]:
    try:
        vector_store_module = __import__("backend.rag.vector_store", fromlist=["get_chroma_client"])
        get_collection = getattr(vector_store_module, "get_chroma_client", None)
        if not callable(get_collection):
            return []
        collection = get_collection()
    except Exception:
        return []

    if collection is None:
        return []

    normalized_neighborhood = neighborhood.strip().lower() if neighborhood else None

    out: list[dict] = []

    if hasattr(collection, "query"):
        where: dict = {}
        if min_price is not None:
            where.setdefault("price", {})["$gte"] = float(min_price)
        if max_price is not None:
            where.setdefault("price", {})["$lte"] = float(max_price)
        if bedrooms is not None:
            where["bedrooms"] = int(bedrooms)

        results = collection.query(query_texts=[query.strip() or "available properties"], n_results=k, where=where or None)
        ids = results.get("ids", [[]])[0]
        docs = results.get("documents", [[]])[0]
        metas = results.get("metadatas", [[]])[0]
        distances = results.get("distances", [[]])[0]

        for idx, pid in enumerate(ids):
            metadata = metas[idx] if idx < len(metas) and isinstance(metas[idx], dict) else {}
            content = docs[idx] if idx < len(docs) else ""
            if normalized_neighborhood:
                row_neighborhood = str(metadata.get("neighborhood") or metadata.get("location") or "").lower()
                if normalized_neighborhood not in row_neighborhood:
                    continue

            features = _extract_features(content, metadata)
            address = _extract_address(content, metadata)
            out.append(
                {
                    "id": pid,
                    "address": address,
                    "price": metadata.get("price"),
                    "beds": metadata.get("bedrooms"),
                    "baths": metadata.get("bathrooms"),
                    "features": features,
                    "key_features": features,
                    "content": content,
                    "metadata": metadata,
                    "distance": distances[idx] if idx < len(distances) else None,
                }
            )
        return out

    raw_results = collection.search(query.strip() or "available properties", max_results=k)
    for item in raw_results:
        metadata = item.get("metadata", {}) if isinstance(item, dict) else {}
        content = item.get("content", "") if isinstance(item, dict) else ""

        price = metadata.get("price")
        beds = metadata.get("bedrooms")
        if min_price is not None and price is not None and float(price) < float(min_price):
            continue
        if max_price is not None and price is not None and float(price) > float(max_price):
            continue
        if bedrooms is not None and beds is not None and int(beds) != int(bedrooms):
            continue
        if normalized_neighborhood:
            row_neighborhood = str(metadata.get("neighborhood") or metadata.get("address") or "").lower()
            if normalized_neighborhood not in row_neighborhood:
                continue

        features = _extract_features(content, metadata)
        address = _extract_address(content, metadata)
        out.append(
            {
                "id": item.get("id") if isinstance(item, dict) else None,
                "address": address,
                "price": metadata.get("price"),
                "beds": metadata.get("bedrooms"),
                "baths": metadata.get("bathrooms"),
                "features": features,
                "key_features": features,
                "content": content,
                "metadata": metadata,
                "distance": None,
            }
        )

    return out
