import json
from pathlib import Path

from fastapi import APIRouter, Query

DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "properties.json"

router = APIRouter()


def _load_properties() -> list[dict]:
    with open(DATA_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


@router.get("/properties")
def get_properties(
    min_price: int | None = Query(default=None),
    max_price: int | None = Query(default=None),
    bedrooms: int | None = Query(default=None),
    neighborhood: str | None = Query(default=None),
):
    rows = _load_properties()

    if min_price is not None:
        rows = [r for r in rows if float(r.get("price", 0)) >= float(min_price)]
    if max_price is not None:
        rows = [r for r in rows if float(r.get("price", 0)) <= float(max_price)]
    if bedrooms is not None:
        rows = [r for r in rows if int(r.get("bedrooms", 0)) >= int(bedrooms)]
    if neighborhood:
        needle = neighborhood.lower()
        rows = [r for r in rows if needle in str(r.get("neighborhood", "")).lower() or needle in str(r.get("location", "")).lower()]

    return rows
