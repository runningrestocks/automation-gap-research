# The Automation Gap

Most of the AI ROI debate skips a step. Two companies running the same model on the same task can get radically different outcomes - not because the model is different, but because their operations are. This repo runs a Monte Carlo simulation against a real local LLM (gemma3:4b via Ollama) across four conditions that vary two things independently: whether the intake is structured, and whether classification is done by a person or an AI. The result, on 200 orders, is that structured human process beats AI-augmented chaos by a wide margin, and that putting AI on top of a clean process beats both. The takeaway I keep coming back to: the bottleneck is operational maturity, not model capability.

## Results (200 orders, gemma3:4b, seed=42)

| Condition | Process | Classifier | Accuracy | Cost / order | Cascade rate |
|---|---|---|---|---|---|
| A | Chaos | Human | 61.5% | $17.99 | 25.5% |
| B | Structured | Human | 91.5% | $3.10 | 5.5% |
| C | Structured | AI | 100.0% | $0.02 | 0.0% |
| D | Chaos | AI | 10.5% | $31.72 | 82.5% |

A few things to notice:

- B (structured human) outperforms D (AI on chaos) on every metric. By a lot.
- D is worse than A. Adding AI to a chaotic process made it worse, not better, because the model confidently misclassifies on garbage input and downstream stages cascade the error.
- C is "perfect" on this run. That's almost certainly a small-sample artifact - see the limitations below.
- The cost ratio between A and B is roughly 5.8x. That gap is the operational margin you're leaving on the table by running on chaos, before AI ever enters the picture.

## Setup

Tested on Windows 11 with Python 3.13. Should work on macOS/Linux with the same steps.

```
pip install pandas numpy requests scipy matplotlib seaborn rich
```

For the web dashboard:

```
pip install fastapi uvicorn websockets jinja2
```

For the AI conditions you need Ollama running locally with `gemma3:4b` pulled:

1. Install Ollama: https://ollama.com/download
2. `ollama pull gemma3:4b`
3. Verify: `ollama run gemma3:4b "say hello"` then Ctrl+C

On Windows, Ollama auto-runs in the background after install. On macOS/Linux you may need `ollama serve` in a separate terminal.

## Run it

CSV + statistical tests + charts:

```
python run_simulation.py --orders 200
python analyze.py
```

Live terminal display (the four conditions side-by-side, with the model's actual reasoning surfaced for the AI conditions):

```
python live.py --orders 200
```

Useful flags: `--no-ai` runs only A and B (no Ollama needed), `--orders N` sets the count, `--speed 0.5` slows the live display.

Web dashboard, if you prefer that:

```
python app.py --orders 200
```

The simulation is seeded (`RANDOM_SEED = 42` in `config.py`), so the manual conditions are byte-for-byte reproducible. The AI conditions have residual nondeterminism from the model itself even at temperature 0.1, so re-runs of C and D will land within a few percentage points of the table above.

## What the four conditions actually do

| Tag | Intake | Classifier | What goes wrong |
|---|---|---|---|
| A | Messy customer note, no structured fields | Dispatcher (35% misclass, 50% routing ignores geography) | Both stages noisy |
| B | Clean structured fields | Dispatcher (4% transcription error, 8% non-optimal assignment) | Low noise everywhere |
| C | Clean structured fields | gemma3:4b | Almost nothing on this run |
| D | Messy customer note | gemma3:4b | Model misclassifies on garbage and is overconfident about it |

Each order gets scored on classification accuracy (was the package type and priority right?), assignment validity (can the picked driver actually carry this thing?), and cost (dispatcher labor + penalty costs for spoilage, redelivery risk, missed windows, wrong vehicle). Cascade rate is the share of orders where the initial misclassification produces at least one downstream failure.

## Limitations - read these before drawing conclusions

This is a small simulation that tests one specific claim. Calling out the obvious problems:

- **One model.** Everything here is gemma3:4b at temperature 0.1. A bigger or better-tuned model would push C and D up. A frontier model on D might recover a lot of the ground that gemma loses on chaotic input. I haven't tested that.
- **Simulation, not field study.** Manual dispatcher behavior is a coin-flip on noise rates, not a real human making real tradeoffs. The simulation captures the structure of the problem, not the texture.
- **Noise parameters are operational estimates.** A few of them are sourced (BLS wage data, Convey survey, Figliozzi 2007), but several - especially the 8% structured-condition assignment deviation - are my best guesses for what reasonable operations look like, not values I empirically calibrated. METHODOLOGY.md walks through each one and shows how the result moves if I'm wrong.
- **C's 100% is a small-sample artifact.** With n=200, the model happens to never miss on clean structured input. I'd expect 1-3 misses per 200 if you re-ran enough times. Don't read C as "AI is perfect" - read it as "AI on clean inputs is roughly as good as a low-error human, and much cheaper per call."
- **Cost model is illustrative.** Penalty values (redelivery, spoilage, missed window) come from rough industry numbers. The relative gap between conditions is robust to the absolute values; the dollar figures are not portable to your business without recalibration.
- **One geography, one fleet mix.** 12-mile radius, 15 drivers across four vehicle types. Different scale or a different fleet composition could change the assignment dynamics.

## Pushback welcome

I built this because I was tired of arguments about AI ROI that didn't separate "the model is bad" from "we're pointing it at chaos." If you think the noise parameters are wrong, the cost model is off, the framing is loaded, or the conclusion doesn't generalize - open an issue or a PR. Replication runs with different models, different parameters, or different domains are the most useful contributions. The seed is fixed and the simulation is deterministic for the manual conditions, so disagreements about A and B should reduce to disagreements about parameter choice, which is exactly what I want to see argued in public.

The data CSV from the run that produced the table above is committed at `data/simulation_results.csv`.

## Files

- `config.py` - all parameters, with anchor sources inline. Read this first.
- `METHODOLOGY.md` - per-parameter rationale and sensitivity analysis.
- `run_simulation.py` - the simulation. Manual conditions are deterministic given the seed; AI conditions call out to Ollama.
- `live.py` - terminal live view with rich.
- `app.py` + `templates/index.html` - browser dashboard.
- `analyze.py` - statistical tests (B vs A, B vs D) + matplotlib charts to `data/charts/`.
- `data/simulation_results.csv` - the run behind the numbers above.
