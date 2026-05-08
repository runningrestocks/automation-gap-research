import json
import time
from dataclasses import dataclass
from typing import Optional

import requests

import config


@dataclass
class AIClassification:
    package_type: str
    priority: str
    recommended_driver_id: str
    confidence: float
    reasoning: str
    raw_response: str
    inference_time_ms: float
    success: bool
    model_name: str
    error: Optional[str] = None


STRUCTURED_PROMPT = """You are a logistics dispatcher. Classify this order and assign the best driver.

ORDER: {order_id}
Package Type: {package_type} | Priority: {priority} | Time Window: {time_window}
Pickup: ({pickup_lat:.4f}, {pickup_lng:.4f}) | Dropoff: ({dropoff_lat:.4f}, {dropoff_lng:.4f})
Note: {customer_note}

DRIVERS:
{drivers_text}

Return ONLY valid JSON: {{"package_type":"standard|fragile|perishable|oversized","priority":"same_day|next_day|scheduled_window","recommended_driver_id":"DRV-XXX","confidence":0.0-1.0,"reasoning":"brief"}}"""

CHAOTIC_PROMPT = """You are a logistics dispatcher. Based ONLY on this customer message, classify the delivery and assign a driver.

CUSTOMER MESSAGE: "{customer_note}"
Pickup: ({pickup_lat:.4f}, {pickup_lng:.4f}) | Dropoff: ({dropoff_lat:.4f}, {dropoff_lng:.4f})

DRIVERS:
{drivers_text}

Classify package_type: standard, fragile, perishable, or oversized.
Assign priority: same_day, next_day, or scheduled_window.

Return ONLY valid JSON: {{"package_type":"...","priority":"...","recommended_driver_id":"DRV-XXX","confidence":0.0-1.0,"reasoning":"brief"}}"""


def format_drivers(drivers):
    return "\n".join(
        f"- {d.driver_id} ({d.name}): {d.vehicle_type}, carries: {','.join(d.can_carry)}, loc: ({d.start_lat:.4f},{d.start_lng:.4f})"
        for d in drivers
    )


def classify_order(order, drivers, structured=True, model_name=None):
    model = model_name or config.DEFAULT_MODEL
    drivers_text = format_drivers(drivers)
    prompt = (STRUCTURED_PROMPT if structured else CHAOTIC_PROMPT).format(
        order_id=getattr(order, 'order_id', ''),
        package_type=order.structured_package_type or "unknown",
        priority=order.structured_priority or "unknown",
        time_window=order.structured_time_window or "unknown",
        pickup_lat=order.pickup_lat, pickup_lng=order.pickup_lng,
        dropoff_lat=order.dropoff_lat, dropoff_lng=order.dropoff_lng,
        customer_note=order.customer_note, drivers_text=drivers_text,
    )

    start = time.time()
    for attempt in range(config.MAX_RETRIES):
        try:
            resp = requests.post(
                f"{config.OLLAMA_BASE_URL}/api/generate",
                json={"model": model, "prompt": prompt, "stream": False, "options": {"temperature": config.TEMPERATURE}},
                timeout=120,
            )
            raw = resp.json().get("response", "")
            ms = (time.time() - start) * 1000
            parsed = _parse(raw)
            if parsed:
                return AIClassification(
                    package_type=parsed.get("package_type", "standard"),
                    priority=parsed.get("priority", "next_day"),
                    recommended_driver_id=parsed.get("recommended_driver_id", "DRV-001"),
                    confidence=float(parsed.get("confidence", 0.5)),
                    reasoning=parsed.get("reasoning", ""),
                    raw_response=raw[:500], inference_time_ms=ms, success=True, model_name=model,
                )
        except Exception as e:
            if attempt == config.MAX_RETRIES - 1:
                return AIClassification(
                    package_type="standard", priority="next_day", recommended_driver_id="DRV-001",
                    confidence=0.0, reasoning=str(e), raw_response="",
                    inference_time_ms=(time.time() - start) * 1000,
                    success=False, model_name=model, error=str(e),
                )


def _parse(text):
    candidates = [
        text.strip(),
        text[text.find("{"):text.rfind("}") + 1],
        text.replace("```json", "").replace("```", "").strip(),
    ]
    for t in candidates:
        try:
            return json.loads(t)
        except Exception:
            pass
    return None


def check_ollama():
    try:
        r = requests.get(f"{config.OLLAMA_BASE_URL}/api/tags", timeout=3)
        if r.status_code == 200:
            models = [m["name"] for m in r.json().get("models", [])]
            available = [m for m in config.MODELS if any(m in name for name in models)]
            if available:
                print(f"  Ollama ready. Models: {available}")
                return available
            print(f"  Ollama running but no configured models. Have: {models}")
            return []
    except Exception:
        pass
    print("  Ollama not running.")
    return []
