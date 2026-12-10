"""Shared settings for FarmToPlate."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW_DIR = ROOT / "data" / "raw"
DB_PATH = ROOT / "data" / "farmtoplate.db"
EXPORT_DIR = ROOT / "reports"

# data.gov.in (Open Government Data Platform India).
# The public sample key only returns 10 rows per request. Register for a free key
# at https://data.gov.in and put it in the DATA_GOV_API_KEY environment variable.
SAMPLE_KEY = "579b464db66ec23bdd000001cdd3946e44ce4aad7209ff7b23ac571b"
API_KEY = os.getenv("DATA_GOV_API_KEY", SAMPLE_KEY)

# Daily mandi prices, history (all years, all states)
HISTORY_RESOURCE = "35985678-0d79-46b4-9ed6-6f13308a1d24"
# Today's mandi prices (refreshed every day)
TODAY_RESOURCE = "9ef84268-d588-465a-a308-a864a43d0070"

STATE = "Telangana"

# The 10 vegetables every Hyderabad kitchen buys, with names people use at the market
COMMODITIES = {
    "Tomato": {"telugu": "టమాటా (Tamata)", "hindi": "Tamatar"},
    "Onion": {"telugu": "ఉల్లిపాయ (Ullipaya)", "hindi": "Pyaaz"},
    "Potato": {"telugu": "బంగాళదుంప (Bangaladumpa)", "hindi": "Aloo"},
    "Green Chilli": {"telugu": "పచ్చిమిర్చి (Pachimirchi)", "hindi": "Hari Mirch"},
    "Brinjal": {"telugu": "వంకాయ (Vankaya)", "hindi": "Baingan"},
    "Bhindi(Ladies Finger)": {"telugu": "బెండకాయ (Bendakaya)", "hindi": "Bhindi"},
    "Cabbage": {"telugu": "క్యాబేజీ (Cabbage)", "hindi": "Patta Gobhi"},
    "Cauliflower": {"telugu": "కాలీఫ్లవర్ (Cauliflower)", "hindi": "Phool Gobhi"},
    "Carrot": {"telugu": "క్యారెట్ (Carrot)", "hindi": "Gajar"},
    "Beans": {"telugu": "బీన్స్ (Beans)", "hindi": "French Beans"},
}

# Districts that make up Greater Hyderabad's markets
HYDERABAD_DISTRICTS = ["Hyderabad", "Rangareddi", "Medchal", "Medchal-Malkajgiri", "Sangareddy"]

# Rough cost for a farmer to move produce by small goods vehicle (Rs per quintal per km)
TRANSPORT_RS_PER_QTL_KM = 2.0
