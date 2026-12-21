import os
import re
import io
import json
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo
import streamlit as st
import pandas as pd

st.set_page_config(
    page_title="Virág Rendelés & Készlet App",
    page_icon="🌷",
    layout="wide",
    initial_sidebar_state="expanded"
)

def _leker_admin_jelszo():
    try:
        if "ADMIN_JELSZO" in st.secrets:
            return str(st.secrets["ADMIN_JELSZO"]).strip()
    except Exception:
        pass
    return os.environ.get("ADMIN_JELSZO", "").strip()

ADMIN_JELSZO = _leker_admin_jelszo()

if ADMIN_JELSZO:
    if "admin_belepve" not in st.session_state:
        st.session_state["admin_belepve"] = False

    url_admin = str(st.query_params.get("admin", "")).strip()
    if url_admin and url_admin == ADMIN_JELSZO:
        st.session_state["admin_belepve"] = True

    if not st.session_state["admin_belepve"]:
        _, kozep, _ = st.columns([1.5, 1, 1.5])
        with kozep:
            st.markdown("### 🔒 Admin belépés")
            beirt_jelszo = st.text_input("Add meg az admin jelszót:", type="password", key="admin_pwd_in")
            if st.button("Belépés", type="primary", use_container_width=True):
                if beirt_jelszo.strip() == ADMIN_JELSZO:
                    st.session_state["admin_belepve"] = True
                    st.rerun()
                else:
                    st.error("❌ Hibás jelszó!")
        st.stop()

import kategoria_seged
from kategoria_seged import (
    github_adatok,
    github_json_betoltes,
    github_json_mentes
)

ALAP_KATEGORIA_SZOTAR = {
    "phalaenopsis": "Orchidea",
    "orchidea": "Orchidea",
    "dendrobium": "Orchidea",
    "cymbidium": "Orchidea",
    "vanda": "Orchidea",
    "rosa": "Rózsa",
    "rózsa": "Rózsa",
    "kordana": "Rózsa",
    "cyclamen": "Ciklámen",
    "ciklámen": "Ciklámen",
    "kalanchoe": "Korallvirág",
    "korallvirág": "Korallvirág",
    "schlumbergera": "Karácsonyi kaktusz",
    "kaktusz": "Kaktusz / Pozsgás",
    "succulent": "Kaktusz / Pozsgás",
    "echeveria": "Kaktusz / Pozsgás",
    "crassula": "Kaktusz / Pozsgás",
    "aloe": "Kaktusz / Pozsgás",
    "ficus": "Zöldnövény",
    "monstera": "Zöldnövény",
    "philodendron": "Zöldnövény",
    "dracaena": "Zöldnövény",
    "spathiphyllum": "Zöldnövény",
    "anthurium": "Zöldnövény",
    "calathea": "Zöldnövény",
    "zamio": "Zöldnövény",
    "sansevieria": "Zöldnövény",
    "chrysanthemum": "Krizantém",
    "krizantém": "Krizantém",
    "tulipa": "Hagymás / Tavaszi",
    "tulipán": "Hagymás / Tavaszi",
    "hyacinth": "Hagymás / Tavaszi",
    "jácint": "Hagymás / Tavaszi",
    "narcissus": "Hagymás / Tavaszi",
    "nárcisz": "Hagymás / Tavaszi",
    "muscari": "Hagymás / Tavaszi",
    "begonia": "Virágzó cserepes",
    "begónia": "Virágzó cserepes",
    "gerbera": "Virágzó cserepes",
    "primula": "Virágzó cserepes",
    "kankalin": "Virágzó cserepes",
    "hydrangea": "Hortenzia",
    "hortenzia": "Hortenzia",
    "poinsettia": "Mikulásvirág",
    "euphorbia": "Mikulásvirág",
    "mikulásvirág": "Mikulásvirág",
    "kaspó": "Kaspó / Kellék",
    "cserép": "Kaspó / Kellék",
    "kerámia": "Kaspó / Kellék",
    "tál": "Kaspó / Kellék",
    "föld": "Kaspó / Kellék",
    "tápoldat": "Kaspó / Kellék"
}

def kategoria_felismeres_biztos(termeknev):
    if not termeknev:
        return "Egyéb növény"
    nev_kis = str(termeknev).lower()
    sajat_sz = st.session_state.get("sajat_szotar", {})
    if isinstance(sajat_sz, dict):
        for kulcs, kat in sajat_sz.items():
            if str(kulcs).lower() in nev_kis:
                return kat
    for kulcs, kat in ALAP_KATEGORIA_SZOTAR.items():
        if kulcs in nev_kis:
            return kat
    return "Egyéb növény"

def szamra_konvertal(ertek):
    if ertek is None or (isinstance(ertek, float) and pd.isna(ertek)):
        return 0.0
    if isinstance(ertek, (int, float)):
        return float(ertek)
    s = str(ertek).strip().replace("\xa0", "").replace(" ", "").replace("Ft", "").replace("EUR", "").replace("€", "")
    if not s or s.lower() in ["nan", "none", "-"]:
        return 0.0
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    s = re.sub(r"[^0-9.\-]", "", s)
    try:
        return float(s) if s else 0.0
    except ValueError:
        return 0.0

def tabla_beolvasas_biztosan(fajl):
    nev = fajl.name.lower()
    if nev.endswith(".csv"):
        nyers = fajl.getvalue()
        for kod in ["utf-8-sig", "utf-8", "cp1250", "latin1"]:
            try:
                szoveg = nyers.decode(kod)
                elvalaszto = ";" if szoveg.count(";") > szoveg.count(",") else ","
                return pd.read_csv(io.StringIO(szoveg), sep=elvalaszto)
            except Exception:
                continue
        return pd.read_csv(fajl)
    return pd.read_excel(fajl)

@st.cache_data(ttl=1800)
def elerheto_eur_arfolyam():
    try:
        url = "https://api.frankfurter.app/latest?from=EUR&to=HUF"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            adat = json.loads(resp.read().decode("utf-8"))
            huf = float(adat["rates"]["HUF"])
            if huf > 250.0:
                return round(huf, 2)
    except Exception:
        pass
    return 400.0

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
    "keszlet_betoltott_honap": None,
    "keszlet_kulfoldi_netto_ft": 0,
    "ellenorzo_bejovo_df": None,
    "ellenorzo_kimeno_df": None,
    "pipalt_szamlak": {},
    "merleg_hetek": [0, 0, 0, 0, 0],
    "merleg_kulfoldi_kezi_ft": 0,
    "merleg_kulfoldi_kezi_eur": 0.0,
    "merleg_kezi_magyar_brutto": 0,
    "merleg_betoltott_honap": None,
    "sajat_szotar": {},
    "eur_frissites_verzio": 0
}
for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v

token, _ = github_adatok()
if token and not st.session_state.get("github_pipalt_betoltve", False):
    mentett_pipak, sha_p = github_json_betoltes("pipalt_szamlak.json")
    if sha_p:
        st.session_state["gh_sha_pipalt_szamlak.json"] = sha_p
    if isinstance(mentett_pipak, dict):
        st.session_state["pipalt_szamlak"].update(mentett_pipak)
    st.session_state["github_pipalt_betoltve"] = True

if token and not st.session_state.get("github_szotar_betoltve", False):
    mentett_szotar, sha_sz = github_json_betoltes("sajat_szotar.json")
    if sha_sz:
        st.session_state["gh_sha_sajat_szotar.json"] = sha_sz
    if isinstance(mentett_szotar, dict):
        st.session_state["sajat_szotar"].update(mentett_szotar)
    st.session_state["github_szotar_betoltve"] = True

with st.sidebar:
    if ADMIN_JELSZO and st.session_state.get("admin_belepve"):
        if st.button("🔒 Kijelentkezés", use_container_width=True):
            st.session_state["admin_belepve"] = False
            st.query_params.clear()
            st.rerun()
        st.divider()

    st.header("⚙️ Alapbeállítások")
    elo_eur = elerheto_eur_arfolyam()
    if "oldalsav_eur_szoveg" not in st.session_state:
        st.session_state["oldalsav_eur_szoveg"] = f"{elo_eur:.2f}"

    eur_szoveg = st.text_input("EUR árfolyam (Ft):", key="oldalsav_eur_szoveg")
    beirt_eur = szamra_konvertal(eur_szoveg)
    if beirt_eur < 200.0:
        beirt_eur = elo_eur
        st.session_state["oldalsav_eur_szoveg"] = f"{elo_eur:.2f}"
    eur_arfolyam = float(beirt_eur)

    if st.button("🔄 Árfolyamok frissítése most", use_container_width=True):
        st.cache_data.clear()
        uj_elo = elerheto_eur_arfolyam()
        st.session_state["oldalsav_eur_szoveg"] = f"{uj_elo:.2f}"
        st.session_state["eur_frissites_verzio"] = st.session_state.get("eur_frissites_verzio", 0) + 1
        st.session_state.pop("editor_alap_df", None)
        st.session_state.pop("editor_alap_kulcs", None)
        st.rerun()

    st.divider()
    banki_dij_szazalek = st.number_input("Banki átutalási díj (%):", min_value=0.0, max_value=10.0, value=0.60, step=0.05)
    havi_fix_szazalek = st.number_input("Havi fix költség átalány (%):", min_value=0.0, max_value=20.0, value=1.50, step=0.10)

    st.divider()
    st.subheader("📚 Saját Kategória Szótár")
    if token:
        st.success("☁️ Felhő szinkron aktív (GitHub)")
    else:
        st.warning("⚠️ Nincs GitHub Secrets beállítva")

    uj_kulcsszo = st.text_input("Új növény kulcsszó (pl. ficus):").strip().lower()
    uj_kategoria = st.selectbox("Kategória hozzárendelése:", sorted(list(set(ALAP_KATEGORIA_SZOTAR.values())) + ["Egyéb növény"]))
    if st.button("➕ Mentés a szótárba", use_container_width=True) and uj_kulcsszo:
        st.session_state["sajat_szotar"][uj_kulcsszo] = uj_kategoria
        if token:
            github_json_mentes("sajat_szotar.json", st.session_state["sajat_szotar"], f"Szotar bovites: {uj_kulcsszo}")
        st.success(f"Mentve: {uj_kulcsszo} → {uj_kategoria}")

api_key = ""
try:
    if "GEMINI_API_KEY" in st.secrets:
        api_key = str(st.secrets["GEMINI_API_KEY"]).strip()
except Exception:
    pass
if not api_key:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()

from ful_kalkulacio import megjelenit_kalkulacio
from ful_keszlet import megjelenit_keszlet
from ful_ellenorzo import megjelenit_ellenorzo

st.title("🌷 Virág Rendelés, Árazás & Készletkezelő")

tab1, tab2, tab3 = st.tabs([
    "🧮 Napi Kalkuláció & Viber",
    "📊 Készlet & Eladás Összevetés",
    "🧾 Bejövő Számla Ellenőrző & ÁFA"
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
