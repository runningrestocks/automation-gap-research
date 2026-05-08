import math
import random
from dataclasses import dataclass

import config

random.seed(config.RANDOM_SEED + 1)

NAMES = [
    "Carlos M.", "Diane T.", "Andre W.", "Jessica P.", "Tom R.", "Michelle K.",
    "Ray S.", "Angela D.", "Kevin L.", "Brenda H.", "Marcus J.", "Stephanie C.",
    "Derek N.", "Laura F.", "James O.",
]


@dataclass
class Driver:
    driver_id: str
    name: str
    vehicle_type: str
    can_carry: list
    capacity: int
    shift_start: str
    shift_end: str
    start_lat: float
    start_lng: float


def generate_drivers():
    drivers, idx = [], 0
    for vtype, count in config.VEHICLE_DISTRIBUTION.items():
        info = config.VEHICLE_TYPES[vtype]
        for _ in range(count):
            shift = random.choice(config.SHIFT_WINDOWS)
            angle = random.uniform(0, 2 * math.pi)
            r = config.AREA_RADIUS_MILES * 0.5 * math.sqrt(random.random())
            drivers.append(Driver(
                driver_id=f"DRV-{idx+1:03d}",
                name=NAMES[idx % len(NAMES)],
                vehicle_type=vtype,
                can_carry=info["can_carry"],
                capacity=info["capacity"],
                shift_start=shift[0],
                shift_end=shift[1],
                start_lat=round(config.AREA_CENTER_LAT + (r * math.cos(angle)) / 69.0, 6),
                start_lng=round(config.AREA_CENTER_LNG + (r * math.sin(angle)) / 55.0, 6),
            ))
            idx += 1
    print(f"Generated {len(drivers)} drivers.")
    return drivers
