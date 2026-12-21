import streamlit as st
import re
import io
import pandas as pd
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from kategoria_seged import okos_kategoria_felismeres, szotar_oldalsav_ui
from ful_kalkulacio import megjelenit_kalkulacio
from ful_keszlet import megjelenit_keszlet
from ful_ellenorzo import megjelenit_ellenorzo

st.set_page_config(
    page_title="Virág Rendelés & Készlet App",
    page_icon="🌿",
    layout="wide"
)

KATEGORIA_SZOTAR = {
    "phalaenopsis": "Orchidea", "phala": "Orchidea", "orchi": "Orchidea",
    "orhidea": "Orchidea", "orchidea": "Orchidea", "cymbidium": "Orchidea",
    "dendrobium": "Orchidea", "angel": "Orchidea", "hyacint": "Hyacint (Jácint)",
    "hyacinth": "Hyacint (Jácint)", "jacint": "Hyacint (Jácint)",
    "jácint": "Hyacint (Jácint)", "játcint": "Hyacint (Jácint)",
    "kalandiva": "Korallvirág", "kalanchoe": "Korallvirág", "korall": "Korallvirág",
    "rosa": "Rózsa", "rózsa": "Rózsa", "rozsa": "Rózsa",
    "schlumbergera": "Schlumbergera (Karácsonyi kaktusz)",
    "karácsonyi": "Schlumbergera (Karácsonyi kaktusz)",
    "karacsonyi": "Schlumbergera (Karácsonyi kaktusz)",
    "cyclamen": "Ciklámen", "ciklamen": "Ciklámen", "ciklámen": "Ciklámen",
    "ciki": "Ciklámen", "anthurium": "Anthurium", "flamingo": "Anthurium",
    "spathiphyllum": "Spathiphyllum", "spatiphyllum": "Spathiphyllum",
    "spathyphillum": "Spathiphyllum", "spathy": "Spathiphyllum",
    "picea": "Fenyő / Tuja", "pice": "Fenyő / Tuja", "chamaecyparis": "Fenyő / Tuja",
    "tuja": "Fenyő / Tuja", "araucaria": "Araucaria", "zamioculcas": "Zamioculcas",
    "zamiaculcas": "Zamioculcas", "zamia": "Zamioculcas", "sansevieria": "Sansevieria",
    "sansaveria": "Sansevieria", "sansavrieria": "Sansevieria",
    "amarilis": "Amarillisz", "amaryllis": "Amarillisz", "azalea": "Azálea",
    "bromelia": "Bromélia", "bromélia": "Bromélia", "guzmania": "Guzmania",
    "guzmánia": "Guzmania", "vriesea": "Vriesea", "calathea": "Calathea",
    "calatea": "Calathea", "dracena": "Dracéna", "dracéna": "Dracéna",
    "dracaena": "Dracéna", "ficus": "Fikusz", "ficusz": "Fikusz",
    "helleborus": "Helleborus (Hunyor)", "mikulas": "Mikulásvirág",
    "mikulás": "Mikulásvirág", "poinsettia": "Mikulásvirág",
    "tillandsia": "Tillandsia", "tillandisa": "Tillandsia", "yucca": "Yucca",
    "liliom": "Liliom", "lilium": "Liliom", "ardisia": "Ardisia",
    "fokföldi": "Fokföldi ibolya", "saintpaulia": "Fokföldi ibolya",
    "echeveria": "Pozsgás / Echeveria", "pozsgás": "Pozsgás / Echeveria",
    "rododendron": "Rododendron", "rhododendron": "Rododendron",
    "cycas": "Cycas", "hedera": "Borostyán (Hedera)",
    "kaspó": "Kaspó / Kellék", "kaspo": "Kaspó / Kellék",
    "dekoracio": "Dekoráció / Összeültetés", "összeültetés": "Dekoráció / Összeültetés"
}

def kategoria_felismeres(nev):
    return okos_kategoria_felismeres(nev, KATEGORIA_SZOTAR)

def szamra_konvertal(ertek):
    if pd.isna(ertek) or ertek is None:
        return 0.0
    if isinstance(ertek, (int, float)):
        return float(ertek)
    szoveg = str(ertek).strip().replace(",", ".")
    tisztitott = re.sub(r"[^\d.-]", "", szoveg)
    try:
        return float(tisztitott) if tisztitott else 0.0
    except ValueError:
        return 0.0

def tabla_beolvasas_biztosan(uploaded_file):
    name = uploaded_file.name.lower()
    raw_bytes = uploaded_file.getvalue()
    if name.endswith((".xls", ".xlsx")):
        return pd.read_excel(io.BytesIO(raw_bytes))
    for enc in ["utf-8-sig", "utf-8", "cp1250", "latin2", "iso-8859-2"]:
        try:
            text = raw_bytes.decode(enc)
            for sep in [",", ";", "\t"]:
                try:
                    df = pd.read_csv(io.StringIO(text), sep=sep)
                    if len(df.columns) > 1:
                        df.columns = [str(c).replace("\ufeff", "").strip() for c in df.columns]
                        return df
                except Exception:
                    continue
        except Exception:
            continue
    raise ValueError("Nem sikerült értelmezni a fájl formátumát vagy karakterkódolását.")

@st.cache_data(ttl=1800)
def leker_cib_arfolyamok():
    eredmeny = {"FX": None, "COMMERCIAL": None, "CASH": None, "RON": None, "forras": None, "idopont": None}
    ma = datetime.now()
    kezdet = (ma - timedelta(days=14)).strftime("%Y%m%d")
    veg = ma.strftime("%Y%m%d")
    alap_url = "https://www.cib.hu/exportExchangeRatesArchive/"
    fejlecek = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/xml,text/xml,*/*;q=0.8"
    }
    for tipus in ["FX", "COMMERCIAL", "CASH"]:
        try:
            url = f"{alap_url}CIB-HUF-EUR-{kezdet}-{veg}-{tipus}.xml"
            req = urllib.request.Request(url, headers=fejlecek)
            with urllib.request.urlopen(req, timeout=6) as resp:
                xml_data = resp.read()
            if xml_data and len(xml_data.strip()) > 10:
                root_xml = ET.fromstring(xml_data)
                eladasi = [
                    float(e.text.strip().replace(",", "."))
                    for e in root_xml.iter()
                    if ("sell" in e.tag.lower() or "elad" in e.tag.lower()) and e.text
                ]
                if eladasi:
                    eredmeny[tipus] = eladasi[-1]
                    eredmeny["forras"] = "CIB Bank (élő)"
        except Exception:
            pass

    try:
        ekb_url = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
        req_ekb = urllib.request.Request(ekb_url, headers=fejlecek)
        with urllib.request.urlopen(req_ekb, timeout=6) as resp:
            ekb_xml = ET.fromstring(resp.read())
        ratak = {}
        for elem in ekb_xml.iter():
            if elem.attrib.get("currency") and elem.attrib.get("rate"):
                ratak[elem.attrib["currency"]] = float(elem.attrib["rate"])
        if "HUF" in ratak:
            if not eredmeny["FX"]:
                eredmeny["FX"] = round(ratak["HUF"] * 1.031, 2)
                eredmeny["forras"] = "EKB közép + 3,1% (CIB becsült)"

            if "RON" in ratak and ratak["RON"] > 0:
                eredmeny["RON"] = round((ratak["HUF"] / ratak["RON"]) * 0.9755, 2)

    except Exception:
        pass

    if eredmeny["FX"]:
        eredmeny["idopont"] = datetime.now().strftime("%Y.%m.%d. %H:%M")
    return eredmeny


# === SESSION STATE INICIALIZÁLÁS ===
defaults = {
    "tetelek": [], "feldolgozott_fajlok": set(), "transport_eur_osszeg": 0.0,
    "szkt_ft": 0, "banki_dij_ft": 0, "korabbi_kategoria_df": None,
    "hianyzik_transport": False,
    "foto_uploader_key": 0, "keszlet_beszerzes_df": None, "keszlet_eladas_df": None,
    "ellenorzo_bejovo_df": None, "ellenorzo_kimeno_df": None, "pipalt_szamlak": {},
    "keszlet_kulfoldi_netto_ft": 0, "merleg_hetek": [0, 0, 0, 0, 0],
    "merleg_kulfoldi_kezi_ft": 0, "merleg_kulfoldi_kezi_eur": 0.0,
    "merleg_magyar_kezi_brutto_ft": 0
}
for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v

if not st.session_state.get("github_pipalt_betoltve", False):
    from kategoria_seged import github_adatok, github_pipalt_betoltes
    token, _ = github_adatok()
    if token:
        mentett_pipak = github_pipalt_betoltes()
        if mentett_pipak:
            st.session_state["pipalt_szamlak"].update(mentett_pipak)
    st.session_state["github_pipalt_betoltve"] = True

with st.sidebar:
    st.header("⚙️ Beállítások")
    default_api_key = st.secrets.get("GEMINI_API_KEY", "") if hasattr(st, "secrets") else ""
    api_key = st.text_input("Google Gemini API kulcs (számlafotókhoz):", value=default_api_key, type="password")
    st.divider()
    arfolyamok = leker_cib_arfolyamok()
    alap_fx = arfolyamok["FX"] if arfolyamok["FX"] else 378.0
    if st.button("🔄 Árfolyamok frissítése most", use_container_width=True):
        leker_cib_arfolyamok.clear()
        st.session_state.pop("ron_arfolyam_input", None)
        st.session_state.pop("eur_arfolyam_input", None)
        st.session_state.pop("eur_arfolyam_txt", None)
        st.session_state.pop("editor_alap_df", None)
        st.session_state.pop("editor_alap_kulcs", None)
        st.rerun()

    biztos_eur = max(250.0, min(1000.0, float(alap_fx)))
    if "eur_arfolyam_txt" not in st.session_state:
        st.session_state["eur_arfolyam_txt"] = f"{biztos_eur:.2f}"

    def _oldalsav_eur_valtozott():
        nyers = str(st.session_state.get("eur_arfolyam_txt", "")).strip().replace(",", ".")
        tisztitott = re.sub(r"[^\d.]", "", nyers)
        try:
            val = float(tisztitott) if tisztitott else biztos_eur
        except ValueError:
            val = biztos_eur
        if val < 250.0 or val > 1000.0:
            val = biztos_eur
        st.session_state["eur_arfolyam_txt"] = f"{val:.2f}"

    eur_szoveg = st.text_input("Alkalmazott EUR árfolyam (Ft):", key="eur_arfolyam_txt", on_change=_oldalsav_eur_valtozott)
    try:
        eur_arfolyam = float(re.sub(r"[^\d.]", "", str(eur_szoveg).replace(",", ".")))
    except ValueError:
        eur_arfolyam = biztos_eur
    if eur_arfolyam < 250.0 or eur_arfolyam > 1000.0:
        eur_arfolyam = biztos_eur
    st.session_state["eur_arfolyam_input"] = eur_arfolyam

    alap_ron = float(arfolyamok["RON"]) if arfolyamok.get("RON") else 76.0
    biztos_ron = max(10.0, min(200.0, alap_ron))
    if "ron_arfolyam_input" not in st.session_state or float(st.session_state["ron_arfolyam_input"]) < 10.0:
        st.session_state["ron_arfolyam_input"] = biztos_ron
    ron_arfolyam = st.number_input("1 RON (LEI) hány Ft? (HUF/RON):", min_value=10.0, max_value=200.0, step=0.01, key="ron_arfolyam_input")
    st.divider()
    st.subheader("🏦 Banki & Havi Költség Sablon")
    banki_dij_szazalek = st.number_input(
        "Banki utalási díj + illeték (%):",
        min_value=0.0, max_value=10.0, value=0.60, step=0.05,
        key="banki_dij_szazalek_input"
    )
    havi_fix_szazalek = st.number_input(
        "Havi fix beszállítói költség (%):",
        min_value=0.0, max_value=20.0, value=1.50, step=0.10,
        key="havi_fix_szazalek_input"
    )

    szotar_oldalsav_ui()

st.title("🌿 Virág Rendelés & Készlet App")
aktiv_ful = st.radio(
    "Válassz nézetet:",
    ["📦 Napi Kalkuláció & Viber", "📊 Készlet & Eladás Összevetés", "🧾 Bejövő Számla Ellenőrző"],
    horizontal=True,
    label_visibility="collapsed"
)
st.divider()

if aktiv_ful == "📦 Napi Kalkuláció & Viber":
    megjelenit_kalkulacio(api_key, eur_arfolyam, kategoria_felismeres, szamra_konvertal, banki_dij_szazalek, havi_fix_szazalek)
elif aktiv_ful == "📊 Készlet & Eladás Összevetés":
    megjelenit_keszlet(KATEGORIA_SZOTAR, kategoria_felismeres, szamra_konvertal, tabla_beolvasas_biztosan)
elif aktiv_ful == "🧾 Bejövő Számla Ellenőrző":
    megjelenit_ellenorzo(szamra_konvertal, tabla_beolvasas_biztosan)
