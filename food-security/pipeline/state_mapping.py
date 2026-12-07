"""
Canonical PCODE -> state name mapping for Nigeria (36 states + FCT).
Derived from OCHA COD-AB (ITOS/UGA), verified against CHIRPS n_pixels
(land-area proxy) against official state land-area rankings:
  NG027 (largest n_pixels=2294) -> Niger  (actual largest state, 76,363 km2) match
  NG008 (2nd largest, 2190)     -> Borno  (actual 2nd largest, 70,898 km2)  match
"""

PCODE_TO_STATE = {
    "NG001": "Abia", "NG002": "Adamawa", "NG003": "Akwa Ibom", "NG004": "Anambra",
    "NG005": "Bauchi", "NG006": "Bayelsa", "NG007": "Benue", "NG008": "Borno",
    "NG009": "Cross River", "NG010": "Delta", "NG011": "Ebonyi", "NG012": "Edo",
    "NG013": "Ekiti", "NG014": "Enugu", "NG015": "Federal Capital Territory",
    "NG016": "Gombe", "NG017": "Imo", "NG018": "Jigawa", "NG019": "Kaduna",
    "NG020": "Kano", "NG021": "Katsina", "NG022": "Kebbi", "NG023": "Kogi",
    "NG024": "Kwara", "NG025": "Lagos", "NG026": "Nasarawa", "NG027": "Niger",
    "NG028": "Ogun", "NG029": "Ondo", "NG030": "Osun", "NG031": "Oyo",
    "NG032": "Plateau", "NG033": "Rivers", "NG034": "Sokoto", "NG035": "Taraba",
    "NG036": "Yobe", "NG037": "Zamfara",
}

# Canonical spine: 36 states + FCT, alphabetical
STATES_36_PLUS_FCT = sorted(PCODE_TO_STATE.values())

# Common alternate spellings seen across sources (ACLED, WFP, NBS) -> canonical
STATE_NAME_ALIASES = {
    "Abuja": "Federal Capital Territory",
    "FCT": "Federal Capital Territory",
    "Federal Capital Territory": "Federal Capital Territory",
    "AkwaIbom": "Akwa Ibom",
    "Akwa-Ibom": "Akwa Ibom",
    "CrossRiver": "Cross River",
    "Cross-River": "Cross River",
    "Nassarawa": "Nasarawa",
}

def normalize_state(name: str) -> str:
    if name is None:
        return None
    name = str(name).strip()
    return STATE_NAME_ALIASES.get(name, name)
