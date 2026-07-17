import os

# Database connection strings (with defaults for Phase 1 SQLite)
WORKING_DATABASE_URL = os.getenv("WORKING_DATABASE_URL", "sqlite:///working.db")
REGISTRY_DATABASE_URL = os.getenv("REGISTRY_DATABASE_URL", "sqlite:///registry.db")

# Matching thresholds
AUTO_MERGE_THRESHOLD = float(os.getenv("AUTO_MERGE_THRESHOLD", "85.0"))
REVIEW_THRESHOLD = float(os.getenv("REVIEW_THRESHOLD", "55.0"))

# Per-signal weights (must sum to 100)
WEIGHT_OFFICIAL_WEBSITE = float(os.getenv("WEIGHT_OFFICIAL_WEBSITE", "35.0"))
WEIGHT_TITLE_SIMILARITY = float(os.getenv("WEIGHT_TITLE_SIMILARITY", "30.0"))
WEIGHT_VENUE_MATCH = float(os.getenv("WEIGHT_VENUE_MATCH", "20.0"))
WEIGHT_DATE_EXACT = float(os.getenv("WEIGHT_DATE_EXACT", "10.0"))
WEIGHT_CONTACT_OVERLAP = float(os.getenv("WEIGHT_CONTACT_OVERLAP", "5.0"))

# Default consecutive seen threshold for early-stop logic
DEFAULT_CONSECUTIVE_SEEN_THRESHOLD = int(os.getenv("DEFAULT_CONSECUTIVE_SEEN_THRESHOLD", "8"))
