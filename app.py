import streamlit as st
import pandas as pd
import os
import json
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

st.set_page_config(page_title="Virág Rendelés & Készlet App", page_icon="🌷", layout="wide")

# === ADMIN JELSZAVAS VÉDELEM ===
def _admin_jelszo_lekeres():
    try:
        if "ADMIN_JELSZO" in st.secrets:
            return str(st.secrets["ADMIN_JELSZO"]).strip()
    except Exception:
        pass
    return os.environ.get("ADMIN_JELSZO", "").strip()

elvart_jelszo = _admin_jelszo_lekeres()
if elvart_jelszo:
    if not st.session_state.get("admin_belepve", False):
        url_admin = st.query_params.get("admin", "")
        if url_admin == elvart_jelszo:
            st.session_state["admin_belepve"] = True
        else:
            st.markdown("## 🔒 Adminisztrátori belépés")
            st.info("Az üzleti adatok, számlák és kalkulációk eléréséhez add meg a jelszót.")
            with st.form("admin_login_form"):
                beirt_jelszo = st.text_input("Jelszó:", type="password")
                belepes_gomb = st.form_submit_button("🔓 Belépés", type="primary")
                if belepes_gomb:
                    if beirt_jelszo.strip() == elvart_jelszo:
                        st.session_state["admin_belepve"] = True
                        st.rerun()
                    else:
                        st.error("❌ Hibás jelszó!")
            st.stop()

from kategoria_seged import (
    biztosit_szotar_betoltve,
    kategoria_felismeres,
    manualis_parosito_ui,
    github_adatok,
    github_szotar_mentes,
    github_pipalt_betoltes,
    szoveg_normalizalas
)
from ful_kalkulacio import megjelenit_kalkulacio
from ful_keszlet import megjelenit_keszlet
from ful_ellenorzo import megjelenit_ellenorzo

defaults = {
    "tetelek": list(),
    "feldolgozott_fajlok": set(),
    "transport_eur_osszeg": 0.0,
    "szkt_ft": 0,
    "hianyzik_transport": False,
    "banki_dij_ft": 0,
    "korabbi_kategoria_df": None,
    "keszlet_beszerzes_df": None,
    "keszlet_eladas_df": None,
    "keszlet_betoltott_honap": None,
    "keszlet_kulfoldi_netto_ft": 0,
    "merleg_hetek": [0, 0, 0, 0, 0],
    "merleg_kulfoldi_kezi_ft": 0,
    "ellenorzo_bejovo_df": None,
    "ellenorzo_kimeno_df": None,
    "pipalt_szamlak": {},
    "eur_frissites_verzio": 0
}
for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v

if not st.session_state.get("github_pipalt_betoltve", False):
    token, _ = github_adatok()
    if token:
        mentett_pipak = github_pipalt_betoltes()
        if mentett_pipak:
            st.session_state["pipalt_szamlak"].update(mentett_pipak)
    st.session_state["github_pipalt_betoltve"] = True

def szamra_konvertal(ertek):
    if pd.isna(ertek) or ertek is None:
        return 0.0
    if isinstance(ertek, (int, float)):
        return float(ertek)
    s = str(ertek).strip().replace(" ", "").replace(" ", "")
    for penznem in ["Ft", "HUF", "EUR", "€", "RON", "LEI", "lei", "%"]:
        s = s.replace(penznem, "")
    s = s.strip()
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
    except ValueError:
        return 0.0

def tabla_beolvasas_biztosan(fajl):
    fajl.seek(0)
    nyers_fejlec = fajl.read(16)
    fajl.seek(0)
    if nyers_fejlec.startswith(b"PK\x03\x04") or nyers_fejlec.startswith(b"\xd0\xcf\x11\xe0"):
        return pd.read_excel(fajl)

    nyers_bytes = fajl.read()
    fajl.seek(0)
    szoveg = None
    for kodolas in ["utf-8-sig", "utf-8", "cp1250", "latin1"]:
        try:
            szoveg = nyers_bytes.decode(kodolas)
            break
        except UnicodeDecodeError:
            continue
    if szoveg is None:
        szoveg = nyers_bytes.decode("utf-8", errors="ignore")

    elso_sor = szoveg.splitlines()[0] if szoveg.splitlines() else ""
    elvalaszto = ";" if elso_sor.count(";") >= elso_sor.count(",") else ","
    import io
    return pd.read_csv(io.StringIO(szoveg), sep=elvalaszto)

@st.cache_data(ttl=1800)
def leker_cib_arfolyamok():
    alap_url = "https://www.cib.hu/exportExchangeRatesArchive/"
    headers = {"User-Agent": "Mozilla/5.0"}
    ma = datetime.now(ZoneInfo("Europe/Budapest"))

    for nap_hatra in range(0, 6):
        datum_str = (ma - timedelta(days=nap_hatra)).strftime("%Y%m%d")
        try:
            req = urllib.request.Request(f"{alap_url}{datum_str}", headers=headers)
            with urllib.request.urlopen(req, timeout=6) as resp:
                csv_szoveg = resp.read().decode("utf-8", errors="ignore")

            ron_elad, eur_elad = None, None
            for sor in csv_szoveg.splitlines():
                if not sor.strip():
                    continue
                if "RON" in sor or "EUR" in sor:
                    reszek = sor.split(";") if ";" in sor else sor.split(",")
                    if len(reszek) >= 5:
                        deviza = reszek[0].strip().upper()
                        eladasi = szamra_konvertal(reszek[4])
                        if deviza == "RON" and 50 < eladasi < 150:
                            ron_elad = round(eladasi, 2)
                        elif deviza == "EUR" and 300 < eladasi < 550:
                            eur_elad = round(eladasi, 2)

            if ron_elad and eur_elad:
                return ron_elad, eur_elad, f"CIB Bank deviza eladási ({datum_str[:4]}.{datum_str[4:6]}.{datum_str[6:]}.)"
        except Exception:
            continue

    try:
        ekb_url = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
        req = urllib.request.Request(ekb_url, headers=headers)
        with urllib.request.urlopen(req, timeout=6) as resp:
            xml_data = resp.read()
        root = ET.fromstring(xml_data)
        rates = {}
        for cube in root.iter():
            if cube.tag.endswith("Cube") and "currency" in cube.attrib and "rate" in cube.attrib:
                rates[cube.attrib["currency"]] = float(cube.attrib["rate"])
        if "HUF" in rates and "RON" in rates:
            eur_huf = round(rates["HUF"] * 1.005, 2)
            ron_huf = round((rates["HUF"] / rates["RON"]) * 1.005, 2)
            return ron_huf, eur_huf, "EKB közép +0.5% becslés (CIB átmenetileg nem elérhető)"
    except Exception:
        pass

    return 77.50, 382.00, "Tartalék alapérték (offline)"

biztosit_szotar_betoltve()

st.title("🌷 Virág Rendelés Kalkulátor & Készletkezelő")
st.caption("Külföldi & magyar számlák árazása, Viber árlista, valamint havi készlet- és ÁFA-követés.")

with st.sidebar:
    st.header("⚙️ Alapbeállítások")
    if elvart_jelszo:
        if st.button("🔒 Kijelentkezés", use_container_width=True):
            st.session_state["admin_belepve"] = False
            st.rerun()

    try:
        api_key = st.secrets["GEMINI_API_KEY"]
        st.success("✅ Gemini API kulcs betöltve")
    except Exception:
        api_key = st.text_input("Google Gemini API kulcs:", type="password")

    st.divider()
    st.subheader("💱 Élő Banki Árfolyamok")
    elo_ron, elo_eur, forras_info = leker_cib_arfolyamok()
    st.caption(f"Forrás: {forras_info}")

    if st.button("🔄 Árfolyamok frissítése most", use_container_width=True):
        leker_cib_arfolyamok.clear()
        st.session_state["eur_frissites_verzio"] = st.session_state.get("eur_frissites_verzio", 0) + 1
        st.session_state.pop("ron_arfolyam_input", None)
        st.session_state.pop("eur_arfolyam_input", None)
        st.session_state.pop("kalk_kezi_eur", None)
        st.session_state.pop("editor_alap_df", None)
        st.session_state.pop("editor_alap_kulcs", None)
        st.rerun()

    if "ron_arfolyam_input" not in st.session_state or st.session_state["ron_arfolyam_input"] < 40.0:
        st.session_state["ron_arfolyam_input"] = float(elo_ron)
    if "eur_arfolyam_input" not in st.session_state or st.session_state["eur_arfolyam_input"] < 200.0:
        st.session_state["eur_arfolyam_input"] = float(elo_eur)

    ron_arfolyam = st.number_input("1 LEI (RON) = hány Ft?", min_value=40.0, max_value=150.0, step=0.1, key="ron_arfolyam_input")

    eur_txt = st.text_input(
        "Alap EUR árfolyam (Ft):",
        value=f"{st.session_state['eur_arfolyam_input']:.2f}",
        key=f"eur_txt_v_{st.session_state.get('eur_frissites_verzio', 0)}"
    )
    beirt_eur = szamra_konvertal(eur_txt)
    if beirt_eur >= 200.0:
        st.session_state["eur_arfolyam_input"] = float(beirt_eur)
    eur_arfolyam = float(st.session_state["eur_arfolyam_input"])

    st.divider()
    st.subheader("🏦 Plusz költség átalányok")
    banki_dij_szazalek = st.number_input("Banki átutalási díj (%):", min_value=0.0, max_value=5.0, value=0.60, step=0.05)
    havi_fix_szazalek = st.number_input("Havi fix költség átalány (%):", min_value=0.0, max_value=10.0, value=1.50, step=0.10)

    st.divider()
    st.subheader("📚 Saját Kategória Szótár")
    token, _ = github_adatok()
    if token:
        st.caption("☁️ Felhő szinkron aktív (GitHub)")
    else:
        st.caption("⚠️ Helyi mód (Secrets nincs megadva)")

    if st.session_state["egyeni_szotar"]:
        st.caption(f"Mentett saját párosítások: **{len(st.session_state['egyeni_szotar'])} db**")
        with st.expander("Saját párosítások szerkesztése"):
            for k_kulcs, k_kat in list(st.session_state["egyeni_szotar"].items()):
                sc1, sc2 = st.columns([3, 1])
                sc1.write(f"**{k_kulcs}** ➔ {k_kat}")
                if sc2.button("🗑️", key=f"del_sz_{k_kulcs}"):
                    del st.session_state["egyeni_szotar"][k_kulcs]
                    github_szotar_mentes(st.session_state["egyeni_szotar"])
                    st.rerun()

    with st.expander("➕ Új szótár szabály hozzáadása"):
        uj_szo = st.text_input("Növény neve vagy kulcsszó:", key="uj_szotar_szo")
        uj_kat = st.text_input("Kategória neve:", key="uj_szotar_kat")
        if st.button("💾 Mentés a szótárba", use_container_width=True):
            if uj_szo.strip() and uj_kat.strip():
                kulcs = szoveg_normalizalas(uj_szo) or uj_szo.strip().lower()
                st.session_state["egyeni_szotar"][kulcs] = uj_kat.strip()
                github_szotar_mentes(st.session_state["egyeni_szotar"])
                st.success(f"Mentve: {kulcs} ➔ {uj_kat.strip()}")
                st.rerun()

tab1, tab2, tab3 = st.tabs([
    "🧮 Napi Kalkuláció & Viber",
    "📊 Készlet & Eladás Összevetés",
    "🧾 Bejövő Számla Ellenőrző"
])

with tab1:
    megjelenit_kalkulacio(api_key, eur_arfolyam, kategoria_felismeres, szamra_konvertal, banki_dij_szazalek, havi_fix_szazalek)

with tab2:
    megjelenit_keszlet(kategoria_felismeres, szamra_konvertal, tabla_beolvasas_biztosan, manualis_parosito_ui)

with tab3:
    megjelenit_ellenorzo(szamra_konvertal, tabla_beolvasas_biztosan)
