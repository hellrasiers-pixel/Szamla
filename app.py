import streamlit as st
import pandas as pd
import io
import json
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

st.set_page_config(page_title="Virág Rendelés & Készlet App", page_icon="🌺", layout="wide")

# === ADMIN JELSZAVAS VÉDELEM ===
admin_jelszo = ""
try:
    if "ADMIN_JELSZO" in st.secrets:
        admin_jelszo = str(st.secrets["ADMIN_JELSZO"]).strip()
except Exception:
    pass

if admin_jelszo:
    if st.query_params.get("admin") == admin_jelszo:
        st.session_state["admin_belepve"] = True

    if not st.session_state.get("admin_belepve", False):
        st.title("🔒 Virág Rendelés & Készlet – Admin Belépés")
        st.info("Az üzleti adatok, számlák és kalkulációk megtekintéséhez add meg az admin jelszót.")
        with st.form("admin_login_form"):
            beirt_jelszo = st.text_input("Admin jelszó:", type="password")
            belepes_gomb = st.form_submit_button("Belépés", type="primary")
            if belepes_gomb:
                if beirt_jelszo == admin_jelszo:
                    st.session_state["admin_belepve"] = True
                    st.rerun()
                else:
                    st.error("❌ Hibás jelszó!")
        st.stop()

import kategoria_seged
from kategoria_seged import (
    kategoria_felismeres,
    sajat_szotar_betoltes,
    sajat_szotar_mentes,
    github_adatok,
    github_json_betoltes
)

KATEGORIAK = getattr(kategoria_seged, "KATEGORIAK", [
    "Orchidea", "Rózsa", "Ciklámen", "Korallvirág", "Krizantém",
    "Zöldnövény", "Vágott virág", "Kaspó / Kellék", "Egyéb növény"
])

from ful_kalkulacio import megjelenit_kalkulacio
from ful_keszlet import megjelenit_keszlet
from ful_ellenorzo import megjelenit_ellenorzo

defaults = {
    "tetelek": list(),
    "feldolgozott_fajlok": set(),
    "transport_eur_osszeg": 0.0,
    "szkt_ft": 0,
    "mentett_szkt_betoltve": False,
    "hianyzik_transport": False,
    "banki_dij_ft": 0,
    "korabbi_kategoria_df": None,
    "xls_uploader_key": 0,
    "foto_uploader_key": 0,
    "keszlet_beszerzes_df": None,
    "keszlet_eladas_df": None,
    "keszlet_kulfoldi_netto_ft": 0,
    "ellenorzo_bejovo_df": None,
    "ellenorzo_kimeno_df": None,
    "pipalt_szamlak": {},
    "merleg_hetek": [0, 0, 0, 0, 0],
    "merleg_kulfoldi_kezi_ft": 0,
    "merleg_magyar_kezi_brutto_ft": 0,
    "eur_frissites_verzio": 0
}
for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v

if not st.session_state.get("github_szotar_betoltve", False):
    sajat_szotar_betoltes()
    st.session_state["github_szotar_betoltve"] = True

if not st.session_state.get("github_pipalt_betoltve", False):
    token, _ = github_adatok()
    if token:
        try:
            mentett_pipak, sha = github_json_betoltes("pipalt_szamlak.json")
            if sha:
                st.session_state["gh_sha_pipalt_szamlak.json"] = sha
            if isinstance(mentett_pipak, dict):
                st.session_state["pipalt_szamlak"].update(mentett_pipak)
        except Exception:
            pass
    st.session_state["github_pipalt_betoltve"] = True

def szamra_konvertal(ertek):
    if pd.isna(ertek) or ertek is None:
        return 0.0
    if isinstance(ertek, (int, float)):
        return float(ertek)
    s = str(ertek).strip().replace(" ", "").replace(" ", "")
    for jel in ["Ft", "HUF", "EUR", "€", "RON", "LEI", "db", "DB", "%"]:
        s = s.replace(jel, "")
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
    except Exception:
        return 0.0

def tabla_beolvasas_biztosan(fajl):
    fajl.seek(0)
    raw = fajl.read()
    fajl.seek(0)
    nev = fajl.name.lower()
    if nev.endswith((".xlsx", ".xls")) and not raw.lstrip().startswith((b"<", b"\xef\xbb\xbf<")):
        return pd.read_excel(io.BytesIO(raw))

    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        szoveg = raw.decode("utf-16", errors="ignore")
    else:
        for enc in ["utf-8-sig", "cp1250", "latin1"]:
            try:
                szoveg = raw.decode(enc)
                break
            except Exception:
                continue

    if "<table" in szoveg.lower():
        tablak = pd.read_html(io.StringIO(szoveg))
        if tablak:
            return tablak[0]

    elso_sor = szoveg.splitlines()[0] if szoveg.splitlines() else ";"
    sep = ";" if elso_sor.count(";") >= elso_sor.count(",") else ","
    return pd.read_csv(io.StringIO(szoveg), sep=sep)

@st.cache_data(ttl=1800)
def leker_elo_arfolyamok(frissites_id=0):
    eur_ar, ron_ar, forras = 385.0, 77.5, "Alapértelmezett"
    try:
        url_cib = "".join(["https://", "www.", "cib", ".", "hu/system/misc/ec/ec_page"])
        req_cib = urllib.request.Request(url_cib, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req_cib, timeout=6) as resp:
            html_cib = resp.read().decode("utf-8", errors="ignore")
            eur_m = re.search(r"EUR.*?(\d{3}[,.]\d{2}).*?(\d{3}[,.]\d{2})", html_cib, re.S)
            if eur_m:
                eur_ar = float(eur_m.group(2).replace(",", "."))
                forras = "CIB Bank (Deviza eladási)"
            ron_m = re.search(r"RON.*?(\d{2}[,.]\d{2}).*?(\d{2}[,.]\d{2})", html_cib, re.S)
            if ron_m:
                ron_ar = float(ron_m.group(2).replace(",", "."))
    except Exception:
        pass

    if forras == "Alapértelmezett":
        try:
            url_ekb = "".join(["https://", "api.", "frankfurter", ".", "app/latest?from=EUR&to=HUF,RON"])
            req = urllib.request.Request(url_ekb, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                adat = json.loads(resp.read().decode("utf-8"))
                rates = adat.get("rates", {})
                if "HUF" in rates:
                    eur_ar = round(float(rates["HUF"]), 2)
                    forras = "EKB középárfolyam"
                if "RON" in rates and "HUF" in rates:
                    ron_ar = round(float(rates["HUF"]) / float(rates["RON"]), 2)
        except Exception:
            pass
    return eur_ar, ron_ar, forras

import re

with st.sidebar:
    if admin_jelszo:
        if st.button("🔒 Kijelentkezés", use_container_width=True):
            st.session_state["admin_belepve"] = False
            if "admin" in st.query_params:
                del st.query_params["admin"]
            st.rerun()

    st.header("⚙️ Beállítások & Árfolyamok")
    elo_eur, elo_ron, arfolyam_forras = leker_elo_arfolyamok(st.session_state["eur_frissites_verzio"])
    st.caption(f"Forrás: **{arfolyam_forras}**")

    if "oldalsav_eur_txt" not in st.session_state:
        st.session_state["oldalsav_eur_txt"] = f"{elo_eur:.2f}"
    if "oldalsav_ron_txt" not in st.session_state:
        st.session_state["oldalsav_ron_txt"] = f"{elo_ron:.2f}"

    eur_str = st.text_input("EUR árfolyam (Ft):", key="oldalsav_eur_txt")
    eur_arfolyam = szamra_konvertal(eur_str)
    if eur_arfolyam < 200.0:
        eur_arfolyam = elo_eur
        st.session_state["oldalsav_eur_txt"] = f"{elo_eur:.2f}"

    ron_str = st.text_input("RON (LEI) árfolyam (Ft):", key="oldalsav_ron_txt")
    ron_arfolyam = szamra_konvertal(ron_str)
    if ron_arfolyam < 30.0:
        ron_arfolyam = elo_ron
        st.session_state["oldalsav_ron_txt"] = f"{elo_ron:.2f}"
    st.session_state["ron_arfolyam"] = ron_arfolyam

    if st.button("🔄 Árfolyamok frissítése most", use_container_width=True):
        st.session_state["eur_frissites_verzio"] += 1
        uj_e, uj_r, _ = leker_elo_arfolyamok(st.session_state["eur_frissites_verzio"])
        st.session_state["oldalsav_eur_txt"] = f"{uj_e:.2f}"
        st.session_state["oldalsav_ron_txt"] = f"{uj_r:.2f}"
        for k in ["editor_alap_df", "editor_alap_kulcs", "kalk_kezi_eur"]:
            st.session_state.pop(k, None)
        st.rerun()

    st.divider()
    st.subheader("💳 Költség százalékok")
    banki_dij_szazalek = st.number_input("Banki átutalási díj (%):", min_value=0.0, max_value=10.0, value=0.60, step=0.05)
    havi_fix_szazalek = st.number_input("Havi fix költség átalány (%):", min_value=0.0, max_value=20.0, value=1.50, step=0.10)

    st.divider()
    st.subheader("🔑 Google Gemini AI")
    default_api = ""
    try:
        if "GEMINI_API_KEY" in st.secrets:
            default_api = st.secrets["GEMINI_API_KEY"]
    except Exception:
        pass
    api_key = st.text_input("Gemini API kulcs:", value=default_api, type="password")

    st.divider()
    st.subheader("📚 Saját Kategória Szótár")
    token, _ = github_adatok()
    if token:
        st.success("☁️ Felhő szinkron aktív (GitHub)")
    else:
        st.warning("⚠️ Helyi mód (nincs GitHub kulcs)")

    with st.expander("➕ Új növény hozzáadása a szótárhoz"):
        uj_kulcsszo = st.text_input("Kulcsszó (pl. 'kalanchoe'):").strip().lower()
        uj_kat = st.selectbox("Kategória:", KATEGORIAK)
        if st.button("Mentés a szótárba", use_container_width=True) and uj_kulcsszo:
            st.session_state["sajat_szotar"][uj_kulcsszo] = uj_kat
            sajat_szotar_mentes()
            st.toast(f"✅ Mentve: {uj_kulcsszo} -> {uj_kat}")

st.title("🌺 Virág Rendelés, Készlet & ÁFA Rendszer")

tab1, tab2, tab3 = st.tabs([
    "🧮 1. Napi Kalkuláció & Viber",
    "📊 2. Havi Készlet & Eladás",
    "🧾 3. Bejövő Számla Ellenőrző & ÁFA"
])

with tab1:
    megjelenit_kalkulacio(api_key, eur_arfolyam, kategoria_felismeres, szamra_konvertal, banki_dij_szazalek, havi_fix_szazalek)

with tab2:
    megjelenit_keszlet(kategoria_felismeres, szamra_konvertal, tabla_beolvasas_biztosan)

with tab3:
    megjelenit_ellenorzo(szamra_konvertal, tabla_beolvasas_biztosan)
