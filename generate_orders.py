import math
import random
from dataclasses import dataclass
from typing import Optional

import config

random.seed(config.RANDOM_SEED)

CLEAN_NOTES = {
    "standard": [
        "Leave at front door. Gate code {code}.",
        "Deliver to loading dock B. Contact {name} ext {ext}.",
        "Mailroom Building {bldg}, suite {suite}.",
        "Ring doorbell. Signature required.",
    ],
    "fragile": [
        "FRAGILE - glass items. Do not stack. Leave at door.",
        "Handle with care, electronics. Deliver to {name}.",
        "Fragile shipment. Carry upright. Front porch.",
    ],
    "perishable": [
        "PERISHABLE - keep refrigerated. Before noon.",
        "Cold chain required. Frozen goods. Contact {name} on arrival.",
        "Perishable food. Do not leave in sun. Call {phone} if no answer.",
    ],
    "oversized": [
        "OVERSIZED - 120 lbs, two-person lift. Garage.",
        "Large furniture. Side entrance. Call ahead.",
        "Heavy equipment. Liftgate required. Dock delivery.",
    ],
}

MESSY_NOTES = [
    "hey can u just leave it wherever idk",
    "im not home til like 3ish maybe leave w neighbor?",
    "lol idk just put it on the porch. not that heavy i think",
    "ASAP PLEASE!! very important!! call me {phone}",
    "its for my mom surprise dont ring bell just leave it",
    "deliver to the back? front doors broken. or just leave it",
    "theres a dog but hes friendly. throw it over the fence lol",
    "I NEED THIS TODAY. dont be late like last time smh",
    "leave at office but closed after 5 so maybe the hallway?",
    "its glass be careful!! husband might be home",
    "refrigerated stuff right? or maybe not. deliver fast",
    "address might be wrong lol i just moved. call me",
    "just drop it off. heavy tho. might need two ppl? your call",
    "ya whenever. wait before 2 actually. or not w/e",
    "FRAGILE!! but also kinda big so good luck",
    "deliver to 204 but buzzer doesnt work so call me",
    "frozen food i think? or maybe not all of it. dont leave in sun",
    "my kid ordered this idk what it is lmao",
    "some stuff is cold food and part isnt. figure it out",
    "medical equipment i think? handle carefully please",
    "im at work doorman sign for it. if hes there today",
    "text me when here ill come down. if no answer leave at 3B",
    "box is huge right? might need to bring through garage",
    "perishable!! wait actually idk if its perishable",
]


@dataclass
class DeliveryOrder:
    order_id: str
    pickup_lat: float
    pickup_lng: float
    dropoff_lat: float
    dropoff_lng: float
    package_type: str
    priority: str
    time_window: str
    customer_note: str
    structured_package_type: Optional[str] = None
    structured_priority: Optional[str] = None
    structured_time_window: Optional[str] = None
    optimal_driver_id: Optional[str] = None


def _random_coord():
    angle = random.uniform(0, 2 * math.pi)
    r = config.AREA_RADIUS_MILES * math.sqrt(random.random())
    return (
        round(config.AREA_CENTER_LAT + (r * math.cos(angle)) / 69.0, 6),
        round(config.AREA_CENTER_LNG + (r * math.sin(angle)) / 55.0, 6),
    )


def _weighted(d):
    return random.choices(list(d.keys()), weights=list(d.values()), k=1)[0]


def _generate_clean_note(pkg):
    t = CLEAN_NOTES.get(pkg, CLEAN_NOTES["standard"])
    return random.choice(t).format(
        code=random.randint(1000, 9999),
        name=random.choice(["Maria", "James", "Sarah", "Mike", "Linda", "Dave"]),
        ext=random.randint(100, 999),
        bldg=random.choice(["A", "B", "C", "Main"]),
        suite=random.randint(100, 500),
        phone=f"({random.randint(200,999)}) {random.randint(200,999)}-{random.randint(1000,9999)}",
    )


def _generate_messy_note():
    return random.choice(MESSY_NOTES).format(
        phone=f"{random.randint(200,999)}-{random.randint(200,999)}-{random.randint(1000,9999)}",
    )


def generate_orders(n=None):
    n = n or config.NUM_ORDERS
    orders = []
    for i in range(n):
        p_lat, p_lng = _random_coord()
        d_lat, d_lng = _random_coord()
        pkg = _weighted(config.PACKAGE_TYPE_WEIGHTS)
        orders.append(DeliveryOrder(
            order_id=f"ORD-{i+1:05d}",
            pickup_lat=p_lat, pickup_lng=p_lng,
            dropoff_lat=d_lat, dropoff_lng=d_lng,
            package_type=pkg,
            priority=_weighted(config.PRIORITY_WEIGHTS),
            time_window=random.choices(config.TIME_WINDOWS, weights=config.TIME_WINDOW_WEIGHTS, k=1)[0],
            customer_note=_generate_clean_note(pkg),
        ))
    print(f"Generated {len(orders)} orders.")
    return orders


def prepare_structured(orders):
    for o in orders:
        o.structured_package_type = o.package_type
        o.structured_priority = o.priority
        o.structured_time_window = o.time_window
        o.customer_note = _generate_clean_note(o.package_type)
    return orders


def prepare_chaotic(orders):
    for o in orders:
        o.structured_package_type = None
        o.structured_priority = None
        o.structured_time_window = None
        o.customer_note = _generate_messy_note()
    return orders
