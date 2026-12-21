import streamlit as st
import pandas as pd
import io
import re
import json
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

st.set_page_config(page_title="Virág Rendelés & Készlet App", page_icon="🌸", layout="wide")

# === ADMIN JELSZAVAS VÉDELEM ===
def _admin_jelszo_lekeres():
    try:
        return str(st.secrets.get("ADMIN_JELSZO", "")).strip()
    except Exception:
        return ""

admin_pw = _admin_jelszo_lekeres()
url_params = st.query_params
vevoi_mod = (str(url_params.get("rendeles", "")).strip() == "1")

if not vevoi_mod and admin_pw:
    if str(url_params.get("admin", "")).strip() == admin_pw:
        st.session_state["admin_belepve"] = True

    if not st.session_state.get("admin_belepve", False):
        st.markdown("## 🔒 Virág Rendelés & Készlet App – Admin belépés")
        st.info("Ez az oldal jelszóval védett. Add meg az admin jelszót a belépéshez!")
        with st.form("admin_login_form"):
            beirt_pw = st.text_input("Admin jelszó:", type="password")
            belepes_gomb = st.form_submit_button("🔓 Belépés", type="primary")
            if belepes_gomb:
                if beirt_pw.strip() == admin_pw:
                    st.session_state["admin_belepve"] = True
                    st.rerun()
                else:
                    st.error("❌ Hibás jelszó!")
        st.stop()

from kategoria_seged import (
    KATEGORIAK,
    kategoria_felismeres,
    sajat_szotar_betoltes,
    sajat_szotar_mentes,
    github_adatok,
    github_szotar_betoltes,
    github_szotar_mentes,
    github_pipalt_betoltes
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
    "xls_uploader_key": 0,
    "foto_uploader_key": 0,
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
    "merleg_magyar_kezi_brutto_ft": 0
}
for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v

if not st.session_state.get("github_szotar_betoltve", False):
    token, _ = github_adatok()
    if token:
        gh_adat = github_szotar_betoltes()
        if gh_adat:
            mentett_helyi = sajat_szotar_betoltes()
            mentett_helyi.update(gh_adat)
            sajat_szotar_mentes(mentett_helyi)
        mentett_pipak = github_pipalt_betoltes()
        if mentett_pipak:
            st.session_state["pipalt_szamlak"].update(mentett_pipak)
    st.session_state["github_szotar_betoltve"] = True

def szamra_konvertal(ertek):
    if pd.isna(ertek) or ertek is None:
        return 0.0
    if isinstance(ertek, (int, float)):
        return float(ertek)
    s = str(ertek).strip().replace("Ft", "").replace("ft", "").replace("EUR", "").replace("€", "")
    s = s.replace("\xa0", "").replace(" ", "")
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(re.sub(r"[^0-9\.-]", "", s))
    except ValueError:
        return 0.0

def tabla_beolvasas_biztosan(fajl):
    fajl.seek(0)
    nyers = fajl.read()
    fajl.seek(0)
    nev = fajl.name.lower()

    if nyers[:4] == b"PK\x03\x04":
        return pd.read_excel(io.BytesIO(nyers), engine="openpyxl")
    if nyers[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return pd.read_excel(io.BytesIO(nyers), engine="xlrd")

    for enc in ["utf-8-sig", "utf-8", "cp1250", "latin1"]:
        try:
            szoveg = nyers.decode(enc)
            elso_sor = szoveg.splitlines()[0] if szoveg.splitlines() else ""
            sep = ";" if elso_sor.count(";") >= elso_sor.count(",") else ","
            df = pd.read_csv(io.StringIO(szoveg), sep=sep)
            if len(df.columns) > 1:
                return df
        except Exception:
            continue

    if nev.endswith(".xlsx"):
        return pd.read_excel(io.BytesIO(nyers), engine="openpyxl")
    return pd.read_excel(io.BytesIO(nyers))

@st.cache_data(ttl=1800)
def leker_cib_arfolyamok():
    cib_url = "".join(["https://", "www", ".", "cib", ".", "hu", "/Maganszemelyek/arfolyamok/arfolyamok.html"])
    ekb_url = "".join(["https://", "api", ".", "frankfurter", ".", "app/latest?from=EUR&to=HUF,RON"])
    eredmeny = {"eur_eladasi": None, "ron_veteli": None, "forras": "Alapértelmezett", "frissitve": ""}
    try:
        req = urllib.request.Request(cib_url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
        tiszta = re.sub(r"<[^>]+>", " ", html)
        tiszta = " ".join(tiszta.split())
        m_eur = re.search(r"\bEUR\b.*?(\d{3}[,.]\d{2}).*?(\d{3}[,.]\d{2})", tiszta)
        if m_eur:
            eredmeny["eur_eladasi"] = float(m_eur.group(2).replace(",", "."))
            eredmeny["forras"] = "CIB Bank élő"
        m_ron = re.search(r"\bRON\b.*?(\d{2}[,.]\d{2}).*?(\d{2}[,.]\d{2})", tiszta)
        if m_ron:
            eredmeny["ron_veteli"] = float(m_ron.group(1).replace(",", "."))
    except Exception:
        pass

    if eredmeny["eur_eladasi"] is None or eredmeny["ron_veteli"] is None:
        try:
            req2 = urllib.request.Request(ekb_url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req2, timeout=8) as resp2:
                data = json.loads(resp2.read().decode("utf-8"))
            rates = data.get("rates", {})
            if eredmeny["eur_eladasi"] is None and "HUF" in rates:
                eredmeny["eur_eladasi"] = round(float(rates["HUF"]), 2)
                eredmeny["forras"] = "EKB közép"
            if eredmeny["ron_veteli"] is None and "HUF" in rates and "RON" in rates:
                eredmeny["ron_veteli"] = round(float(rates["HUF"]) / float(rates["RON"]), 2)
        except Exception:
            pass

    if eredmeny["eur_eladasi"] is None:
        eredmeny["eur_eladasi"] = 385.0
    if eredmeny["ron_veteli"] is None:
        eredmeny["ron_veteli"] = 76.0
    eredmeny["frissitve"] = datetime.now(ZoneInfo("Europe/Budapest")).strftime("%H:%M")
    return eredmeny

st.title("🌸 Virág Rendelés & Készlet App")

with st.sidebar:
    if admin_pw and st.session_state.get("admin_belepve", False):
        if st.button("🔒 Kijelentkezés", use_container_width=True):
            st.session_state["admin_belepve"] = False
            st.rerun()

    st.header("⚙️ Beállítások")
    try:
        alap_api_kulcs = st.secrets.get("GEMINI_API_KEY", "")
    except Exception:
        alap_api_kulcs = ""
    api_key = st.text_input("Google Gemini API kulcs:", value=alap_api_kulcs, type="password")

    st.divider()
    st.subheader("💱 Aktuális Árfolyamok")
    cib_adatok = leker_cib_arfolyamok()
    st.caption(f"Forrás: **{cib_adatok['forras']}** ({cib_adatok['frissitve']})")

    if st.button("🔄 Árfolyamok frissítése most", use_container_width=True):
        leker_cib_arfolyamok.clear()
        st.session_state.pop("eur_arfolyam_txt", None)
        st.session_state.pop("ron_arfolyam_input", None)
        st.session_state.pop("editor_alap_df", None)
        st.session_state.pop("editor_alap_kulcs", None)
        st.rerun()

    if "eur_arfolyam_txt" not in st.session_state:
        st.session_state["eur_arfolyam_txt"] = f"{float(cib_adatok['eur_eladasi']):.2f}"

    eur_txt = st.text_input("EUR eladási árfolyam (Ft):", key="eur_arfolyam_txt")
    try:
        eur_arfolyam = float(eur_txt.replace(",", ".").strip())
        if eur_arfolyam < 200.0:
            eur_arfolyam = float(cib_adatok["eur_eladasi"])
            st.session_state["eur_arfolyam_txt"] = f"{eur_arfolyam:.2f}"
    except Exception:
        eur_arfolyam = float(cib_adatok["eur_eladasi"])

    ron_arfolyam = st.number_input("RON vételi árfolyam (Ft):", min_value=50.0, max_value=150.0, value=float(cib_adatok["ron_veteli"]), step=0.1, key="ron_arfolyam_input")
    st.session_state["aktiv_ron_arfolyam"] = ron_arfolyam

    st.divider()
    st.subheader("💸 Költség & ÁFA Beállítások")
    banki_dij_szazalek = st.number_input("Banki átutalási díj (%):", min_value=0.0, max_value=10.0, value=0.60, step=0.05)
    havi_fix_szazalek = st.number_input("Havi fix költség (%):", min_value=0.0, max_value=20.0, value=1.50, step=0.10)

    st.divider()
    st.subheader("📚 Saját Kategória Szótár")
    gh_token, gh_repo = github_adatok()
    if gh_token and gh_repo:
        st.success(f"☁️ Felhő szinkron aktív (GitHub)")
    else:
        st.warning("⚠️ Helyi mód (adj meg GITHUB_TOKEN-t a Secrets-ben a végleges mentéshez)")

    szotar = sajat_szotar_betoltes()
    st.caption(f"Mentett egyedi szabályok: **{len(szotar)} db**")

    uj_kulcs = st.text_input("Terméknév részlet (pl. 'kalanchoe'):").strip().lower()
    uj_kat = st.selectbox("Kategória hozzárendelése:", KATEGORIAK)
    if st.button("💾 Szabály mentése", use_container_width=True):
        if uj_kulcs:
            szotar[uj_kulcs] = uj_kat
            sajat_szotar_mentes(szotar)
            if github_szotar_mentes(szotar):
                st.toast("☁️ Szabály elmentve a GitHub felhőbe!")
            st.rerun()

    if szotar:
        with st.expander("Mentett szabályok megtekintése / törlése"):
            for k, v in list(szotar.items()):
                c_s1, c_s2 = st.columns([3, 1])
                c_s1.write(f"**{k}** → {v}")
                if c_s2.button("🗑️", key=f"del_szot_{k}"):
                    del szotar[k]
                    sajat_szotar_mentes(szotar)
                    github_szotar_mentes(szotar)
                    st.rerun()

tab1, tab2, tab3 = st.tabs([
    "🧮 Napi Kalkuláció & Viber",
    "📊 Készlet & Eladás Összevetés",
    "🧾 Bejövő Számla Ellenőrző"
])

with tab1:
    megjelenit_kalkulacio(api_key, eur_arfolyam, kategoria_felismeres, szamra_konvertal, banki_dij_szazalek, havi_fix_szazalek)

with tab2:
    megjelenit_keszlet(kategoria_felismeres, szamra_konvertal, tabla_beolvasas_biztosan)

with tab3:
    megjelenit_ellenorzo(szamra_konvertal, tabla_beolvasas_biztosan)
