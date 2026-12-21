# Methane Catalytic Pyrolysis — Techno-Economic Model

Techno-economic model for methane catalytic pyrolysis (turquoise hydrogen) over an
iron-ore catalyst, integrated with 100% H₂-DRI/EAF steelmaking, solid-graphite
thermal storage and behind-the-meter renewables.

```
CH₄ → C (graphite) + 2H₂        ΔH = +74.8 kJ/mol
```

The model is first-principles rather than correlation-driven: NASA 7-term
polynomial thermodynamics, Gibbs-energy equilibrium, and reduction stoichiometry
derived from the iron oxide actually selected, feeding a reconciled energy balance
and a discounted cash-flow model.

> ### ⚠️ Disclaimer
>
> **This is a research model, not investment or engineering advice.** Its outputs
> are indicative estimates built from public literature and published benchmarks.
> They have not been validated against a built plant, vendor quotations, or a
> site-specific engineering study, and they carry uncertainty bands wide enough to
> change the sign of a business case.
>
> Do not use this software, or anything derived from it, as a basis for investment,
> procurement, engineering or policy decisions. Anyone doing so does it entirely at
> their own risk. See [LICENSE](LICENSE) for the full warranty disclaimer and
> limitation of liability.

## Running the dashboard

The primary interface is a Streamlit app with nine navigable pages.

```bash
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate

pip install -r requirements.txt
pip install -e .                  # makes the model package importable

streamlit run app/Home.py
```

It opens at `http://localhost:8501`.

### Pages

| Page | What it covers |
|---|---|
| Home | System overview, scale/reactor/feedstock controls, headline LCOP |
| Methane Pyrolysis | Reactor performance, energy balance, LCOH build-up |
| DRI Process | H₂ direct reduction, ore stoichiometry, metallisation |
| EAF & Steel | Melting energy, electrode and flux consumption, liquid steel cost |
| Thermal Energy Storage | Graphite battery sizing, dispatch, round-trip economics |
| Integrated TEA | Full DCF — NPV, IRR, payback, CAPEX/OPEX breakdown |
| Scenario Explorer | Sobol sensitivity, multi-parameter sweeps |
| Regional Comparison | Location-driven energy and feedstock cost deltas |
| Graphite Market Absorption | Whether the co-product graphite can actually be sold |

## Using the model as a library

```python
from methane_catalytic_pyrolysis_model.integration.system_controller import (
    IntegratedSystemController, IntegratedSystemConfig,
)

cfg = IntegratedSystemConfig(steel_tpy=100_000, ore_type='hematite')
result = IntegratedSystemController(cfg).run()   # includes the enhanced analysis

print(f"LCOP: ${result['economics']['LCOP_steel_usd_per_t']:.0f}/t steel")
```

### Iron ore feedstock

Reduction stoichiometry follows the oxide, because one mole of H₂ strips one mole
of lattice oxygen — so the O:Fe ratio sets hydrogen demand directly.

| Ore | Formula | O:Fe | H₂ vs hematite |
|---|---|---|---|
| Hematite | Fe₂O₃ | 1.500 | — |
| Magnetite | Fe₃O₄ | 1.333 | −11.1% |
| Wüstite | FeO | 1.000 | −33.3% |

## Indicative results

Base case — 100 kt/yr liquid steel, hematite DR pellets, default price deck.
The model's currency is **Australian dollars**; some default inputs were sourced in
USD and have not yet been converted, so treat the figures as indicative in A$.

```
LCOP, green steel            ~A$862 /t liquid steel
LCOH, commodity benchmark    ~A$2.02 /kg H₂
LCOH, before carbon credit   ~A$3.67 /kg H₂
CO₂, cradle-to-gate          ~219 kg/t  (vs BF-BOF 2,380, DRI-EAF 1,470 — worldsteel 2025)
```

The pyrolysis reactor is heated by induction by default (Hazer's design), so thermal
storage serves only the DRI heat duty; `mp_heating_mode='heated_solids'` lets storage
serve the reaction heat too. The CO₂ figure omits upstream natural gas, so the saving
against the benchmarks is an upper bound.

For reference, the model carries BF-BOF at **536/t** for Australia — a figure sourced in
USD and not yet converted to A$, so the gap to it is understated. These
figures move substantially with scale: process-plant CAPEX follows a 0.65 power
law, so unit capital cost falls as capacity rises. Treat every number here as
indicative of the model's current calibration, not as a forecast — and read the
disclaimer above before quoting any of them.

## Tests

```bash
pytest
```

Collection is scoped to the test package by `pytest.ini`. Six failures are known
and pre-existing in the reactor, thermodynamics, TES and steel modules; they are
not regressions from recent work.

## Project structure

```
mp_technoeconomic_model/
├── app/                                   # Streamlit dashboard
│   ├── Home.py                            # entry point
│   ├── pages/                             # the eight analysis pages
│   └── utils/                             # shared sidebar controls, chart helpers
│
├── methane_catalytic_pyrolysis_model/     # model package
│   ├── core/                              # thermodynamics, kinetics, reactors, separation
│   ├── plant/                             # integrated pyrolysis plant
│   ├── steel/                             # H₂-DRI shaft furnace, EAF
│   ├── energy/                            # graphite TES, heat recovery, grid interface
│   ├── economics/                         # LCOH, LCOP, DCF, graphite ledger
│   ├── constants/                         # physical, process and economic constants
│   ├── integration/                       # system controller, reconciled energy balance
│   ├── optimization/                      # graphite allocation, RE + storage sizing
│   ├── analysis/                          # sensitivity frameworks
│   └── tests/                             # unit and integration tests
│
├── literature_sources.yaml                # source-tracked parameter provenance
├── requirements.txt
├── pytest.ini
└── setup.py
```

## References

1. Bhaskar et al. (2022). "Techno-economic analysis of hydrogen direct reduction
   integrated with electric arc furnace." *Journal of Cleaner Production*.
2. Lumbers et al. (2024). "Techno-economic analysis of turquoise hydrogen in the
   Pilbara." *International Journal of Hydrogen Energy*.
3. US Patent 2024/0327212 A1: "Process for Producing Hydrogen and Graphitic Carbon
   from Hydrocarbons."
4. Antora Energy. "Solid Carbon Thermal Battery." antora.energy

Parameter-level provenance, including source quality grading, is tracked in
[literature_sources.yaml](literature_sources.yaml).

## License

See [LICENSE](LICENSE).
