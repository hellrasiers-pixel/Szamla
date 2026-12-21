import streamlit as st
import pandas as pd
import io
import json
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

st.set_page_config(page_title="Virág Rendelés & Készlet App", page_icon="🌸", layout="wide")

# === ADMIN JELSZAVAS VÉDELEM ===
admin_jelszo = st.secrets.get("ADMIN_JELSZO", "")
if admin_jelszo:
    if st.query_params.get("admin") == str(admin_jelszo):
        st.session_state["admin_belepve"] = True
    if not st.session_state.get("admin_belepve", False):
        st.title("🔒 Virág Rendelés & Készlet App")
        st.info("Az adminisztrációs felület megtekintéséhez add meg a belépési jelszót.")
        with st.form("admin_login_form"):
            beirt_pw = st.text_input("Admin jelszó:", type="password")
            if st.form_submit_button("Belépés", type="primary"):
                if beirt_pw == str(admin_jelszo):
                    st.session_state["admin_belepve"] = True
                    st.rerun()
                else:
                    st.error("❌ Hibás jelszó!")
        st.stop()

import kategoria_seged
from kategoria_seged import github_adatok, github_json_betoltes, github_json_mentes
from ful_kalkulacio import megjelenit_kalkulacio
from ful_keszlet import megjelenit_keszlet
from ful_ellenorzo import megjelenit_ellenorzo

KATEGORIAK = getattr(kategoria_seged, "KATEGORIAK", [
    "Orchidea", "Rózsa", "Ciklámen", "Korallvirág (Kalanchoe)",
    "Krizantém", "Tulipán / Hagymás", "Egynyári / Balkon",
    "Zöldnövény / Levéldísznövény", "Kaktusz / Pozsgás",
    "Kaspó / Kellék", "Vágott virág", "Egyéb növény"
])

def kategoria_felismeres_biztos(nev):
    if hasattr(kategoria_seged, "kategoria_felismeres"):
        return kategoria_seged.kategoria_felismeres(nev)
    s = str(nev).lower().strip()
    sajat = st.session_state.get("sajat_szotar", {})
    for kulcs, kat in sajat.items():
        if kulcs.lower() in s:
            return kat
    if any(k in s for k in ["phalaenopsis", "orchid", "dendrobium", "cymbidium", "vanda", "cambria", "miltonia"]):
        return "Orchidea"
    if any(k in s for k in ["rosa", "rózsa", "kordana"]):
        return "Rózsa"
    if any(k in s for k in ["cyclamen", "ciklámen"]):
        return "Ciklámen"
    if any(k in s for k in ["kalanchoe", "korall"]):
        return "Korallvirág (Kalanchoe)"
    if any(k in s for k in ["chrysanthemum", "krizantém"]):
        return "Krizantém"
    if any(k in s for k in ["tulipa", "tulipán", "hyacinthus", "jácint", "narcissus", "nárcisz", "muscari"]):
        return "Tulipán / Hagymás"
    if any(k in s for k in ["pelargonium", "muskátli", "petunia", "begonia", "begónia", "dipladenia", "mandevilla"]):
        return "Egynyári / Balkon"
    if any(k in s for k in ["ficus", "monstera", "dracaena", "yucca", "palm", "pálma", "spathiphyllum", "anthurium", "zamioculcas", "hedera", "borostyán", "calathea", "fern", "páfrány"]):
        return "Zöldnövény / Levéldísznövény"
    if any(k in s for k in ["cactus", "kaktusz", "succulent", "pozsgás", "echeveria", "aloe", "crassula", "haworthia", "sedum"]):
        return "Kaktusz / Pozsgás"
    if any(k in s for k in ["pot", "kaspó", "cserép", "kerámia", "kosár", "tál", "föld", "tápoldat", "üveg"]):
        return "Kaspó / Kellék"
    return "Egyéb növény"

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
    return github_json_mentes("sajat_szotar.json", szotar, "Sajat szotar frissitese")

# === ÖSSZES SZÜKSÉGES SESSION STATE INICIALIZÁLÁSA ===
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
    "korabbi_up_key": 0,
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
    "merleg_kulfoldi_kezi_eur": 0.0,
    "merleg_magyar_kezi_brutto": 0,
    "merleg_betoltott_honap": None,
    "eur_frissites_verzio": 0
}
for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v

if not st.session_state.get("github_szotar_betoltve", False):
    token, _ = github_adatok()
    if token:
        sz = sajat_szotar_betoltes_biztos()
        if sz:
            st.session_state["sajat_szotar"] = sz
        pipak, sha_p = github_json_betoltes("pipalt_szamlak.json")
        if sha_p:
            st.session_state["gh_sha_pipalt_szamlak.json"] = sha_p
        if isinstance(pipak, dict) and pipak:
            st.session_state["pipalt_szamlak"].update(pipak)
    st.session_state["github_szotar_betoltve"] = True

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

def tabla_beolvasas_biztosan(fajl):
    nev = fajl.name.lower()
    if nev.endswith(".csv"):
        nyers = fajl.getvalue()
        for enc in ["utf-8-sig", "utf-8", "cp1250", "latin1"]:
            try:
                szoveg = nyers.decode(enc)
                sep = ";" if szoveg.count(";") >= szoveg.count(",") else ","
                return pd.read_csv(io.StringIO(szoveg), sep=sep)
            except Exception:
                continue
        return pd.read_csv(fajl)
    return pd.read_excel(fajl)

@st.cache_data(ttl=1800)
def leker_elo_arfolyamok():
    eur_huf = 385.0
    ron_huf = 77.5
    forras = "Alapértelmezett"
    try:
        req = urllib.request.Request("https://open.er-api.com/v6/latest/EUR", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            adat = json.loads(resp.read().decode("utf-8"))
            rates = adat.get("rates", {})
            if "HUF" in rates:
                eur_huf = round(float(rates["HUF"]), 2)
                forras = "Élő piaci árfolyam"
            if "HUF" in rates and "RON" in rates and float(rates["RON"]) > 0:
                ron_huf = round(float(rates["HUF"]) / float(rates["RON"]), 2)
    except Exception:
        pass
    return eur_huf, ron_huf, forras

# === OLDALSÁV ===
with st.sidebar:
    if admin_jelszo:
        if st.button("🔒 Kijelentkezés", use_container_width=True):
            st.session_state["admin_belepve"] = False
            if "admin" in st.query_params:
                del st.query_params["admin"]
            st.rerun()
        st.divider()

    st.header("⚙️ Beállítások")
    elo_eur, elo_ron, arf_forras = leker_elo_arfolyamok()

    if "sidebar_eur_val" not in st.session_state or float(st.session_state["sidebar_eur_val"]) < 200.0:
        st.session_state["sidebar_eur_val"] = float(elo_eur)

    if st.button("🔄 Árfolyamok frissítése most", use_container_width=True):
        leker_elo_arfolyamok.clear()
        uj_eur, uj_ron, _ = leker_elo_arfolyamok()
        st.session_state["sidebar_eur_val"] = float(uj_eur)
        st.session_state["eur_frissites_verzio"] = st.session_state.get("eur_frissites_verzio", 0) + 1
        for k in ["editor_alap_df", "editor_alap_kulcs", "kalk_sajat_eur", "kalk_kezi_eur", "fo_eur_input"]:
            st.session_state.pop(k, None)
        st.rerun()

    eur_txt = st.text_input(
        f"EUR árfolyam (Ft) – {arf_forras}:",
        value=f"{float(st.session_state['sidebar_eur_val']):.2f}",
        key=f"sb_eur_txt_{st.session_state.get('eur_frissites_verzio', 0)}"
    )
    beirt_eur = szamra_konvertal(eur_txt)
    if beirt_eur >= 200.0:
        st.session_state["sidebar_eur_val"] = beirt_eur
    eur_arfolyam = float(st.session_state["sidebar_eur_val"])

    st.divider()
    api_key = st.text_input(
        "🔑 Google Gemini API kulcs:",
        value=st.secrets.get("GEMINI_API_KEY", ""),
        type="password"
    )

    st.divider()
    st.subheader("💰 Költség százalékok")
    banki_dij_szazalek = st.number_input("Banki átutalási díj (%):", min_value=0.0, max_value=10.0, value=0.60, step=0.05)
    havi_fix_szazalek = st.number_input("Havi fix költség átalány (%):", min_value=0.0, max_value=20.0, value=1.50, step=0.10)

    st.divider()
    with st.expander("📚 Saját Kategória Szótár"):
        token, _ = github_adatok()
        if token:
            st.success("☁️ Felhő szinkron aktív (GitHub)")
        uj_kulcs = st.text_input("Növénynév részlet (pl. orchidea):")
        uj_kat = st.selectbox("Kategória:", KATEGORIAK)
        if st.button("➕ Hozzáadás a szótárhoz", use_container_width=True):
            if uj_kulcs.strip():
                st.session_state["sajat_szotar"][uj_kulcs.strip().lower()] = uj_kat
                sajat_szotar_mentes_biztos(st.session_state["sajat_szotar"])
                st.success(f"Mentve: {uj_kulcs} -> {uj_kat}")
        if st.session_state["sajat_szotar"]:
            st.caption(f"Mentett szabályok száma: {len(st.session_state['sajat_szotar'])} db")

# === FŐCÍM ÉS FÜLEK ===
st.title("🌸 Virág Rendelés, Készlet & ÁFA Rendszer")

tab1, tab2, tab3 = st.tabs([
    "🧮 Napi Kalkuláció & Árazás",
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
        kategoria_felismeres=kategoria_felismeres_biztos,
        szamra_konvertal=szamra_konvertal,
        tabla_beolvasas_biztosan=tabla_beolvasas_biztosan
    )

with tab3:
    megjelenit_ellenorzo(
        szamra_konvertal=szamra_konvertal,
        tabla_beolvasas_biztosan=tabla_beolvasas_biztosan,
        oldalsav_eur=eur_arfolyam
    )
