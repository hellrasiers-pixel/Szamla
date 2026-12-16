import streamlit as st
import json
import urllib.parse
from datetime import datetime

st.set_page_config(page_title="Kalkulátor + Viber Megosztás", page_icon="🧮", layout="centered")

st.title("🧮 Kalkulátor és Előzmény Kezelő")

if "eredmeny_szoveg" not in st.session_state:
    st.session_state.eredmeny_szoveg = ""
if "adatok" not in st.session_state:
    st.session_state.adatok = {}

def viber_link_generalas(szoveg: str) -> str:
    kodolt = urllib.parse.quote(szoveg)
    return f"viber://forward?text={kodolt}"

def szoveg_osszeallitas(adat: dict) -> str:
    return (
        f"📋 Kalkuláció ({adat.get('datum', '')})\n"
        f"• Megnevezés: {adat.get('megnevezes', 'Nincs megadva')}\n"
        f"• Alapösszeg: {adat.get('alaposszeg', 0):,.0f} Ft\n"
        f"• Mennyiség: {adat.get('mennyiseg', 1)} db\n"
        f"• Kedvezmény: {adat.get('kedvezmeny', 0)}%\n"
        f"• Végösszeg: {adat.get('vegosszeg', 0):,.0f} Ft"
    ).replace(",", " ")

tab1, tab2 = st.tabs(["🆕 Új kalkuláció", "📂 Korábbi kalkuláció betöltése"])

with tab1:
    st.subheader("Új kalkuláció készítése")
    megnevezes = st.text_input("Tétel / Ügyfél megnevezése", value="Árajánlat")
    col1, col2, col3 = st.columns(3)
    with col1:
        alaposszeg = st.number_input("Egységár (Ft)", min_value=0.0, value=10000.0, step=500.0)
    with col2:
        mennyiseg = st.number_input("Mennyiség (db)", min_value=1, value=1, step=1)
    with col3:
        kedvezmeny = st.number_input("Kedvezmény (%)", min_value=0.0, max_value=100.0, value=0.0, step=1.0)

    if st.button("Számítás", type="primary"):
        brutto = alaposszeg * mennyiseg
        vegosszeg = brutto * (1 - kedvezmeny / 100.0)
        adat = {
            "datum": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "megnevezes": megnevezes,
            "alaposszeg": alaposszeg,
            "mennyiseg": mennyiseg,
            "kedvezmeny": kedvezmeny,
            "vegosszeg": vegosszeg
        }
        st.session_state.adatok = adat
        st.session_state.eredmeny_szoveg = szoveg_osszeallitas(adat)

with tab2:
    st.subheader("Korábban mentett kalkuláció (.json) betöltése")
    feltoltott_fajl = st.file_uploader("Válassz ki egy mentett .json kalkulációt", type=["json"])
    if feltoltott_fajl is not None:
        try:
            betoltott_adat = json.load(feltoltott_fajl)
            st.session_state.adatok = betoltott_adat
            st.session_state.eredmeny_szoveg = szoveg_osszeallitas(betoltott_adat)
            st.success("Sikeres betöltés! Az eredmény alább megtekinthető és elküldhető Viberen.")
        except Exception as e:
            st.error(f"Hiba a fájl beolvasásakor: {e}")

if st.session_state.eredmeny_szoveg:
    st.divider()
    st.subheader("📤 Eredmény, Mentés és Küldés Viberen")
    
    szerkesztheto_szoveg = st.text_area(
        "Küldendő szöveg (szükség esetén módosítható):",
        value=st.session_state.eredmeny_szoveg,
        height=160
    )

    col_a, col_b = st.columns(2)
    with col_a:
        viber_url = viber_link_generalas(szerkesztheto_szoveg)
        st.link_button("📲 Küldés Viberen", viber_url, type="primary", use_container_width=True)
    
    with col_b:
        json_str = json.dumps(st.session_state.adatok, ensure_ascii=False, indent=2)
        fajlnev = f"kalkulacio_{datetime.now().strftime('%Y%m%d_%H%M')}.json"
        st.download_button(
            label="💾 Kalkuláció mentése (.json)",
            data=json_str,
            file_name=fajlnev,
            mime="application/json",
            use_container_width=True
        )
