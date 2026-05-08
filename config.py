# Simulation parameters. Rationale and sources for each noise rate are in METHODOLOGY.md.

AREA_CENTER_LAT = 33.75
AREA_CENTER_LNG = -118.05
AREA_RADIUS_MILES = 12

NUM_DRIVERS = 15
VEHICLE_TYPES = {
    "van":          {"can_carry": ["standard", "fragile", "perishable"], "capacity": 30},
    "truck":        {"can_carry": ["standard", "fragile", "oversized"],  "capacity": 20},
    "refrigerated": {"can_carry": ["standard", "fragile", "perishable"], "capacity": 20},
    "car":          {"can_carry": ["standard"],                          "capacity": 15},
}
VEHICLE_DISTRIBUTION = {"van": 6, "truck": 4, "refrigerated": 3, "car": 2}
SHIFT_WINDOWS = [("06:00", "14:00"), ("10:00", "18:00"), ("14:00", "22:00")]

NUM_ORDERS = 10_000
PACKAGE_TYPE_WEIGHTS = {"standard": 0.60, "fragile": 0.15, "perishable": 0.15, "oversized": 0.10}
PRIORITY_WEIGHTS = {"same_day": 0.20, "next_day": 0.50, "scheduled_window": 0.30}
TIME_WINDOWS = ["09:00-12:00", "12:00-15:00", "15:00-18:00", "anytime"]
TIME_WINDOW_WEIGHTS = [0.25, 0.30, 0.25, 0.20]

# Chaos condition: dispatcher misreads or misclassifies an unstructured order ~35% of the
# time. Anchor: Convey/Logistics Mgmt 2019 survey reporting a 37% data-entry error rate
# on free-text intake. Rounded down because not every misread becomes a misclassification.
CHAOS_CLASSIFICATION_ERROR_RATE = 0.35

# Chaos condition: dispatcher ignores geography 50% of the time and just grabs whoever's
# free. Anchor: Figliozzi (2007) finds manual dispatch reaches 55-65% of optimal routing,
# implying ~half of assignments deviate from the geography-optimal pick.
CHAOS_ROUTING_IGNORE_GEOGRAPHY_RATE = 0.50

# Structured condition: clerical error rate ~4%. Anchor: BLS office/admin support data
# shows 1-5% transcription error. 4% sits in the middle.
STRUCTURED_HUMAN_ERROR_RATE = 0.04

# Structured condition: 8% of assignments deviate from the geography-optimal driver due
# to shift handoffs, dispatcher overrides, route balancing. Operational estimate, not
# from a published source. See METHODOLOGY.md for the sensitivity range.
STRUCTURED_ASSIGNMENT_DEVIATION = 0.08

# BLS May 2024 OES, Dispatchers (SOC 43-5032), median wage $22.07/hr.
DISPATCHER_HOURLY_RATE = 22.00
MANUAL_PROCESSING_TIME_MINUTES = (3, 5)
AI_PROCESSING_TIME_SECONDS = (2, 8)
REDELIVERY_COST = 35.00
SPOILAGE_COST = 200.00
WRONG_VEHICLE_PENALTY = 50.00
MISSED_WINDOW_COST = 25.00

OLLAMA_BASE_URL = "http://localhost:11434"
TEMPERATURE = 0.1
MAX_RETRIES = 3

MODELS = ["gemma3:4b"]
DEFAULT_MODEL = MODELS[0]

RANDOM_SEED = 42
SIGNIFICANCE_LEVEL = 0.05
