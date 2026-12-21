import streamlit as st
import pandas as pd
import io
import json
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

st.set_page_config(page_title="Virág Rendelés & Készlet App", page_icon="🌿", layout="wide")

# === 1. ADMIN JELSZAVAS VÉDELEM ===
admin_jelszo = ""
try:
    admin_jelszo = str(st.secrets.get("ADMIN_JELSZO", "")).strip()
except Exception:
    admin_jelszo = ""

if admin_jelszo:
    url_admin = str(st.query_params.get("admin", "")).strip()
    if url_admin == admin_jelszo:
        st.session_state["admin_belepett"] = True

    if not st.session_state.get("admin_belepett", False):
        st.title("🔒 Admin Belépés")
        st.info("Az oldal megtekintéséhez add meg az adminisztrátori jelszót.")
        with st.form("admin_login_form"):
            beirt_jelszo = st.text_input("Jelszó:", type="password")
            belepes_gomb = st.form_submit_button("Belépés", type="primary")
            if belepes_gomb:
                if beirt_jelszo.strip() == admin_jelszo:
                    st.session_state["admin_belepett"] = True
                    st.rerun()
                else:
                    st.error("❌ Hibás jelszó!")
        st.stop()

# === 2. SEGÉDFÜGGVÉNYEK ÉS KATEGÓRIA SZÓTÁR ===
import kategoria_seged
from kategoria_seged import github_adatok, github_json_betoltes, github_json_mentes

ALAP_KATEGORIA_SZOTAR = {
    "Orchidea": ["phalaenopsis", "orchidea", "dendrobium", "cymbidium", "vanda", "miltonia", "cambria", "oncidium"],
    "Rózsa": ["rosa", "rózsa", "kordana"],
    "Ciklámen": ["cyclamen", "ciklámen"],
    "Korallvirág": ["kalanchoe", "korallvirág", "rosalina"],
    "Kaktusz & Pozsgás": ["kaktusz", "cactus", "succulent", "pozsgás", "echeveria", "aloe", "haworthia", "crassula", "sedum", "sempervivum", "sansevieria", "zamioculcas"],
    "Zöld növény": ["ficus", "monstera", "philodendron", "dracaena", "yucca", "palm", "pálma", "fern", "páfrány", "hedera", "borostyán", "calathea", "maranta", "spathiphyllum", "anthurium", "dieffenbachia", "aglaonema", "pothos", "scindapsus", "epipremnum", "schefflera", "syngonium", "peperomia", "pilea", "chlorophytum"],
    "Virágzó cserepes": ["begonia", "begónia", "saintpaulia", "fokföldi", "hibiscus", "hibiszkusz", "azalea", "azálea", "hydrangea", "hortenzia", "chrysanthemum", "krizantém", "gerbera", "primula", "kankalin", "pelargonium", "muskátli", "petunia", "petúnia", "dipladenia", "mandevilla", "bougainvillea", "guzmania", "vriesea", "bromelia", "poinsettia", "mikulásvirág", "schlumbergera", "karácsonyi kaktusz", "amaryllis", "hippeastrum", "jácint", "hyacinthus", "nárcisz", "narcissus", "tulipán", "tulipa", "muscari"],
    "Kaspó / Kellék": ["kaspó", "cserép", "tál", "kosár", "föld", "tápoldat", "kellék", "szalag", "papír", "fólia", "tűzőhab", "oasis", "pot", "ceramic", "glass", "üveg"],
}

def kategoria_felismeres_biztos(nev):
    if not nev:
        return "Egyéb"
    s = str(nev).strip().lower()
    sajat = st.session_state.get("sajat_szotar", {})
    for kulcs, kat in sajat.items():
        if kulcs.lower() in s:
            return kat
    if hasattr(kategoria_seged, "kategoria_felismeres"):
        try:
            res = kategoria_seged.kategoria_felismeres(nev)
            if res and res != "Egyéb":
                return res
        except Exception:
            pass
    for kat, kulcsszavak in ALAP_KATEGORIA_SZOTAR.items():
        if any(k in s for k in kulcsszavak):
            return kat
    return "Egyéb"

def szamra_konvertal(ertek):
    if ertek is None or (isinstance(ertek, float) and pd.isna(ertek)):
        return 0.0
    if isinstance(ertek, (int, float)):
        return float(ertek)
    s = str(ertek).strip().replace("\xa0", "").replace(" ", "").replace("Ft", "").replace("EUR", "").replace("€", "").replace(",", ".")
    if not s or s.lower() == "nan":
        return 0.0
    try:
        return float(s)
    except Exception:
        return 0.0

def tabla_beolvasas_biztosan(fajl):
    nev = fajl.name.lower()
    tartalom = fajl.getvalue()
    if nev.endswith(".csv"):
        for enc in ["utf-8-sig", "utf-8", "cp1250", "latin1"]:
            for sep in [";", ",", "\t"]:
                try:
                    df = pd.read_csv(io.BytesIO(tartalom), encoding=enc, sep=sep)
                    if len(df.columns) > 1:
                        return df
                except Exception:
                    continue
        return pd.read_csv(io.BytesIO(tartalom))
    return pd.read_excel(io.BytesIO(tartalom))

@st.cache_data(ttl=1800)
def leker_elo_arfolyamok():
    eur_val = 395.0
    ron_val = 79.5
    try:
        req = urllib.request.Request("https://api.frankfurter.app/latest?from=EUR&to=HUF,RON", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            adat = json.loads(resp.read().decode("utf-8"))
            rates = adat.get("rates", {})
            if "HUF" in rates:
                eur_val = round(float(rates["HUF"]), 2)
                if "RON" in rates and float(rates["RON"]) > 0:
                    ron_val = round(eur_val / float(rates["RON"]), 2)
    except Exception:
        pass
    return eur_val, ron_val

# === 3. MUNKAMENET VÁLTOZÓK INICIALIZÁLÁSA ===
defaults = {
    "tetelek": list(),
    "feldolgozott_fajlok": set(),
    "transport_eur_osszeg": 0.0,
    "szkt_ft": 0,
    "mentett_szkt_betoltve": False,
    "hianyzik_transport": False,
    "banki_dij_ft": 0,
    "xls_uploader_key": 0,
    "foto_uploader_key": 0,
    "korabbi_kategoria_df": None,
    "keszlet_beszerzes_df": None,
    "keszlet_eladas_df": None,
    "keszlet_kulfoldi_netto_ft": 0,
    "keszlet_betoltott_honap": None,
    "ellenorzo_bejovo_df": None,
    "ellenorzo_kimeno_df": None,
    "pipalt_szamlak": dict(),
    "sajat_szotar": dict(),
    "merleg_hetek": [0, 0, 0, 0, 0],
    "merleg_kulfoldi_kezi_ft": 0,
    "merleg_betoltott_honap": None,
}
for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v

if not st.session_state.get("github_kezdo_betoltve", False):
    token, _ = github_adatok()
    if token:
        szotar_adat, _ = github_json_betoltes("sajat_szotar.json")
        if isinstance(szotar_adat, dict):
            st.session_state["sajat_szotar"].update(szotar_adat)
        pipalt_adat, _ = github_json_betoltes("pipalt_szamlak.json")
        if isinstance(pipalt_adat, dict):
            st.session_state["pipalt_szamlak"].update(pipalt_adat)
    st.session_state["github_kezdo_betoltve"] = True

# === 4. OLDALSÁV BEÁLLÍTÁSOK ===
with st.sidebar:
    if admin_jelszo and st.session_state.get("admin_belepett", False):
        if st.button("🔒 Kijelentkezés", use_container_width=True):
            st.session_state["admin_belepett"] = False
            st.rerun()
        st.divider()

    st.header("⚙️ Beállítások & Árfolyam")
    elo_eur, elo_ron = leker_elo_arfolyamok()

    if "eur_arfolyam_str" not in st.session_state:
        st.session_state["eur_arfolyam_str"] = f"{elo_eur:.2f}"
    if "ron_arfolyam_str" not in st.session_state:
        st.session_state["ron_arfolyam_str"] = f"{elo_ron:.2f}"

    if st.button("🔄 Árfolyamok frissítése most", use_container_width=True):
        leker_elo_arfolyamok.clear()
        uj_eur, uj_ron = leker_elo_arfolyamok()
        st.session_state["eur_arfolyam_str"] = f"{uj_eur:.2f}"
        st.session_state["ron_arfolyam_str"] = f"{uj_ron:.2f}"
        st.session_state.pop("editor_alap_df", None)
        st.session_state.pop("editor_alap_kulcs", None)
        st.rerun()

    eur_beirt = st.text_input("EUR árfolyam (Ft):", key="eur_arfolyam_str")
    eur_arfolyam = szamra_konvertal(eur_beirt)
    if eur_arfolyam <= 0:
        eur_arfolyam = elo_eur

    ron_beirt = st.text_input("RON (LEI) árfolyam (Ft):", key="ron_arfolyam_str")
    ron_arfolyam = szamra_konvertal(ron_beirt)
    if ron_arfolyam <= 0:
        ron_arfolyam = elo_ron

    st.divider()
    st.subheader("💰 Költség százalékok")
    banki_dij_szazalek = st.number_input("Banki átutalási díj (%):", min_value=0.0, max_value=10.0, value=0.60, step=0.05)
    havi_fix_szazalek = st.number_input("Havi fix költség átalány (%):", min_value=0.0, max_value=20.0, value=1.50, step=0.10)

    st.divider()
    api_key = ""
    try:
        api_key = str(st.secrets.get("GEMINI_API_KEY", "")).strip()
    except Exception:
        api_key = ""
    if not api_key:
        api_key = st.text_input("Google Gemini API kulcs:", type="password")
    else:
        st.success("🔑 Gemini API kulcs betöltve")

    st.divider()
    st.subheader("📚 Saját Kategória Szótár")
    token, _ = github_adatok()
    if token:
        st.caption("☁️ Felhő szinkron aktív (GitHub)")
    with st.expander("➕ Új szótár szabály felvétele"):
        uj_kulcs = st.text_input("Kulcsszó a terméknévben (pl. 'monstera'):", key="szot_kulcs").strip().lower()
        uj_kat = st.selectbox("Kategória:", list(ALAP_KATEGORIA_SZOTAR.keys()) + ["Egyéb"], key="szot_kat")
        if st.button("💾 Mentés a szótárba", use_container_width=True) and uj_kulcs:
            st.session_state["sajat_szotar"][uj_kulcs] = uj_kat
            if token:
                github_json_mentes("sajat_szotar.json", st.session_state["sajat_szotar"], "Sajat szotar frissitese")
            st.toast(f"✅ Mentve: '{uj_kulcs}' -> {uj_kat}")
            st.rerun()

# === 5. FŐ OLDAL ÉS FÜLEK ===
st.title("🌿 Virág Rendelés, Árazás & Készletkezelő")

from ful_kalkulacio import megjelenit_kalkulacio
from ful_keszlet import megjelenit_keszlet
from ful_ellenorzo import megjelenit_ellenorzo

tab1, tab2, tab3 = st.tabs([
    "🧮 Napi Kalkuláció & Viber Árlista",
    "📊 Készlet & Eladás Összevetés",
    "🧾 Bejövő Számla Ellenőrző & ÁFA Mérleg"
])

with tab1:
    megjelenit_kalkulacio(
        api_key=api_key,
        eur_arfolyam=eur_arfolyam,
        kategoria_felismeres=kategoria_felismeres_biztos,
        szamra_konvertal=szamra_konvertal,
        banki_dij_szazalek=banki_dij_szazalek,
        havi_fix_szazalek=havi_fix_szazalek
    )

with tab2:
    megjelenit_keszlet(
        KATEGORIA_SZOTAR=ALAP_KATEGORIA_SZOTAR,
        kategoria_felismeres=kategoria_felismeres_biztos,
        szamra_konvertal=szamra_konvertal,
        tabla_beolvasas_biztosan=tabla_beolvasas_biztosan
    )

with tab3:
    megjelenit_ellenorzo(
        szamra_konvertal=szamra_konvertal,
        tabla_beolvasas_biztosan=tabla_beolvasas_biztosan
    )
