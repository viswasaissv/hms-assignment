import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
KB_DIR = BASE_DIR / "kb"
SEED_DIR = BASE_DIR / "seed"

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://hms:hms@localhost:5432/hms",
)
OTA_BASE_URL = os.getenv("OTA_BASE_URL", "http://localhost:9000")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")

CONFIDENCE_THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", "0.6"))
CANCELLATION_MIN_CONFIDENCE = float(os.getenv("CANCELLATION_MIN_CONFIDENCE", "0.75"))

INTENTS = ["booking", "cancellation", "faq", "complaint", "wakeup"]

ALLOWED_TABLES = {"bookings", "rooms", "rates", "properties"}
ALLOWED_COLUMNS = {
    "bookings": {
        "booking_id", "property_id", "room_type", "checkin", "checkout",
        "status", "amount_inr", "source",
    },
    "rooms": {"room_id", "property_id", "room_type", "capacity"},
    "rates": {"rate_id", "property_id", "room_type", "date", "price_inr"},
    "properties": {"property_id", "name", "city", "total_rooms"},
}
