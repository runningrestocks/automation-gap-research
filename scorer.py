import config


def score_classification(pred_type, actual_type, pred_pri, actual_pri):
    tc, pc = pred_type == actual_type, pred_pri == actual_pri
    sev = 0
    if not tc:
        sev = 3 if actual_type == "perishable" else 2 if actual_type == "oversized" else 1
    if not pc:
        sev += 2 if actual_pri == "same_day" else 1
    return {"type_correct": tc, "priority_correct": pc, "both_correct": tc and pc, "error_severity": sev}


def score_assignment(pred_driver, optimal_driver, pkg_type, driver_can_carry):
    return {
        "vehicle_match": pkg_type in driver_can_carry,
        "driver_match": pred_driver == optimal_driver,
        "assignment_valid": pkg_type in driver_can_carry,
    }


def calculate_order_cost(proc_min, type_ok, pri_ok, veh_ok, pkg_type, priority):
    base = (proc_min / 60) * config.DISPATCHER_HOURLY_RATE
    pen, reasons = 0.0, []
    if not veh_ok:
        pen += config.WRONG_VEHICLE_PENALTY
        reasons.append({"type": "WRONG VEHICLE", "cost": config.WRONG_VEHICLE_PENALTY, "desc": f"Vehicle can't carry {pkg_type}"})
    if not type_ok and pkg_type == "perishable":
        pen += config.SPOILAGE_COST
        reasons.append({"type": "SPOILAGE", "cost": config.SPOILAGE_COST, "desc": "Perishable misclassified"})
    if not pri_ok and priority == "same_day":
        pen += config.MISSED_WINDOW_COST
        reasons.append({"type": "MISSED WINDOW", "cost": config.MISSED_WINDOW_COST, "desc": "Same-day downgraded"})
    if not type_ok or not veh_ok:
        # 30% redelivery probability when classification or vehicle is wrong
        pen += config.REDELIVERY_COST * 0.3
        reasons.append({"type": "REDELIVERY RISK", "cost": round(config.REDELIVERY_COST * 0.3, 2), "desc": "30% redelivery probability"})
    return {"base_cost": round(base, 2), "penalty_cost": round(pen, 2), "total_cost": round(base + pen, 2), "penalties": reasons}


def detect_cascading_error(type_ok, pri_ok, veh_ok, pkg_type):
    has_err = not type_ok or not pri_ok
    fails = []
    if has_err:
        if not type_ok and not veh_ok:
            fails.append("wrong_vehicle")
        if not type_ok and pkg_type == "perishable":
            fails.append("spoilage")
        if not pri_ok:
            fails.append("scheduling")
    return {
        "has_initial_error": has_err,
        "cascaded": len(fails) > 0,
        "downstream_failure_count": len(fails),
        "downstream_failures": fails,
    }
