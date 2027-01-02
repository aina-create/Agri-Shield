"""Raspberry Pi simulator for AgriShield.

Sends periodic heartbeats and/or mock wildlife detections (always marked
is_mock=true) to the FastAPI backend using a real device X-API-Key.

Examples:
    python scripts/simulate_pi.py --api-key ags_... --mode single --species elephant --confidence 0.72
    python scripts/simulate_pi.py --api-key ags_... --mode heartbeat
    python scripts/simulate_pi.py --api-key ags_... --mode loop --interval 60
"""

from __future__ import annotations

import argparse
import io
import os
import random
import sys
import time
from pathlib import Path

import httpx
from PIL import Image, ImageDraw

SPECIES_CHOICES = ("elephant", "wild boar", "monkey", "deer")


def build_synthetic_jpeg(species: str) -> bytes:
    """Generate a tiny valid JPEG labeled with the simulated species."""
    img = Image.new("RGB", (320, 240), color=(34, 84, 52))
    draw = ImageDraw.Draw(img)
    draw.rectangle([(18, 18), (302, 222)], outline=(183, 243, 167), width=3)
    draw.text((34, 96), f"MOCK PI: {species.upper()}", fill=(255, 255, 255))
    draw.text((34, 122), "AgriShield Simulator", fill=(200, 240, 190))

    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=85)
    return buffer.getvalue()


def send_heartbeat(client: httpx.Client, base_url: str, api_key: str, lat: float | None, lon: float | None) -> None:
    payload: dict[str, float] = {}
    if lat is not None:
        payload["latitude"] = lat
    if lon is not None:
        payload["longitude"] = lon
    response = client.post(
        f"{base_url.rstrip('/')}/api/devices/heartbeat",
        headers={"X-API-Key": api_key},
        json=payload or None,
    )
    print(f"[heartbeat] {response.status_code} {response.text}")
    response.raise_for_status()


def send_detection(
    client: httpx.Client,
    base_url: str,
    api_key: str,
    *,
    species: str,
    confidence: float | None,
    count: int,
    lat: float | None,
    lon: float | None,
    detected_at: str | None,
    image_path: Path | None,
) -> None:
    if image_path is not None:
        raw_bytes = image_path.read_bytes()
        filename = image_path.name
        mime = "image/png" if image_path.suffix.lower() == ".png" else "image/jpeg"
        if image_path.suffix.lower() == ".webp":
            mime = "image/webp"
    else:
        raw_bytes = build_synthetic_jpeg(species)
        filename = f"sim_{species.replace(' ', '_')}.jpg"
        mime = "image/jpeg"

    data: dict[str, str] = {
        "is_mock": "true",
        "species": species,
        "animal_count": str(count),
    }
    if confidence is not None:
        data["confidence"] = str(confidence)
    if lat is not None:
        data["latitude"] = str(lat)
    if lon is not None:
        data["longitude"] = str(lon)
    if detected_at:
        data["detected_at"] = detected_at

    response = client.post(
        f"{base_url.rstrip('/')}/api/detections",
        headers={"X-API-Key": api_key},
        data=data,
        files={"image": (filename, raw_bytes, mime)},
    )
    print(f"[detection] {response.status_code} {response.text}")
    response.raise_for_status()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="AgriShield Raspberry Pi simulator")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="Backend base URL")
    parser.add_argument(
        "--api-key",
        default=os.getenv("AGRISHIELD_DEVICE_API_KEY"),
        help="Device API key (or set AGRISHIELD_DEVICE_API_KEY)",
    )
    parser.add_argument(
        "--mode",
        choices=("single", "heartbeat", "loop"),
        default="single",
        help="Run a single detection, single heartbeat, or continuous loop",
    )
    parser.add_argument("--species", choices=SPECIES_CHOICES, default="elephant")
    parser.add_argument("--confidence", type=float, default=None, help="Optional confidence 0.0-1.0")
    parser.add_argument("--count", type=int, default=1, help="Animal count")
    parser.add_argument("--lat", type=float, default=None, help="Optional latitude override")
    parser.add_argument("--lon", type=float, default=None, help="Optional longitude override")
    parser.add_argument("--detected-at", default=None, help="Optional ISO-8601 UTC timestamp")
    parser.add_argument("--image", type=Path, default=None, help="Optional real image path")
    parser.add_argument("--interval", type=int, default=60, help="Seconds between loop cycles")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.api_key:
        print("Error: pass --api-key or set AGRISHIELD_DEVICE_API_KEY", file=sys.stderr)
        return 1

    with httpx.Client(timeout=20.0) as client:
        if args.mode == "heartbeat":
            send_heartbeat(client, args.base_url, args.api_key, args.lat, args.lon)
            return 0

        if args.mode == "single":
            send_heartbeat(client, args.base_url, args.api_key, args.lat, args.lon)
            send_detection(
                client,
                args.base_url,
                args.api_key,
                species=args.species,
                confidence=args.confidence,
                count=args.count,
                lat=args.lat,
                lon=args.lon,
                detected_at=args.detected_at,
                image_path=args.image,
            )
            return 0

        print(f"Starting loop mode (every {args.interval}s). Press Ctrl+C to stop.")
        while True:
            try:
                send_heartbeat(client, args.base_url, args.api_key, args.lat, args.lon)
                chosen = random.choice(SPECIES_CHOICES)
                conf = round(random.uniform(0.45, 0.96), 2)
                send_detection(
                    client,
                    args.base_url,
                    args.api_key,
                    species=chosen,
                    confidence=conf,
                    count=random.randint(1, 3),
                    lat=args.lat,
                    lon=args.lon,
                    detected_at=None,
                    image_path=args.image,
                )
                time.sleep(args.interval)
            except KeyboardInterrupt:
                print("\nSimulator stopped.")
                return 0


if __name__ == "__main__":
    raise SystemExit(main())
