import argparse
import copy
import json
import os
import random

import pandas as pd

import config
from ai_engine import classify_order, check_ollama
from generate_drivers import generate_drivers
from generate_orders import generate_orders, _generate_messy_note, _generate_clean_note
from routing import haversine_miles
from scorer import score_classification, score_assignment, calculate_order_cost, detect_cascading_error

random.seed(config.RANDOM_SEED)


def find_optimal_driver(order, drivers):
    eligible = [d for d in drivers if order.package_type in d.can_carry]
    if not eligible:
        eligible = drivers
    eligible.sort(key=lambda d: haversine_miles(d.start_lat, d.start_lng, order.pickup_lat, order.pickup_lng))
    return eligible[0]


def _build(company, order, pred_type, pred_pri, driver, optimal, proc_time, reasoning, confidence, model_name, drivers):
    cls = score_classification(pred_type, order.package_type, pred_pri, order.priority)
    asgn = score_assignment(driver.driver_id, optimal.driver_id, order.package_type, driver.can_carry)
    cost = calculate_order_cost(proc_time, cls["type_correct"], cls["priority_correct"], asgn["vehicle_match"], order.package_type, order.priority)
    cascade = detect_cascading_error(cls["type_correct"], cls["priority_correct"], asgn["vehicle_match"], order.package_type)
    is_chaos, is_ai = company in ("A", "D"), company in ("C", "D")
    stages = [
        {"name": "INTAKE", "status": "ok",
         "detail": f'Messy: "{order.customer_note[:50]}..."' if is_chaos else "Structured fields"},
        {"name": "CLASSIFY", "status": "ok" if cls["both_correct"] else "error",
         "detail": f"{pred_type}/{pred_pri}" + ("" if cls["both_correct"] else f" (actual: {order.package_type}/{order.priority})")},
        {"name": "ASSIGN", "status": "ok" if asgn["vehicle_match"] else "error",
         "detail": f"{driver.name} ({driver.vehicle_type})" + ("" if asgn["vehicle_match"] else f" CANT CARRY {order.package_type}")},
        {"name": "ROUTE", "status": "cascade" if cascade["cascaded"] else ("ok" if cls["both_correct"] and asgn["vehicle_match"] else "warn"),
         "detail": f'{cascade["downstream_failure_count"]} downstream failures' if cascade["cascaded"] else "OK"},
    ]
    return {
        "company": company, "order_id": order.order_id,
        "actual_type": order.package_type, "actual_priority": order.priority,
        "predicted_type": pred_type, "predicted_priority": pred_pri,
        "type_correct": cls["type_correct"], "priority_correct": cls["priority_correct"],
        "both_correct": cls["both_correct"], "error_severity": cls["error_severity"],
        "driver_id": driver.driver_id, "driver_name": driver.name, "driver_vehicle": driver.vehicle_type,
        "optimal_driver": optimal.driver_id, "vehicle_match": asgn["vehicle_match"], "assignment_valid": asgn["assignment_valid"],
        "cascaded": cascade["cascaded"], "has_initial_error": cascade["has_initial_error"],
        "downstream_failure_count": cascade["downstream_failure_count"], "downstream_failures": cascade["downstream_failures"],
        "base_cost": cost["base_cost"], "penalty_cost": cost["penalty_cost"], "total_cost": cost["total_cost"],
        "penalties": cost["penalties"], "processing_time_min": round(proc_time, 4),
        "reasoning": reasoning, "confidence": confidence, "model_name": model_name or "manual",
        "customer_note": order.customer_note, "stages": stages, "is_ai": is_ai,
    }


def run_company_a(order, drivers):
    pred_type = order.package_type if random.random() > config.CHAOS_CLASSIFICATION_ERROR_RATE else random.choice(["standard", "fragile", "perishable", "oversized"])
    pred_pri = order.priority if random.random() > config.CHAOS_CLASSIFICATION_ERROR_RATE else random.choice(["same_day", "next_day", "scheduled_window"])
    if random.random() < config.CHAOS_ROUTING_IGNORE_GEOGRAPHY_RATE:
        driver = random.choice(drivers)
    else:
        driver = min(drivers, key=lambda d: haversine_miles(d.start_lat, d.start_lng, order.pickup_lat, order.pickup_lng))
    return _build("A", order, pred_type, pred_pri, driver, find_optimal_driver(order, drivers),
                  random.uniform(*config.MANUAL_PROCESSING_TIME_MINUTES), None, None, None, drivers)


def run_company_b(order, drivers):
    if random.random() < config.STRUCTURED_HUMAN_ERROR_RATE:
        pred_type = random.choice([t for t in ["standard", "fragile", "perishable", "oversized"] if t != order.package_type])
    else:
        pred_type = order.package_type
    if random.random() < config.STRUCTURED_HUMAN_ERROR_RATE:
        pred_pri = random.choice([p for p in ["same_day", "next_day", "scheduled_window"] if p != order.priority])
    else:
        pred_pri = order.priority
    eligible = [d for d in drivers if order.package_type in d.can_carry] or drivers
    if random.random() < config.STRUCTURED_ASSIGNMENT_DEVIATION:
        driver = random.choice(eligible)
    else:
        driver = min(eligible, key=lambda d: haversine_miles(d.start_lat, d.start_lng, order.pickup_lat, order.pickup_lng))
    return _build("B", order, pred_type, pred_pri, driver, find_optimal_driver(order, drivers),
                  random.uniform(*config.MANUAL_PROCESSING_TIME_MINUTES), None, None, None, drivers)


def run_company_c(order, drivers, model_name):
    ai = classify_order(order, drivers, structured=True, model_name=model_name)
    assigned = next((d for d in drivers if d.driver_id == ai.recommended_driver_id), drivers[0])
    return _build("C", order, ai.package_type, ai.priority, assigned, find_optimal_driver(order, drivers),
                  ai.inference_time_ms / 60000, ai.reasoning, ai.confidence, model_name, drivers)


def run_company_d(order, drivers, model_name):
    ai = classify_order(order, drivers, structured=False, model_name=model_name)
    assigned = next((d for d in drivers if d.driver_id == ai.recommended_driver_id), drivers[0])
    return _build("D", order, ai.package_type, ai.priority, assigned, find_optimal_driver(order, drivers),
                  ai.inference_time_ms / 60000, ai.reasoning, ai.confidence, model_name, drivers)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-ai", action="store_true")
    parser.add_argument("--orders", type=int, default=None)
    args = parser.parse_args()
    if args.orders:
        config.NUM_ORDERS = args.orders

    print("=" * 60 + f"\n  THE AUTOMATION GAP\n" + "=" * 60)
    available = [] if args.no_ai else check_ollama()
    model = available[0] if available else None
    print(f"  Orders: {config.NUM_ORDERS} | B error rate: {config.STRUCTURED_HUMAN_ERROR_RATE*100:.0f}%")
    print(f"  AI Model: {model}" if model else "  AI: disabled")

    base_orders = generate_orders(config.NUM_ORDERS)
    drivers = generate_drivers()
    for o in base_orders:
        o.optimal_driver_id = find_optimal_driver(o, drivers).driver_id

    all_results = []
    print("\n  Running A (Chaos Manual)...")
    for o in base_orders:
        c = copy.deepcopy(o)
        c.customer_note = _generate_messy_note()
        c.structured_package_type = None
        all_results.append(run_company_a(c, drivers))

    print("  Running B (Structured Manual, 4% error)...")
    for o in base_orders:
        c = copy.deepcopy(o)
        c.structured_package_type = c.package_type
        c.structured_priority = c.priority
        c.structured_time_window = c.time_window
        c.customer_note = _generate_clean_note(c.package_type)
        all_results.append(run_company_b(c, drivers))

    if model:
        print(f"  Running C (Structured + AI)...")
        for i, o in enumerate(base_orders):
            if (i + 1) % 50 == 0:
                print(f"    {i+1}/{config.NUM_ORDERS}...")
            c = copy.deepcopy(o)
            c.structured_package_type = c.package_type
            c.structured_priority = c.priority
            c.structured_time_window = c.time_window
            c.customer_note = _generate_clean_note(c.package_type)
            all_results.append(run_company_c(c, drivers, model))

        print(f"  Running D (Chaos + AI)...")
        for i, o in enumerate(base_orders):
            if (i + 1) % 50 == 0:
                print(f"    {i+1}/{config.NUM_ORDERS}...")
            c = copy.deepcopy(o)
            c.customer_note = _generate_messy_note()
            c.structured_package_type = None
            all_results.append(run_company_d(c, drivers, model))

    os.makedirs("data", exist_ok=True)
    csv_rows = [{k: v for k, v in r.items() if k not in ("stages", "penalties", "downstream_failures")} for r in all_results]
    for row, r in zip(csv_rows, all_results):
        row["downstream_failures"] = str(r.get("downstream_failures", []))
    pd.DataFrame(csv_rows).to_csv("data/simulation_results.csv", index=False)
    with open("data/simulation_results.json", "w") as f:
        json.dump(all_results, f, default=str)

    print("\n" + "=" * 60 + "\n  RESULTS\n" + "=" * 60)
    df = pd.DataFrame(csv_rows)
    for co in sorted(df["company"].unique()):
        s = df[df["company"] == co]
        print(f"\n  {co}: Acc={s['both_correct'].mean()*100:.1f}% | Cost=${s['total_cost'].mean():.2f} | Cascade={s['cascaded'].mean()*100:.1f}%")
    if "B" in df["company"].values and "A" in df["company"].values:
        print(f"\n  Structure Premium: {df[df['company']=='A']['total_cost'].mean()/df[df['company']=='B']['total_cost'].mean():.1f}x cost reduction")
    print("\n  Done. Run: python analyze.py")


if __name__ == "__main__":
    main()
