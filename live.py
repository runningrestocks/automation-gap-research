import argparse
import copy
import random
import time
from collections import deque

from rich.live import Live
from rich.layout import Layout
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.console import Console, Group
from rich.align import Align

import config
from generate_drivers import generate_drivers
from generate_orders import generate_orders, _generate_messy_note, _generate_clean_note
from run_simulation import (
    run_company_a, run_company_b, run_company_c, run_company_d,
    find_optimal_driver,
)

console = Console()

META = {
    "A": {"label": "CHAOS + MANUAL",      "color": "#8B6F47", "tag": "[A]"},
    "B": {"label": "STRUCTURED + MANUAL", "color": "#4a8a4a", "tag": "[B]"},
    "C": {"label": "STRUCTURED + AI",     "color": "#5a8ab8", "tag": "[C]"},
    "D": {"label": "CHAOS + AI",          "color": "#c45a3a", "tag": "[D]"},
}


class SimState:
    def __init__(self, conditions):
        self.conditions = conditions
        self.feeds = {c: deque(maxlen=8) for c in conditions}
        self.stats = {c: {"total": 0, "correct": 0, "errors": 0, "cascades": 0, "cost": 0.0} for c in conditions}
        self.current_idx = 0
        self.total_orders = 0


def color_acc(v):
    if v > 90: return "bright_green"
    if v > 60: return "yellow"
    return "red"


def color_cost(v):
    if v < 3: return "bright_green"
    if v < 15: return "yellow"
    return "red"


def stage_text(status):
    if status == "ok": return Text("OK", style="bold green")
    if status == "error": return Text("ERR", style="bold red")
    if status == "cascade": return Text("CASC", style="bold red on red")
    if status == "warn": return Text("WARN", style="bold yellow")
    return Text("--", style="dim")


def build_pipeline_text(stages):
    # Compact 4-letter pipeline marker: I(ntake) C(lassify) A(ssign) R(oute).
    letters = ["I", "C", "A", "R"]
    parts = []
    for i, s in enumerate(stages):
        status = s["status"]
        letter = letters[i] if i < len(letters) else "?"
        if status == "ok":
            style = "green bold"
        elif status == "error":
            style = "red bold"
        elif status == "cascade":
            style = "white bold on bright_red"
        elif status == "warn":
            style = "yellow bold"
        else:
            style = "dim"
        parts.append(Text(letter, style=style))
    out = Text()
    for i, p in enumerate(parts):
        out.append(p)
        if i < len(parts) - 1:
            out.append(Text("-", style="dim"))
    return out


def build_condition_panel(state, condition):
    meta = META[condition]
    s = state.stats[condition]
    t = max(s["total"], 1)
    accuracy = s["correct"] / t * 100
    avg_cost = s["cost"] / t
    cascade_rate = s["cascades"] / t * 100

    stats_line = Text.assemble(
        ("ACC ", "dim"),
        (f"{accuracy:.1f}%", color_acc(accuracy) + " bold"),
        ("  $", "dim"),
        (f"{avg_cost:.2f}", color_cost(avg_cost) + " bold"),
        ("  CASC ", "dim"),
        (f"{cascade_rate:.1f}%", color_acc(100 - cascade_rate) + " bold"),
    )

    counts_line = Text.assemble(
        ("OK ", "dim"),
        (f"{s['correct']}", "green bold"),
        ("  ERR ", "dim"),
        (f"{s['errors']}", "red bold"),
        ("  CASC ", "dim"),
        (f"{s['cascades']}", "bright_red bold"),
        ("  N=", "dim"),
        (f"{s['total']}", "white"),
    )

    feed_table = Table.grid(padding=(0, 1))
    feed_table.add_column(style="dim", width=6)
    feed_table.add_column(width=8)
    feed_table.add_column(justify="right", width=8)

    if not state.feeds[condition]:
        feed_table.add_row("", Text("waiting...", style="dim italic"), "")
    else:
        recent = list(state.feeds[condition])[::-1][:6]
        for r in recent:
            order_id = r["order_id"][-5:]
            pipeline = build_pipeline_text(r["stages"])
            penalty = f"+${r['penalty_cost']:.0f}" if r["penalty_cost"] > 0 else ""
            penalty_text = Text(penalty, style="red bold" if penalty else "")
            feed_table.add_row(order_id, pipeline, penalty_text)

    content = Group(stats_line, counts_line, Text(""), feed_table)

    return Panel(
        content,
        title=f"{meta['tag']} {meta['label']}",
        title_align="left",
        border_style=meta["color"],
        padding=(0, 1),
    )


def build_ai_reasoning_panel(state):
    lines = []
    for c in ["C", "D"]:
        if c not in state.conditions:
            continue
        if state.feeds[c]:
            r = state.feeds[c][-1]
            if r.get("reasoning"):
                meta = META[c]
                conf = r.get("confidence", 0)
                conf_color = "bright_blue" if conf > 0.8 else "yellow"
                ok = r.get("both_correct") and r.get("vehicle_match") and not r.get("cascaded")
                ok_text = "[bold green]CORRECT[/]" if ok else "[bold red]WRONG[/]"

                lines.append(Text.assemble(
                    (f"{meta['tag']} ", meta["color"] + " bold"),
                    (f"{r['order_id'][-7:]} ", "dim"),
                    Text.from_markup(f"{ok_text} "),
                    (f"({conf*100:.0f}%) ", conf_color),
                ))
                reasoning = r["reasoning"][:120] + ("..." if len(r["reasoning"]) > 120 else "")
                lines.append(Text(f'  "{reasoning}"', style="italic dim"))
                lines.append(Text(""))

    if not lines:
        lines = [Text("AI conditions not active", style="dim italic")]

    return Panel(
        Group(*lines),
        title="[bold]AI REASONING (latest)[/]",
        title_align="left",
        border_style="dim",
        padding=(0, 1),
    )


def build_layout(state):
    layout = Layout()
    has_ai = "C" in state.conditions or "D" in state.conditions

    if has_ai:
        layout.split_column(
            Layout(name="header", size=3),
            Layout(name="grid"),
            Layout(name="reasoning", size=8),
            Layout(name="footer", size=3),
        )
    else:
        layout.split_column(
            Layout(name="header", size=3),
            Layout(name="grid"),
            Layout(name="legend", size=4),
            Layout(name="footer", size=3),
        )

    progress_pct = (state.current_idx / state.total_orders * 100) if state.total_orders > 0 else 0
    header_text = Text.assemble(
        ("THE AUTOMATION GAP", "bold white"),
        ("  -  ", "dim"),
        ("Live Monte Carlo  -  ", "italic dim"),
        ("Order ", "dim"),
        (f"{state.current_idx}", "bold yellow"),
        ("/", "dim"),
        (f"{state.total_orders}", "white"),
        (f"  [{progress_pct:.0f}%]", "dim"),
    )
    layout["header"].update(Panel(Align.center(header_text), border_style="dim"))

    if len(state.conditions) == 4:
        layout["grid"].split_row(Layout(name="left"), Layout(name="right"))
        layout["left"].split_column(
            Layout(build_condition_panel(state, "A")),
            Layout(build_condition_panel(state, "C")),
        )
        layout["right"].split_column(
            Layout(build_condition_panel(state, "B")),
            Layout(build_condition_panel(state, "D")),
        )
    elif len(state.conditions) == 2:
        layout["grid"].split_row(
            Layout(build_condition_panel(state, state.conditions[0])),
            Layout(build_condition_panel(state, state.conditions[1])),
        )

    if has_ai:
        layout["reasoning"].update(build_ai_reasoning_panel(state))
    else:
        legend_text = Text.assemble(
            ("Pipeline:  ", "dim"),
            ("I", "green bold"), ("ntake ", "dim"),
            ("-> ", "dim"),
            ("C", "green bold"), ("lassify ", "dim"),
            ("-> ", "dim"),
            ("A", "green bold"), ("ssign ", "dim"),
            ("-> ", "dim"),
            ("R", "green bold"), ("oute   ", "dim"),
            ("|  ", "dim"),
            ("Green=OK  ", "green"),
            ("Red=Error  ", "red"),
            ("Bright Red=Cascade", "white on bright_red"),
        )
        layout["legend"].update(Panel(Align.center(legend_text), border_style="dim"))

    if "B" in state.conditions and "A" in state.conditions:
        b_t = max(state.stats["B"]["total"], 1)
        a_t = max(state.stats["A"]["total"], 1)
        b_acc = state.stats["B"]["correct"] / b_t * 100
        a_acc = state.stats["A"]["correct"] / a_t * 100
        b_cost = state.stats["B"]["cost"] / b_t
        a_cost = state.stats["A"]["cost"] / a_t
        premium = a_cost / b_cost if b_cost > 0 else 0

        footer = Text.assemble(
            ("STRUCTURE PREMIUM: ", "dim"),
            (f"{premium:.1f}x ", "bold yellow"),
            ("cost reduction   |   ", "dim"),
            (f"Accuracy gap: {b_acc - a_acc:+.1f} pts", "bold cyan"),
        )
    else:
        footer = Text("Initializing...", style="dim")
    layout["footer"].update(Panel(Align.center(footer), border_style="dim"))

    return layout


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-ai", action="store_true")
    parser.add_argument("--orders", type=int, default=None)
    parser.add_argument("--speed", type=float, default=0.3, help="Seconds per order (default 0.3)")
    parser.add_argument("--screen", action="store_true", help="Use alternate screen buffer (clears on exit)")
    args = parser.parse_args()

    if args.orders:
        config.NUM_ORDERS = args.orders

    console.print()
    console.print(Panel.fit(
        "[bold]THE AUTOMATION GAP[/]\n[italic dim]Live Monte Carlo Simulation[/]",
        border_style="white",
    ))
    console.print()

    available_models = []
    if not args.no_ai:
        from ai_engine import check_ollama
        available_models = check_ollama()

    conditions = ["A", "B"]
    if available_models:
        conditions = ["A", "B", "C", "D"]
        console.print(f"[green][OK][/] AI enabled with model: [bold]{available_models[0]}[/]")
    else:
        console.print(f"[yellow]![/] Running without AI (conditions A, B only)")

    console.print(f"[dim]Orders to process: {config.NUM_ORDERS}[/]")
    console.print(f"[dim]Press Ctrl+C to stop[/]")
    console.print()
    time.sleep(1)

    random.seed(config.RANDOM_SEED)
    base_orders = generate_orders(config.NUM_ORDERS)
    drivers = generate_drivers()
    for o in base_orders:
        o.optimal_driver_id = find_optimal_driver(o, drivers).driver_id

    state = SimState(conditions)
    state.total_orders = len(base_orders)
    model = available_models[0] if available_models else None

    with Live(build_layout(state), refresh_per_second=8, console=console, screen=args.screen) as live:
        for idx, order in enumerate(base_orders):
            state.current_idx = idx + 1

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

                state.feeds[c].append(r)
                s = state.stats[c]
                s["total"] += 1
                ok = r["both_correct"] and r["vehicle_match"] and not r["cascaded"]
                s["correct"] += int(ok)
                s["errors"] += int(not ok)
                s["cascades"] += int(r["cascaded"])
                s["cost"] += r["total_cost"]

            live.update(build_layout(state))
            time.sleep(args.speed)

    console.print()
    console.print(Panel.fit("[bold]FINAL RESULTS[/]", border_style="white"))
    console.print()

    final_table = Table(show_header=True, header_style="bold")
    final_table.add_column("Condition")
    final_table.add_column("Accuracy", justify="right")
    final_table.add_column("Cost/Order", justify="right")
    final_table.add_column("Cascade Rate", justify="right")
    final_table.add_column("N", justify="right")

    for c in conditions:
        s = state.stats[c]
        t = max(s["total"], 1)
        final_table.add_row(
            META[c]["label"],
            f"{s['correct']/t*100:.1f}%",
            f"${s['cost']/t:.2f}",
            f"{s['cascades']/t*100:.1f}%",
            f"{s['total']}",
            style=META[c]["color"],
        )

    console.print(final_table)
    console.print()

    if "B" in state.conditions and "A" in state.conditions:
        b_cost = state.stats["B"]["cost"] / max(state.stats["B"]["total"], 1)
        a_cost = state.stats["A"]["cost"] / max(state.stats["A"]["total"], 1)
        premium = a_cost / b_cost if b_cost > 0 else 0
        console.print(f"[bold yellow]Structure Premium: {premium:.1f}x cost reduction[/]")

    console.print()


if __name__ == "__main__":
    main()
