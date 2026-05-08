# Methodology

This document walks through every noise parameter in `config.py`, where the number came from, and how the headline result would change if it were materially different. The goal is to make the assumptions auditable so disagreements are with specific numbers rather than the framing.

The headline result is: condition B (structured + manual) beats condition D (chaos + AI) on accuracy (91.5% vs 10.5%), cost ($3.10 vs $31.72), and cascade rate (5.5% vs 82.5%) at n=200, gemma3:4b, seed=42.

## Conditions, briefly

- **A. Chaos + Manual.** Free-text customer note, no structured fields. Dispatcher misreads at `CHAOS_CLASSIFICATION_ERROR_RATE` and ignores geography on assignment at `CHAOS_ROUTING_IGNORE_GEOGRAPHY_RATE`.
- **B. Structured + Manual.** Clean structured fields. Dispatcher transcribes wrong at `STRUCTURED_HUMAN_ERROR_RATE` and picks a non-optimal eligible driver at `STRUCTURED_ASSIGNMENT_DEVIATION`.
- **C. Structured + AI.** Clean structured fields. gemma3:4b is given the structured order and the driver list and asked to classify and assign.
- **D. Chaos + AI.** Free-text customer note only. gemma3:4b reads the note and tries to classify and assign with no structured fields to fall back on.

Both manual conditions use `random.uniform(3, 5)` minutes processing time at $22/hr dispatcher wage. AI conditions use the actual Ollama inference time.

## Parameter-by-parameter

### `CHAOS_CLASSIFICATION_ERROR_RATE = 0.35`

What it means: in condition A, on each order, with probability 0.35 the dispatcher misreads the package type, and independently with probability 0.35 they misread the priority. When they do misread, the wrong value is chosen uniformly from the other categories.

Anchor: a 2019 Convey / Logistics Management industry survey reported a 37% data-entry error rate on free-text intake in last-mile logistics. I rounded to 0.35 because not every misread becomes a category-changing misclassification (some misreads are detected and corrected before the order moves). Independent draws on type and priority overstates the joint error rate slightly compared to a single shared misread event, so 0.35 with two independent draws is roughly equivalent to a slightly higher single-draw rate.

Sensitivity: this is the load-bearing parameter for condition A. At 0.20, A's accuracy lifts into the high 70s and the A vs B gap narrows. At 0.50, A drops into the low 40s and the cost ratio explodes. The qualitative finding (B >> A, B > D) is stable across the 0.20-0.50 range. Below ~0.10 the framing breaks down because at that point you don't really have a chaos condition.

### `CHAOS_ROUTING_IGNORE_GEOGRAPHY_RATE = 0.50`

What it means: in condition A, with probability 0.50 the dispatcher picks a random driver instead of the geographically nearest. The rest of the time they pick the closest, but they don't filter for vehicle compatibility, so a random driver can fail the eligibility check independently of routing.

Anchor: Figliozzi (2007), "Analysis of the efficiency of urban commercial vehicle tours," finds manual dispatch achieves 55-65% of routing optimality. That's a continuous metric, not a binary, but if you collapse it to "did the dispatcher pick the optimal driver or not," a flip rate around 0.50 is the right order of magnitude.

Sensitivity: this matters less than the classification rate because the cost model penalizes wrong-vehicle and downstream cascade more than suboptimal routing distance. Halving this to 0.25 lifts A's cost by maybe 10-15%, not dramatically. The headline result doesn't depend on it.

### `STRUCTURED_HUMAN_ERROR_RATE = 0.04`

What it means: in condition B, with probability 0.04 the dispatcher transcribes the package type wrong, and independently with probability 0.04 the priority. Errors are forced to a value other than the correct one.

Anchor: BLS occupational data and clerical-error literature put transcription error rates for office and administrative support roles in the 1-5% band. 4% is the middle of that range and matches what I'd expect from a competent dispatcher with structured input - low but nonzero.

Sensitivity: this is the parameter most likely to be argued. Drop it to 0.02 and B's accuracy lifts a few points. Push it to 0.10 and B drops to roughly 80%, which is still meaningfully above D (10.5%) but no longer above C (~99-100%). The B > D finding holds across the entire 0.01-0.15 range. The B > C ordering flips only if you assume both that B's error rate is low (< 0.02) and that C has even one miss in a small sample. Practically, "C beats B on accuracy when both are operating well" is the right read.

### `STRUCTURED_ASSIGNMENT_DEVIATION = 0.08`

What it means: in condition B, with probability 0.08 the dispatcher picks a random eligible driver (still vehicle-compatible) instead of the geographically optimal one. Eligibility is enforced - this is "good but not optimal" not "wrong."

Anchor: this one I don't have a published source for. It's an operational estimate based on what I'd expect from real dispatch operations: shift-change handoffs, dispatcher overrides for driver workload balancing, customer preferences, last-minute reassignments. 8% feels like the right floor for a non-trivial operation; perfectly optimal assignment isn't realistic even with structured input.

Sensitivity: this matters very little for the headline result because eligibility is preserved. The deviation only adds routing distance, not classification or vehicle errors. At 0.20 B's cost rises by a few cents per order. At 0.0 nothing meaningful changes. If you think this number is wrong, the headline result doesn't move.

### Cost parameters

`DISPATCHER_HOURLY_RATE = 22.00` is BLS May 2024 OES median for Dispatchers (SOC 43-5032).

`MANUAL_PROCESSING_TIME_MINUTES = (3, 5)` and `AI_PROCESSING_TIME_SECONDS = (2, 8)` are illustrative. Manual processing time matters for base cost; AI processing time is replaced by actual Ollama inference time at runtime, so the configured AI time is unused in practice and could be removed.

Penalty values:
- `REDELIVERY_COST = 35.00` - midpoint of $25-50 industry estimates for a redelivery attempt.
- `SPOILAGE_COST = 200.00` - illustrative for a misclassified perishable order; USDA food loss data puts perishable spoilage at $150-300 per incident depending on what's spoiled.
- `WRONG_VEHICLE_PENALTY = 50.00` - penalty for assigning a driver whose vehicle can't carry the package type.
- `MISSED_WINDOW_COST = 25.00` - penalty for downgrading a same-day order.

These are the most "made up" numbers in the simulation. The relative ordering of conditions is robust to swapping these values within plausible ranges, but the absolute dollar figures aren't portable. If you want to use this for your own business, recalibrate these against your own operational data.

### Other parameters

`NUM_DRIVERS = 15` and the vehicle distribution (6 vans, 4 trucks, 3 refrigerated, 2 cars) define the fleet. The vehicle/cargo compatibility matrix forces "wrong vehicle" failures: cars can only carry standard, refrigerated trucks can carry fragile/perishable, etc. This is what creates the cascading-failure mechanism - a misclassified perishable that gets a car instead of a refrigerated truck doesn't just cost the wrong-vehicle penalty, it cascades into spoilage and redelivery risk.

`AREA_RADIUS_MILES = 12` and the package/priority weight distributions (60% standard, 15% fragile, 15% perishable, 10% oversized; 20% same-day, 50% next-day, 30% scheduled) shape the order mix. A radically different mix - say 80% standard - would make A look better because more orders fit any vehicle.

`RANDOM_SEED = 42` makes the manual conditions byte-for-byte reproducible. The AI conditions still have residual nondeterminism from Ollama at temperature 0.1; re-runs land within a few percentage points.

## What this experiment doesn't test

- **Whether a better model recovers D.** I tested gemma3:4b. A frontier model might extract enough structure from "frozen food i think? or maybe not all of it. dont leave in sun" to do the right thing. The framing of this experiment - same model, different operational maturity - doesn't depend on D being unrecoverable, only on B beating D for the model you actually have.
- **Whether C generalizes to harder structured tasks.** This task is easy when the structured fields are present. C may not generalize to tasks where the structured input is itself ambiguous.
- **Real-world adoption costs.** The cost model captures per-order economics, not the cost of building the structured intake system in the first place. If you're a real-world operator, that's a real factor you'd weigh against the per-order savings.
- **Adversarial inputs.** No edge cases like contradictory structured + free-text, intentionally misleading customer notes, or distribution shift over time.

## How to argue with this

If you want to push back, the most useful thing is to change a parameter in `config.py`, re-run, and tell me what changed. The simulation is deterministic for A and B given the seed, so a parameter sweep is just a loop. For C and D, run the simulation a few times and report the variance.

If the disagreement is structural rather than parametric - "the cost model is wrong," "the cascade mechanism doesn't reflect real ops," "the AI prompt is loaded" - those are the higher-value pushbacks. The cost model and the cascade detection logic are in `scorer.py`. The two AI prompts are in `ai_engine.py`.
