import re
import json
import unicodedata
from difflib import get_close_matches
import pandas as pd
import streamlit as st

def szoveg_normalizalas(szoveg):
    if not szoveg or pd.isna(szoveg):
        return ""
    s = str(szoveg).lower().strip()
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    s = re.sub(r"\b\d+\s*(cm|mm|db|ag|agas|st|t)\b", "", s)
    s = re.sub(r"[^a-z\s]", " ", s)
    return " ".join(s.split())

def okos_kategoria_felismeres(nev, alap_szotar):
    if not nev or pd.isna(nev):
        return "Ismeretlen"
    eredeti = str(nev).strip()
    tiszta_nev = szoveg_normalizalas(eredeti)
    if not tiszta_nev:
        return eredeti

    norm_szotar = {szoveg_normalizalas(k): v for k, v in alap_szotar.items()}
    egyeni_szotar = st.session_state.get("egyeni_szotar", {})

    for kulcs, kat in egyeni_szotar.items():
        norm_k = szoveg_normalizalas(kulcs)
        if norm_k and norm_k in tiszta_nev:
            return kat

    for kulcsszo, kategoria in norm_szotar.items():
        if kulcsszo and kulcsszo in tiszta_nev:
            return kategoria

    szavak = tiszta_nev.split()
    szotar_kulcsok = list(norm_szotar.keys())
    for szo in szavak:
        if len(szo) >= 4:
            talalat = get_close_matches(szo, szotar_kulcsok, n=1, cutoff=0.82)
            if talalat:
                return norm_szotar[talalat[0]]

    return tiszta_nev.capitalize()

def torol_egyeni_szabaly():
    kulcs = st.session_state.get("szotar_torol_sel")
    if kulcs and "egyeni_szotar" in st.session_state:
        st.session_state["egyeni_szotar"].pop(kulcs, None)
    st.session_state["szotar_up_key"] = st.session_state.get("szotar_up_key", 0) + 1

def szotar_oldalsav_ui():
    if "egyeni_szotar" not in st.session_state:
        st.session_state["egyeni_szotar"] = {}
    if "szotar_up_key" not in st.session_state:
        st.session_state["szotar_up_key"] = 0

    st.divider()
    st.subheader("📚 Saját Kategória Szótár")
    szotar_fajl = st.file_uploader(
        "Mentett szótár visszatöltése (.json):",
        type=["json"],
        key=f"szotar_up_{st.session_state['szotar_up_key']}"
    )
    if szotar_fajl:
        try:
            betoltott = json.loads(szotar_fajl.getvalue().decode("utf-8"))
            if isinstance(betoltott, dict):
                st.session_state["egyeni_szotar"].update(betoltott)
                st.session_state["szotar_up_key"] += 1
                st.rerun()
        except Exception as e:
            st.error(f"Hibás szótárfájl: {e}")

    if st.session_state["egyeni_szotar"]:
        st.caption(f"Aktív saját szabályok: **{len(st.session_state['egyeni_szotar'])} db**")
        with st.expander("✏️ Saját szabályok szerkesztése / törlése"):
            st.selectbox(
                "Válassz szabályt a törléshez:",
                list(st.session_state["egyeni_szotar"].keys()),
                format_func=lambda k: f"{k} ➔ {st.session_state['egyeni_szotar'][k]}",
                key="szotar_torol_sel"
            )
            st.button(
                "🗑️ Kiválasztott szabály törlése",
                use_container_width=True,
                on_click=torol_egyeni_szabaly
            )

        st.download_button(
            "💾 Saját szótár mentése (.json)",
            data=json.dumps(st.session_state["egyeni_szotar"], ensure_ascii=False, indent=2).encode("utf-8"),
            file_name="sajat_kategoria_szotar.json",
            mime="application/json",
            use_container_width=True
        )

def manualis_parosito_ui(alap_szotar, df_b, df_e):
    if "egyeni_szotar" not in st.session_state:
        st.session_state["egyeni_szotar"] = {}
    ismert_kats = sorted(list(set(alap_szotar.values())))
    ossz_kat = set(list(df_b["Kategória"] if df_b is not None else []) + list(df_e["Kategória"] if df_e is not None else []))
    ismeretlen_kats = sorted([
        k for k in ossz_kat
        if k not in ismert_kats and k not in st.session_state["egyeni_szotar"].values()
    ])
    if ismeretlen_kats:
        with st.expander(f"🔗 Nem besorolt tételek párosítása ({len(ismeretlen_kats)} db)"):
            pc1, pc2, pc3 = st.columns([2, 2, 1])
            with pc1:
                valasztott_tetel = st.selectbox("Melyik tétel?", ismeretlen_kats, key="par_tetel")
            with pc2:
                cel_opciok = ["➕ Új kategória létrehozása..."] + sorted(list(set(ismert_kats) | set(st.session_state["egyeni_szotar"].values())))
                valasztott_kat = st.selectbox("Melyik kategóriába tartozik?", cel_opciok, key="par_kat")
                if valasztott_kat == "➕ Új kategória létrehozása...":
                    cel_kategoria = st.text_input("Új kategória neve:", value=valasztott_tetel, key="par_uj_kat").strip()
                else:
                    cel_kategoria = valasztott_kat
            with pc3:
                st.write("")
                st.write("")
                if st.button("➕ Párosítás", use_container_width=True) and cel_kategoria:
                    kulcs = szoveg_normalizalas(valasztott_tetel) or valasztott_tetel.lower()
                    st.session_state["egyeni_szotar"][kulcs] = cel_kategoria
                    if df_b is not None:
                        df_b["Kategória"] = df_b["Kategória"].replace(valasztott_tetel, cel_kategoria)
                        st.session_state["keszlet_beszerzes_df"] = df_b.groupby("Kategória", as_index=False)["Beszerzett_db"].sum()
                    if df_e is not None:
                        df_e["Kategória"] = df_e["Kategória"].replace(valasztott_tetel, cel_kategoria)
                        st.session_state["keszlet_eladas_df"] = df_e.groupby("Kategória", as_index=False)["Eladott_db"].sum()
                    st.rerun()
