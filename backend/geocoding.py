"""Place-name geocoding utility for resolving place names to (lat, lng).

Uses OpenStreetMap Nominatim when online, with an in-memory cache and a
built-in regional/city fallback gazetteer so local towns and common landmarks
resolve reliably even offline.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Dict, Optional, Tuple

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "ai-delivery-route-optimizer/1.0"

# Built-in fallback coordinates (Kerala / Chengannur region + major Indian cities)
# Used when Nominatim is unavailable or offline.
LOCAL_GAZETTEER: Dict[str, Tuple[float, float, str]] = {
    "chengannur": (9.3175, 76.6174, "Chengannur, Kerala"),
    "central logistics depot, chengannur": (9.3175, 76.6174, "Central Logistics Depot, Chengannur"),
    "taluk hospital, chengannur": (9.3240, 76.6210, "Taluk Hospital, Chengannur"),
    "taluk hospital medical store": (9.3240, 76.6210, "Taluk Hospital Medical Store, Chengannur"),
    "kozhencherry": (9.3402, 76.6998, "Kozhencherry, Kerala"),
    "kozhencherry life care pharmacy": (9.3402, 76.6998, "Kozhencherry Life Care Pharmacy"),
    "pandalam": (9.2312, 76.6806, "Pandalam, Kerala"),
    "pandalam central mart": (9.2312, 76.6806, "Pandalam Central Mart"),
    "thiruvalla": (9.3842, 76.5750, "Thiruvalla, Kerala"),
    "thiruvalla commercial hub": (9.3842, 76.5750, "Thiruvalla Commercial Hub"),
    "mavelikara": (9.2678, 76.5450, "Mavelikara, Kerala"),
    "mavelikara district clinic": (9.2678, 76.5450, "Mavelikara District Clinic"),
    "haripad": (9.2850, 76.4520, "Haripad, Kerala"),
    "haripad hardware & supplies": (9.2850, 76.4520, "Haripad Hardware & Supplies"),
    "aranmula": (9.3330, 76.6840, "Aranmula, Kerala"),
    "aranmula heritage craft outlet": (9.3330, 76.6840, "Aranmula Heritage Craft Outlet"),
    "adoor": (9.1530, 76.7340, "Adoor, Kerala"),
    "adoor healthcare center": (9.1530, 76.7340, "Adoor Healthcare Center"),
    "kayamkulam": (9.1748, 76.5013, "Kayamkulam, Kerala"),
    "pathanamthitta": (9.2648, 76.7870, "Pathanamthitta, Kerala"),
    "kottayam": (9.5916, 76.5222, "Kottayam, Kerala"),
    "alappuzha": (9.4981, 76.3388, "Alappuzha, Kerala"),
    "alleppey": (9.4981, 76.3388, "Alappuzha, Kerala"),
    "kollam": (8.8932, 76.6141, "Kollam, Kerala"),
    "kochi": (9.9312, 76.2673, "Kochi, Kerala"),
    "ernakulam": (9.9816, 76.2999, "Ernakulam, Kerala"),
    "thiruvananthapuram": (8.5241, 76.9366, "Thiruvananthapuram, Kerala"),
    "trivandrum": (8.5241, 76.9366, "Thiruvananthapuram, Kerala"),
    "thrissur": (10.5276, 76.2144, "Thrissur, Kerala"),
    "palakkad": (10.7867, 76.6548, "Palakkad, Kerala"),
    "kozhikode": (11.2588, 75.7804, "Kozhikode, Kerala"),
    "calicut": (11.2588, 75.7804, "Kozhikode, Kerala"),
    "kannur": (11.8745, 75.3704, "Kannur, Kerala"),
    "kottarakkara": (9.0056, 76.7831, "Kottarakkara, Kerala"),
    "punalur": (9.0175, 76.9255, "Punalur, Kerala"),
    "changanassery": (9.4428, 76.5364, "Changanassery, Kerala"),
    "pala": (9.7138, 76.6820, "Pala, Kerala"),
    "bengaluru": (12.9716, 77.5946, "Bengaluru, Karnataka"),
    "bangalore": (12.9716, 77.5946, "Bengaluru, Karnataka"),
    "chennai": (13.0827, 80.2707, "Chennai, Tamil Nadu"),
    "mumbai": (19.0760, 72.8777, "Mumbai, Maharashtra"),
    "delhi": (28.6139, 77.2090, "New Delhi, Delhi"),
    "hyderabad": (17.3850, 78.4867, "Hyderabad, Telangana"),
}

_GEOCODE_CACHE: Dict[str, Tuple[float, float, str]] = {}


def _normalize(text: str) -> str:
    return " ".join(text.strip().lower().split())


def _query_nominatim(query: str, timeout: float = 5.0) -> Optional[Tuple[float, float, str]]:
    params = urllib.parse.urlencode({"q": query, "format": "json", "limit": 1})
    url = f"{NOMINATIM_URL}?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    if not payload:
        return None
    top = payload[0]
    return float(top["lat"]), float(top["lon"]), str(top.get("display_name") or query)


def _lookup_gazetteer(normalized: str) -> Optional[Tuple[float, float, str]]:
    if normalized in LOCAL_GAZETTEER:
        return LOCAL_GAZETTEER[normalized]
    # Also match when the user supplies e.g. "Kottayam, Kerala" or "Pandalam Town"
    for key, coords in LOCAL_GAZETTEER.items():
        if key in normalized or normalized in key:
            return coords
    return None


def geocode_place(place_name: str, timeout: float = 5.0) -> Tuple[float, float, str]:
    """Resolve a place name into ``(lat, lng, resolved_name)``.

    Raises ``ValueError`` if ``place_name`` is empty or cannot be resolved.
    """
    if not isinstance(place_name, str) or not place_name.strip():
        raise ValueError("Place name is required.")

    cleaned = " ".join(place_name.strip().split())
    norm = _normalize(cleaned)

    if norm in _GEOCODE_CACHE:
        return _GEOCODE_CACHE[norm]

    # 1. Try OpenStreetMap Nominatim (with Kerala regional fallback if bare query misses).
    try:
        hit = _query_nominatim(cleaned, timeout=timeout)
        if hit is None and "," not in cleaned:
            hit = _query_nominatim(f"{cleaned}, Kerala, India", timeout=timeout)
        if hit is not None:
            _GEOCODE_CACHE[norm] = hit
            return hit
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        # Network unavailable or Nominatim unreachable; fall through to local gazetteer.
        pass

    # 2. Fallback to built-in regional gazetteer.
    local_hit = _lookup_gazetteer(norm)
    if local_hit is not None:
        _GEOCODE_CACHE[norm] = local_hit
        return local_hit

    raise ValueError(
        f"Could not find coordinates for place '{cleaned}'. "
        "Please enter a clearer place name (e.g. 'Kottayam, Kerala')."
    )
