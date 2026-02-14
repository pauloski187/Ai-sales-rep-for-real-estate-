from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.database import models
from backend.database.connection import get_db
from backend.services.property_insights import PropertyInsightsService

LOGGER = logging.getLogger(__name__)
router = APIRouter()

DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "properties.json"
insights_service = PropertyInsightsService()


class PropertyCreateRequest(BaseModel):
    title: str
    description: str
    price: float
    bedrooms: int
    bathrooms: float
    sqft: int
    location: str
    url: Optional[str] = None
    property_type: Optional[str] = None
    year_built: Optional[int] = None
    neighborhood: Optional[str] = None
    status: str = "available"
    features: List[str] = Field(default_factory=list)
    images: List[str] = Field(default_factory=list)


class PropertyUpdateRequest(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    price: Optional[float] = None
    bedrooms: Optional[int] = None
    bathrooms: Optional[float] = None
    sqft: Optional[int] = None
    location: Optional[str] = None
    url: Optional[str] = None
    property_type: Optional[str] = None
    year_built: Optional[int] = None
    neighborhood: Optional[str] = None
    status: Optional[str] = None
    features: Optional[List[str]] = None
    images: Optional[List[str]] = None


def _read_properties() -> List[Dict[str, Any]]:
    if not DATA_PATH.exists():
        raise HTTPException(status_code=500, detail=f"Property file not found: {DATA_PATH}")
    try:
        with open(DATA_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            if not isinstance(data, list):
                raise ValueError("properties.json must contain a JSON array")
            return data
    except HTTPException:
        raise
    except Exception as exc:
        LOGGER.error("Failed to read properties.json: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to read property data")


def _write_properties(properties: List[Dict[str, Any]]) -> None:
    try:
        with open(DATA_PATH, "w", encoding="utf-8") as f:
            json.dump(properties, f, ensure_ascii=True, indent=2)
    except Exception as exc:
        LOGGER.error("Failed to write properties.json: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to persist property data")


def _get_property_or_404(property_id: int, properties: List[Dict[str, Any]]) -> Dict[str, Any]:
    for prop in properties:
        if int(prop.get("id")) == int(property_id):
            return prop
    raise HTTPException(status_code=404, detail="Property not found")


@router.get("/properties")
def list_properties() -> List[Dict[str, Any]]:
    """List all properties from JSON data source."""
    return _read_properties()


@router.post("/properties")
def create_property(payload: PropertyCreateRequest) -> Dict[str, Any]:
    """Create a property record in JSON storage."""
    properties = _read_properties()
    next_id = max([int(p.get("id", 0)) for p in properties], default=0) + 1

    item = payload.model_dump()
    item["id"] = next_id
    properties.append(item)
    _write_properties(properties)
    return item


@router.get("/properties/{property_id}")
def get_property(property_id: int) -> Dict[str, Any]:
    """Get a single property by ID."""
    properties = _read_properties()
    return _get_property_or_404(property_id, properties)


@router.put("/properties/{property_id}")
def update_property(property_id: int, payload: PropertyUpdateRequest) -> Dict[str, Any]:
    """Update an existing property by ID."""
    properties = _read_properties()
    prop = _get_property_or_404(property_id, properties)
    update_data = payload.model_dump(exclude_unset=True)
    prop.update(update_data)
    _write_properties(properties)
    return prop


@router.delete("/properties/{property_id}")
def delete_property(property_id: int) -> Dict[str, Any]:
    """Delete a property by ID."""
    properties = _read_properties()
    prop = _get_property_or_404(property_id, properties)
    updated = [p for p in properties if int(p.get("id")) != int(property_id)]
    _write_properties(updated)
    return {"message": f"Property {property_id} deleted", "deleted_property": prop}


@router.get("/properties/{property_id}/insights")
def get_property_insights(property_id: int) -> Dict[str, Any]:
    """AI-powered pricing + trend + recommendation insights for a property."""
    properties = _read_properties()
    prop = _get_property_or_404(property_id, properties)
    market_data = insights_service.get_market_trends(prop.get("location", ""))
    pricing = insights_service.analyze_pricing(prop, market_data)
    recommendations = insights_service.generate_recommendations(prop)
    return {
        "property_id": property_id,
        "pricing_analysis": pricing,
        "market_trends": market_data,
        "recommendations": recommendations,
    }


@router.get("/properties/{property_id}/matched-leads")
def get_matched_leads(property_id: int, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Find leads that match this property using qualification + preference signals."""
    properties = _read_properties()
    _get_property_or_404(property_id, properties)
    matched = insights_service.match_leads_to_property(property_id, db)
    return {
        "property_id": property_id,
        "matched_count": len(matched),
        "matched_leads": matched,
    }


@router.get("/properties/{property_id}/analytics")
def get_property_analytics(property_id: int, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Return simple performance metrics for a property listing."""
    properties = _read_properties()
    prop = _get_property_or_404(property_id, properties)
    matched = insights_service.match_leads_to_property(property_id, db)

    appointments = db.query(models.Appointment).all()
    location_blob = f"{prop.get('location', '')} {prop.get('neighborhood', '')}".lower()

    relevant_appointments = []
    for appt in appointments:
        address = str(getattr(appt, "property_address", "")).lower()
        if address and (address in location_blob or location_blob in address):
            relevant_appointments.append(appt)

    conversion = (len(relevant_appointments) / len(matched) * 100.0) if matched else 0.0
    avg_match_score = (
        sum(item["match_score"] for item in matched) / len(matched)
        if matched
        else 0.0
    )

    return {
        "property_id": property_id,
        "title": prop.get("title"),
        "price": prop.get("price"),
        "location": prop.get("location"),
        "matched_leads": len(matched),
        "avg_match_score": round(avg_match_score, 2),
        "appointments_count": len(relevant_appointments),
        "estimated_conversion_rate_pct": round(conversion, 2),
    }
