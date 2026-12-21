import streamlit as st
import pandas as pd
import io
import json
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from zoneinfo import ZoneInfo

st.set_page_config(page_title="Virág Rendelés & Készlet App", page_icon="🌸", layout="wide")

# === ADMIN JELSZAVAS VÉDELEM ===
admin_jelszo = st.secrets.get("ADMIN_JELSZO", "")
if admin_jelszo:
    if not st.session_state.get("admin_belepett", False):
        url_jelszo = st.query_params.get("admin", "")
        if url_jelszo == admin_jelszo:
            st.session_state["admin_belepett"] = True
        else:
            st.title("🔒 Admin belépés")
            beirt_jelszo = st.text_input("Add meg az admin jelszót:", type="password")
            if st.button("Belépés", type="primary"):
                if beirt_jelszo == admin_jelszo:
                    st.session_state["admin_belepett"] = True
                    st.rerun()
                else:
                    st.error("❌ Hibás jelszó!")
            st.stop()

import kategoria_seged
from kategoria_seged import (
    github_adatok,
    github_json_betoltes,
    github_json_mentes,
    biztosit_szotar_betoltve
)
from ful_kalkulacio import megjelenit_kalkulacio
from ful_keszlet import megjelenit_keszlet
from ful_ellenorzo import megjelenit_ellenorzo

ALAP_KATEGORIA_SZOTAR = {
    "phalaenopsis": "Orchidea", "orchidea": "Orchidea", "dendrobium": "Orchidea", "cymbidium": "Orchidea",
    "rosa": "Rózsa", "rózsa": "Rózsa", "kordana": "Rózsa",
    "cyclamen": "Ciklámen", "ciklámen": "Ciklámen",
    "kalanchoe": "Korallvirág", "korallvirág": "Korallvirág",
    "chrysanthemum": "Krizantém", "krizantém": "Krizantém",
    "tulipa": "Tulipán", "tulipán": "Tulipán",
    "hyacinthus": "Jácint", "jácint": "Jácint",
    "narcissus": "Nárcisz", "nárcisz": "Nárcisz",
    "begonia": "Begónia", "begónia": "Begónia",
    "gerbera": "Gerbera",
    "hortensia": "Hortenzia", "hydrangea": "Hortenzia",
    "ficus": "Zöldnövény", "monstera": "Zöldnövény", "dracaena": "Zöldnövény", "palm": "Zöldnövény", "pálma": "Zöldnövény", "zamioculcas": "Zöldnövény", "spathiphyllum": "Zöldnövény", "anthurium": "Zöldnövény",
    "cactus": "Kaktusz / Pozsgás", "kaktusz": "Kaktusz / Pozsgás", "succulent": "Kaktusz / Pozsgás", "echeveria": "Kaktusz / Pozsgás", "aloe": "Kaktusz / Pozsgás",
    "kaspó": "Kaspó / Kellék", "pot": "Kaspó / Kellék", "kerámia": "Kaspó / Kellék", "cserép": "Kaspó / Kellék", "föld": "Kaspó / Kellék", "tápoldat": "Kaspó / Kellék",
    "egynyári": "Kültéri / Egynyári", "muskátli": "Kültéri / Egynyári", "pelargonium": "Kültéri / Egynyári", "petunia": "Kültéri / Egynyári", "surfinia": "Kültéri / Egynyári", "levendula": "Kültéri / Egynyári", "lavandula": "Kültéri / Egynyári", "tuja": "Kültéri / Egynyári"
}

def kategoria_felismeres_biztos(nev):
    if not nev:
        return "Egyéb növény"
    s = str(nev).strip().lower()
    biztosit_szotar_betoltve()
    sajat = st.session_state.get("sajat_szotar", {})
    for k, v in sajat.items():
        if k.lower() in s:
            return v
    for k, v in ALAP_KATEGORIA_SZOTAR.items():
        if k in s:
            return v
    return "Egyéb növény"

def szamra_konvertal(val):
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().replace("\xa0", "").replace(" ", "").replace("Ft", "").replace("EUR", "").replace("€", "")
    if not s or s.lower() == "nan":
        return 0.0
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except Exception:
        return 0.0

def tabla_beolvasas_biztosan(uploaded_file):
    nev = uploaded_file.name.lower()
    raw_bytes = uploaded_file.getvalue()
    if nev.endswith(".csv"):
        for enc in ["utf-8-sig", "utf-8", "cp1250", "latin1"]:
            for sep in [";", ",", "\t"]:
                try:
                    df = pd.read_csv(io.BytesIO(raw_bytes), encoding=enc, sep=sep)
                    if len(df.columns) > 1:
                        return df
                except Exception:
                    continue
        return pd.read_csv(io.BytesIO(raw_bytes))
    else:
        return pd.read_excel(io.BytesIO(raw_bytes))

@st.cache_data(ttl=3600)
def leker_elo_arfolyamok(frissites_id=0):
    eur_huf = 395.0
    ron_huf = 79.0
    forras = "Alapértelmezett"
    try:
        url = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            xml_data = resp.read()
        root = ET.fromstring(xml_data)
        rates = {}
        for cube in root.findall(".//{*}Cube[@currency]"):
            rates[cube.attrib["currency"]] = float(cube.attrib["rate"])
        if "HUF" in rates:
            eur_huf = round(rates["HUF"], 2)
            forras = "EKB élő középárfolyam"
            if "RON" in rates and rates["RON"] > 0:
                ron_huf = round(rates["HUF"] / rates["RON"], 2)
    except Exception:
        pass
    return eur_huf, ron_huf, forras

defaults = {
    "tetelek": [],
    "feldolgozott_fajlok": set(),
    "transport_eur_osszeg": 0.0,
    "szkt_ft": 0,
    "mentett_szkt_betoltve": False,
    "hianyzik_transport": False,
    "banki_dij_ft": 0,
    "xls_uploader_key": 0,
    "foto_uploader_key": 0,
    "korabbi_up_key": 0,
    "korabbi_kategoria_df": None,
    "keszlet_beszerzes_df": None,
    "keszlet_eladas_df": None,
    "keszlet_kulfoldi_netto_ft": 0,
    "keszlet_betoltott_honap": None,
    "ellenorzo_bejovo_df": None,
    "ellenorzo_kimeno_df": None,
    "pipalt_szamlak": {},
    "merleg_hetek": [0, 0, 0, 0, 0],
    "merleg_kulfoldi_kezi_ft": 0,
    "merleg_magyar_kezi_ft": 0,
    "merleg_betoltott_honap": None,
    "eur_frissites_verzio": 0
}
for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v

if not st.session_state.get("github_pipalt_betoltve", False):
    token, _ = github_adatok()
    if token:
        mentett_pipak, sha = github_json_betoltes("pipalt_szamlak.json")
        if sha:
            st.session_state["gh_sha_pipalt_szamlak.json"] = sha
        if isinstance(mentett_pipak, dict):
            st.session_state["pipalt_szamlak"].update(mentett_pipak)
    st.session_state["github_pipalt_betoltve"] = True

with st.sidebar:
    st.title("🌸 Virág Kalkulátor")
    if admin_jelszo:
        if st.button("🔒 Kijelentkezés", use_container_width=True):
            st.session_state["admin_belepett"] = False
            st.query_params.clear()
            st.rerun()

    st.divider()
    st.subheader("🔑 API & Árfolyamok")
    alap_api = st.secrets.get("GEMINI_API_KEY", "")
    api_key = st.text_input("Google Gemini API kulcs:", value=alap_api, type="password")

    elo_eur, elo_ron, arf_forras = leker_elo_arfolyamok(st.session_state["eur_frissites_verzio"])
    if st.button("🔄 Árfolyamok frissítése most", use_container_width=True):
        st.session_state["eur_frissites_verzio"] += 1
        for k in ["oldalsav_eur_txt", "kalk_kezi_eur", "editor_alap_df", "editor_alap_kulcs"]:
            st.session_state.pop(k, None)
        st.rerun()

    if "oldalsav_eur_txt" not in st.session_state:
        st.session_state["oldalsav_eur_txt"] = f"{elo_eur:.2f}"

    eur_szoveg = st.text_input(f"EUR árfolyam (Ft) [{arf_forras}]:", key="oldalsav_eur_txt")
    eur_arfolyam = szamra_konvertal(eur_szoveg)
    if eur_arfolyam < 200.0:
        eur_arfolyam = elo_eur

    st.session_state["ron_arfolyam"] = elo_ron
    st.caption(f"Aktuális RON árfolyam (Viber LEI): **{elo_ron:.2f} Ft**")

    st.divider()
    st.subheader("⚙️ Költség átalányok")
    banki_dij_szazalek = st.number_input("Banki átutalási díj (%):", min_value=0.0, max_value=10.0, value=0.60, step=0.05)
    havi_fix_szazalek = st.number_input("Havi fix költség átalány (%):", min_value=0.0, max_value=20.0, value=1.50, step=0.10)

    st.divider()
    token, repo = github_adatok()
    if token and repo:
        st.success(f"☁️ Felhő szinkron aktív ({repo})")
    else:
        st.warning("⚠️ GitHub felhő nincs beállítva (Secrets)")

tab1, tab2, tab3 = st.tabs(["🧮 Napi Kalkuláció", "📊 Készlet & Eladás Összevetés", "🧾 Bejövő Számla Ellenőrző"])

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
