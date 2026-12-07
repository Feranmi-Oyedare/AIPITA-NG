# AIPITA-NG

AIPITA-NG holds data-driven analysis of public-sector indicators in Nigeria. It covers five sectors, each in its own self-contained folder with its own README, `requirements.txt` and pipeline.

| Sector | Folder | What it does |
|---|---|---|
| Transport | [`transport/`](transport/) | Extracts state-level road transport data from NBS, FRSC and OECD/ITF reports, plus NiMet rainfall |
| Food security | [`food-security/`](food-security/) | A state-level early warning system for food price spikes |
| Road safety | [`road-safety/`](road-safety/) | Real-time forecasts of reported road deaths for Nigeria's 37 states |
| Employment | [`employment/`](employment/) | Nowcasting labour underutilisation under data scarcity, with a state vulnerability index |
| Electricity | [`electricity/`](electricity/) | Grid reliability estimates from satellite nighttime lights, grid generation and a Bayesian latent model |

## Using a sector

Each sector runs on its own. Start in its folder:

```bash
git clone https://github.com/<Feranmi-Oyedare>/AIPITA-NG.git
cd AIPITA-NG/<sector>
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

Then follow that sector's README.

## Data availability

Some sectors include processed datasets and model outputs. Raw source files, and data not included in the repository, are available on request: open an issue on this repository or contact [help@hamoye.org]. Each sector's README says exactly what is included.
