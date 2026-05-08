import argparse
import asyncio
import copy
import os
import random
import threading
import time
import webbrowser
from pathlib import Path

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse

import config
from generate_drivers import generate_drivers
from generate_orders import generate_orders, _generate_messy_note, _generate_clean_note
from run_simulation import run_company_a, run_company_b, run_company_c, run_company_d, find_optimal_driver

app = FastAPI()
clients = []
state = {"running": False, "speed": 0.8, "ai_available": False, "mode": "all"}

# Sim thread pushes messages onto the FastAPI event loop via this reference.
main_loop = None


@app.get("/", response_class=HTMLResponse)
async def index():
    return HTMLResponse((Path(__file__).parent / "templates" / "index.html").read_text(encoding="utf-8"))


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    clients.append(ws)
    try:
        while True:
            data = await ws.receive_json()
            cmd = data.get("cmd")
            if cmd == "start":
                state["running"] = True
            elif cmd == "pause":
                state["running"] = False
            elif cmd == "speed":
                state["speed"] = max(0.01, float(data.get("value", 0.8)))
    except WebSocketDisconnect:
        if ws in clients:
            clients.remove(ws)


async def broadcast(msg):
    dead = []
    for ws in clients:
        try:
            await ws.send_json(msg)
        except Exception:
            dead.append(ws)
    for ws in dead:
        if ws in clients:
            clients.remove(ws)


def safe_broadcast(msg):
    if main_loop is not None:
        asyncio.run_coroutine_threadsafe(broadcast(msg), main_loop)


def sim_thread():
    while main_loop is None:
        time.sleep(0.1)
    time.sleep(1)

    random.seed(config.RANDOM_SEED)
    orders = generate_orders(config.NUM_ORDERS)
    drivers = generate_drivers()
    for o in orders:
        o.optimal_driver_id = find_optimal_driver(o, drivers).driver_id

    conditions = ["A", "B"]
    if state["mode"] == "all" and state["ai_available"]:
        conditions = ["A", "B", "C", "D"]

    safe_broadcast({"type": "config", "conditions": conditions, "total": len(orders)})

    cum = {c: {"total": 0, "correct": 0, "errors": 0, "cascades": 0, "cost": 0.0} for c in conditions}
    model = config.DEFAULT_MODEL

    for idx, order in enumerate(orders):
        while not state["running"]:
            time.sleep(0.1)

        results = {}
        for c in conditions:
            o = copy.deepcopy(order)
            if c in ("A", "D"):
                o.customer_note = _generate_messy_note()
                o.structured_package_type = None
                o.structured_priority = None
            else:
                o.structured_package_type = o.package_type
                o.structured_priority = o.priority
                o.structured_time_window = o.time_window
                o.customer_note = _generate_clean_note(o.package_type)

            if c == "A":
                r = run_company_a(o, drivers)
            elif c == "B":
                r = run_company_b(o, drivers)
            elif c == "C":
                r = run_company_c(o, drivers, model)
            else:
                r = run_company_d(o, drivers, model)

            results[c] = r
            s = cum[c]
            s["total"] += 1
            ok = r["both_correct"] and r["vehicle_match"] and not r["cascaded"]
            s["correct"] += int(ok)
            s["errors"] += int(not ok)
            s["cascades"] += int(r["cascaded"])
            s["cost"] += r["total_cost"]

        snap = {}
        for c in conditions:
            s = cum[c]
            t = max(s["total"], 1)
            snap[c] = {
                "total": s["total"], "correct": s["correct"], "errors": s["errors"],
                "cascades": s["cascades"], "accuracy": s["correct"] / t * 100,
                "avg_cost": s["cost"] / t, "cascade_rate": s["cascades"] / t * 100,
            }

        safe_broadcast({
            "type": "order", "index": idx + 1, "total": len(orders),
            "results": results, "stats": snap,
        })
        time.sleep(state["speed"])

    safe_broadcast({"type": "done"})
    print("\n  Simulation complete.")


@app.on_event("startup")
async def on_startup():
    global main_loop
    main_loop = asyncio.get_event_loop()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-ai", action="store_true")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--orders", type=int, default=None)
    args = parser.parse_args()
    if args.orders:
        config.NUM_ORDERS = args.orders

    print("=" * 50)
    print("  THE AUTOMATION GAP - Live Simulation")
    print("=" * 50)

    if not args.no_ai:
        from ai_engine import check_ollama
        available = check_ollama()
        state["ai_available"] = len(available) > 0
    state["mode"] = "no-ai" if args.no_ai else "all"

    print(f"  Dashboard: http://localhost:{args.port}")
    print(f"  Orders: {config.NUM_ORDERS}")
    print(f"  Hit RUN in the browser to start.")
    print("=" * 50)

    threading.Thread(target=sim_thread, daemon=True).start()

    def open_browser():
        time.sleep(2)
        webbrowser.open(f"http://localhost:{args.port}")
    threading.Thread(target=open_browser, daemon=True).start()

    uvicorn.run(app, host="0.0.0.0", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
