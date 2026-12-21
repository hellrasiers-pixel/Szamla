import streamlit as st
import pandas as pd
import io
import re
from datetime import datetime
from zoneinfo import ZoneInfo
import kategoria_seged
from kategoria_seged import (
    github_adatok,
    github_json_betoltes,
    github_json_mentes
)
from ful_kalkulacio import megjelenit_kalkulacio
from ful_keszlet import megjelenit_keszlet
from ful_ellenorzo import megjelenit_ellenorzo
from vevoi_rendeles import megjelenit_vevoi_oldal, megjelenit_beerkezett_rendelesek

st.set_page_config(page_title="Virág Rendelés & Készlet", page_icon="🌿", layout="wide")

# === 0. NYILVÁNOS VEVŐI RENDELÉSI OLDAL (?rendeles=1) ===
qp = st.query_params
if str(qp.get("rendeles", "")).strip() == "1":
    megjelenit_vevoi_oldal()
    st.stop()

# === 1. ADMIN JELSZAVAS VÉDELEM ===
admin_jelszo = ""
try:
    admin_jelszo = str(st.secrets.get("ADMIN_JELSZO", "")).strip()
except Exception:
    admin_jelszo = ""

if admin_jelszo:
    url_admin = str(qp.get("admin", "")).strip()
    if url_admin == admin_jelszo:
        st.session_state["admin_belepett"] = True

    if not st.session_state.get("admin_belepett", False):
        st.markdown("<br><br>", unsafe_allow_html=True)
        c_bal, c_kozep, c_jobb = st.columns([1.3, 1, 1.3])
        with c_kozep:
            st.markdown("### 🔒 Admin Belépés")
            st.caption("A felület védett. A folytatáshoz add meg a jelszót!")
            with st.form("admin_login_form"):
                beirt_jelszo = st.text_input("Jelszó:", type="password")
                belepes_gomb = st.form_submit_button("Belépés", type="primary", use_container_width=True)
                if belepes_gomb:
                    if beirt_jelszo == admin_jelszo:
                        st.session_state["admin_belepett"] = True
                        st.rerun()
                    else:
                        st.error("❌ Hibás jelszó!")
        st.stop()

# === 2. ALAP KATEGÓRIÁK ÉS FELISMERŐ ===
ALAP_KATEGORIA_SZOTAR = {
    "phalaenopsis": "Orchidea", "orchidea": "Orchidea", "dendrobium": "Orchidea", "cymbidium": "Orchidea",
    "rosa": "Rózsa", "rózsa": "Rózsa",
    "kalanchoe": "Korallvirág", "korallvirág": "Korallvirág",
    "cyclamen": "Ciklámen", "ciklámen": "Ciklámen",
    "chrysanthemum": "Krizantém", "krizantém": "Krizantém",
    "hydrangea": "Hortenzia", "hortenzia": "Hortenzia",
    "anthurium": "Flamingóvirág", "flamingó": "Flamingóvirág",
    "spathiphyllum": "Vitorlavirág", "vitorlavirág": "Vitorlavirág",
    "ficus": "Fikusz", "fikusz": "Fikusz",
    "dracaena": "Dracéna", "dracéna": "Dracéna",
    "monstera": "Monstera", "philodendron": "Filodendron",
    "zamioculcas": "Zamioculcas", "sansevieria": "Anyósnyelv",
    "cactus": "Kaktusz / Pozsgás", "succulent": "Kaktusz / Pozsgás", "echeveria": "Kaktusz / Pozsgás",
    "kaspó": "Kaspó / Kellék", "cserép": "Kaspó / Kellék", "pot": "Kaspó / Kellék", "kerámia": "Kaspó / Kellék",
    "tulipa": "Tulipán", "tulipán": "Tulipán",
    "gerbera": "Gerbera", "lilium": "Liliom", "liliom": "Liliom",
    "begonia": "Begónia", "begónia": "Begónia",
    "primula": "Kankalin", "kankalin": "Kankalin",
    "hibiscus": "Hibiszkusz", "hibiszkusz": "Hibiszkusz",
    "azalea": "Azálea", "azálea": "Azálea"
}

def kategoria_felismeres_biztos(termeknev):
    if not termeknev:
        return "Egyéb"
    nev_l = str(termeknev).lower()
    sajat = st.session_state.get("sajat_szotar", {})
    for kulcs, kat in sajat.items():
        if kulcs.lower() in nev_l:
            return kat
    for kulcs, kat in ALAP_KATEGORIA_SZOTAR.items():
        if kulcs in nev_l:
            return kat
    return "Egyéb"

def sajat_szotar_betoltes_biztos():
    if hasattr(kategoria_seged, "sajat_szotar_betoltes"):
        return kategoria_seged.sajat_szotar_betoltes()
    adat, sha = github_json_betoltes("sajat_szotar.json")
    if sha:
        st.session_state["gh_sha_sajat_szotar.json"] = sha
    return adat if isinstance(adat, dict) else {}

def sajat_szotar_mentes_biztos(szotar):
    if hasattr(kategoria_seged, "sajat_szotar_mentes"):
        return kategoria_seged.sajat_szotar_mentes(szotar)
    return github_json_mentes("sajat_szotar.json", szotar, "Sajat kategoria szotar mentese")

# === 3. MUNKAMENET ALAPÉRTÉKEK ===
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
    "ellenorzo_bejovo_df": None,
    "ellenorzo_kimeno_df": None,
    "pipalt_szamlak": {},
    "merleg_hetek": [0, 0, 0, 0, 0],
    "merleg_kulfoldi_kezi_ft": 0,
    "merleg_magyar_kezi_brutto_ft": 0,
    "sajat_szotar": {},
    "eur_frissites_verzio": 0
}
for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v

if not st.session_state.get("github_indulo_betoltve", False):
    token, _ = github_adatok()
    if token:
        sz = sajat_szotar_betoltes_biztos()
        if sz:
            st.session_state["sajat_szotar"] = sz
        pipak, sha_p = github_json_betoltes("pipalt_szamlak.json")
        if sha_p:
            st.session_state["gh_sha_pipalt_szamlak.json"] = sha_p
        if isinstance(pipak, dict):
            st.session_state["pipalt_szamlak"].update(pipak)
    st.session_state["github_indulo_betoltve"] = True

def szamra_konvertal(ertek):
    if ertek is None or (isinstance(ertek, float) and pd.isna(ertek)):
        return 0.0
    if isinstance(ertek, (int, float)):
        return float(ertek)
    s = str(ertek).strip().replace("\xa0", "").replace(" ", "")
    s = re.sub(r"[^0-9,\.\-]", "", s)
    if not s or s in ["-", ".", ","]:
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

def tabla_beolvasas_biztosan(fajl):
    nev = fajl.name.lower()
    if nev.endswith(".csv"):
        nyers = fajl.read()
        fajl.seek(0)
        for enc in ["utf-8-sig", "utf-8", "cp1250", "latin2"]:
            try:
                szoveg = nyers.decode(enc)
                sep = ";" if szoveg.count(";") > szoveg.count(",") else ","
                return pd.read_csv(io.StringIO(szoveg), sep=sep)
            except Exception:
                continue
        return pd.read_csv(fajl)
    return pd.read_excel(fajl)

@st.cache_data(ttl=1800)
def leker_elo_eur_arfolyam():
    import urllib.request
    import json
    try:
        req = urllib.request.Request("https://open.er-api.com/v6/latest/EUR", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            huf = float(data["rates"]["HUF"])
            if 300.0 <= huf <= 600.0:
                return round(huf, 2)
    except Exception:
        pass
    return 405.0

# === 4. OLDALSÁV ===
with st.sidebar:
    if admin_jelszo and st.session_state.get("admin_belepett", False):
        if st.button("🔒 Kijelentkezés", use_container_width=True):
            st.session_state["admin_belepett"] = False
            st.rerun()
        st.divider()

    st.header("⚙️ Beállítások & Árfolyam")
    try:
        alap_api = str(st.secrets.get("GEMINI_API_KEY", "")).strip()
    except Exception:
        alap_api = ""
    api_key = st.text_input("Google Gemini API kulcs:", value=alap_api, type="password")

    elo_eur = leker_elo_eur_arfolyam()
    eur_kulcs = f"sidebar_eur_txt_{st.session_state['eur_frissites_verzio']}"
    if eur_kulcs not in st.session_state:
        st.session_state[eur_kulcs] = f"{elo_eur:.2f}"

    eur_szoveg = st.text_input("EUR árfolyam (Ft):", key=eur_kulcs)
    eur_arfolyam = szamra_konvertal(eur_szoveg)
    if eur_arfolyam < 200.0:
        eur_arfolyam = elo_eur

    if st.button("🔄 Árfolyamok frissítése most", use_container_width=True):
        leker_elo_eur_arfolyam.clear()
        uj_elo = leker_elo_eur_arfolyam()
        st.session_state["eur_frissites_verzio"] += 1
        st.session_state.pop("editor_alap_df", None)
        st.session_state.pop("editor_alap_kulcs", None)
        st.toast(f"💱 Árfolyam frissítve: {uj_elo:.2f} Ft")
        st.rerun()

    st.divider()
    banki_dij_szazalek = st.number_input("Banki átutalási díj (%):", min_value=0.0, max_value=10.0, value=0.60, step=0.05)
    havi_fix_szazalek = st.number_input("Havi fix költség átalány (%):", min_value=0.0, max_value=20.0, value=1.50, step=0.10)

    st.divider()
    token, _ = github_adatok()
    if token:
        st.success("☁️ Felhő szinkron aktív (GitHub)")
    else:
        st.warning("⚠️ Felhő szinkron nincs beállítva")

# === 5. FŐ OLDAL FÜLEK ===
st.title("🌿 Virág Beszerzés, Árazás & Készletkezelő")

tab1, tab2, tab3, tab4 = st.tabs([
    "🧮 Napi Kalkuláció & Viber",
    "📊 Készlet & Eladás Összevetés",
    "🧾 Bejövő Számla Ellenőrző & ÁFA",
    "🛒 Beérkezett Rendelések"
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

with tab4:
    megjelenit_beerkezett_rendelesek()
