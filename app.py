import streamlit as st
import pandas as pd
import io
import json
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

st.set_page_config(page_title="Virág Rendelés & Készlet", page_icon="🌸", layout="wide")

# === ADMIN JELSZAVAS VÉDELEM ===
admin_jelszo = st.secrets.get("ADMIN_JELSZO", "")
if admin_jelszo:
    qp = st.query_params
    if qp.get("admin") == str(admin_jelszo):
        st.session_state["admin_belepett"] = True

    if not st.session_state.get("admin_belepett", False):
        st.markdown("## 🔒 Virág Rendelés & Készlet – Admin Belépés")
        st.info("Az üzleti adatok, árrések és számlák megtekintéséhez add meg az admin jelszót.")
        with st.form("admin_login_form"):
            beirt_jelszo = st.text_input("Admin jelszó:", type="password")
            if st.form_submit_button("Belépés", type="primary"):
                if beirt_jelszo == str(admin_jelszo):
                    st.session_state["admin_belepett"] = True
                    st.rerun()
                else:
                    st.error("❌ Hibás jelszó!")
        st.stop()

import kategoria_seged
from ful_kalkulacio import megjelenit_kalkulacio
from ful_keszlet import megjelenit_keszlet
from ful_ellenorzo import megjelenit_ellenorzo

ALAP_KATEGORIAK = [
    "Orchidea", "Rózsa", "Ciklámen", "Korallvirág", "Krizantém",
    "Zöldnövény", "Kaktusz / Pozsgás", "Vágott virág", "Kaspó / Kellék", "Egyéb virág"
]

def kategoria_felismeres_biztos(nev):
    if hasattr(kategoria_seged, "kategoria_felismeres"):
        return kategoria_seged.kategoria_felismeres(nev)
    s = str(nev).lower()
    sajat = st.session_state.get("sajat_szotar", {})
    for kulcs, kat in sajat.items():
        if kulcs.lower() in s:
            return kat
    if any(w in s for w in ["phalaenopsis", "orchidea", "dendrobium", "cymbidium", "cambria"]):
        return "Orchidea"
    if any(w in s for w in ["rosa", "rózsa", "kordana"]):
        return "Rózsa"
    if any(w in s for w in ["cyclamen", "ciklámen"]):
        return "Ciklámen"
    if any(w in s for w in ["kalanchoe", "korall"]):
        return "Korallvirág"
    if any(w in s for w in ["chrysant", "krizantém"]):
        return "Krizantém"
    if any(w in s for w in ["cactus", "kaktusz", "succulent", "echeveria", "aloe", "haworthia"]):
        return "Kaktusz / Pozsgás"
    if any(w in s for w in ["kaspó", "cserép", "kerámia", "kosár", "tál", "föld", "tápoldat"]):
        return "Kaspó / Kellék"
    if any(w in s for w in ["ficus", "monstera", "dracaena", "zamioculcas", "spathiphyllum", "anthurium", "hedera", "palm"]):
        return "Zöldnövény"
    return "Egyéb virág"

def szamra_konvertal(ertek):
    if ertek is None or (isinstance(ertek, float) and pd.isna(ertek)):
        return 0.0
    if isinstance(ertek, (int, float)):
        return float(ertek)
    s = str(ertek).strip().replace("\xa0", "").replace(" ", "")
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

def tabla_beolvasas_biztosan(feltoltott_fajl):
    nev = feltoltott_fajl.name.lower()
    if nev.endswith(".csv"):
        nyers = feltoltott_fajl.getvalue()
        for enc in ["utf-8-sig", "utf-8", "cp1250", "latin1"]:
            try:
                szoveg = nyers.decode(enc)
                elvalaszto = ";" if szoveg.count(";") > szoveg.count(",") else ","
                return pd.read_csv(io.StringIO(szoveg), sep=elvalaszto)
            except Exception:
                continue
        return pd.read_csv(io.BytesIO(nyers))
    return pd.read_excel(feltoltott_fajl)

@st.cache_data(ttl=1800)
def elerheto_eur_arfolyam():
    try:
        req = urllib.request.Request("https://api.frankfurter.app/latest?from=EUR&to=HUF", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            adat = json.loads(resp.read().decode("utf-8"))
            huf = float(adat["rates"]["HUF"])
            if huf > 250:
                return round(huf, 2)
    except Exception:
        pass
    return 405.0

defaults = {
    "tetelek": [],
    "feldolgozott_fajlok": set(),
    "transport_eur_osszeg": 0.0,
    "szkt_ft": 0,
    "mentett_szkt_betoltve": False,
    "hianyzik_transport": False,
    "banki_dij_ft": 0,
    "korabbi_kategoria_df": None,
    "keszlet_beszerzes_df": None,
    "keszlet_eladas_df": None,
    "keszlet_kulfoldi_netto_ft": 0,
    "ellenorzo_bejovo_df": None,
    "ellenorzo_kimeno_df": None,
    "pipalt_szamlak": {},
    "merleg_hetek": [0, 0, 0, 0, 0],
    "merleg_kulfoldi_kezi_ft": 0,
    "sajat_szotar": {},
    "eur_frissites_verzio": 0
}
for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v

if not st.session_state.get("github_indulaskor_betoltve", False):
    token, _ = kategoria_seged.github_adatok()
    if token:
        if hasattr(kategoria_seged, "sajat_szotar_betoltes"):
            st.session_state["sajat_szotar"] = kategoria_seged.sajat_szotar_betoltes()
        else:
            sz_adat, _ = kategoria_seged.github_json_betoltes("sajat_szotar.json")
            if isinstance(sz_adat, dict):
                st.session_state["sajat_szotar"] = sz_adat
        pipak, _ = kategoria_seged.github_json_betoltes("pipalt_szamlak.json")
        if isinstance(pipak, dict):
            st.session_state["pipalt_szamlak"].update(pipak)
    st.session_state["github_indulaskor_betoltve"] = True

with st.sidebar:
    if admin_jelszo and st.session_state.get("admin_belepett", False):
        if st.button("🔒 Kijelentkezés", use_container_width=True):
            st.session_state["admin_belepett"] = False
            st.rerun()
        st.divider()

    st.header("⚙️ Alapbeállítások")
    api_key = st.text_input("Google Gemini API kulcs:", value=st.secrets.get("GEMINI_API_KEY", ""), type="password")

    elo_eur = elerheto_eur_arfolyam()
    if "oldalsav_eur_szoveg" not in st.session_state:
        st.session_state["oldalsav_eur_szoveg"] = f"{elo_eur:.2f}"

    eur_szoveg = st.text_input("EUR árfolyam (Ft):", key="oldalsav_eur_szoveg")
    eur_arfolyam = szamra_konvertal(eur_szoveg)
    if eur_arfolyam < 200.0:
        eur_arfolyam = elo_eur
        st.session_state["oldalsav_eur_szoveg"] = f"{elo_eur:.2f}"

    if st.button("🔄 Árfolyamok frissítése most", use_container_width=True):
        elerheto_eur_arfolyam.clear()
        uj_eur = elerheto_eur_arfolyam()
        st.session_state["oldalsav_eur_szoveg"] = f"{uj_eur:.2f}"
        st.session_state["eur_frissites_verzio"] = st.session_state.get("eur_frissites_verzio", 0) + 1
        st.session_state.pop("editor_alap_df", None)
        st.session_state.pop("editor_alap_kulcs", None)
        st.rerun()

    st.divider()
    banki_dij_szazalek = st.number_input("Banki átutalási díj (%):", min_value=0.0, max_value=10.0, value=0.60, step=0.05)
    havi_fix_szazalek = st.number_input("Havi fix költség átalány (%):", min_value=0.0, max_value=20.0, value=1.50, step=0.10)

    st.divider()
    st.subheader("📚 Saját Kategória Szótár")
    token, _ = kategoria_seged.github_adatok()
    if token:
        st.caption("☁️ Felhő szinkron aktív (GitHub)")
    else:
        st.caption("⚠️ Helyi mód (nincs GitHub token)")

    with st.expander("➕ Új szó tanítása a szótárnak"):
        uj_kulcsszo = st.text_input("Növénynév részlet (pl. 'begonia'):")
        uj_kat = st.selectbox("Kategória:", ALAP_KATEGORIAK)
        if st.button("Mentés a szótárba", use_container_width=True) and uj_kulcsszo.strip():
            st.session_state["sajat_szotar"][uj_kulcsszo.strip().lower()] = uj_kat
            if hasattr(kategoria_seged, "sajat_szotar_mentes"):
                kategoria_seged.sajat_szotar_mentes(st.session_state["sajat_szotar"])
            else:
                kategoria_seged.github_json_mentes("sajat_szotar.json", st.session_state["sajat_szotar"], "Szotar frissitese")
            st.success(f"Elmentve: {uj_kulcsszo.strip()} → {uj_kat}")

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
        tabla_beolvasas_biztosan=tabla_beolvasas_biztosan
    )
