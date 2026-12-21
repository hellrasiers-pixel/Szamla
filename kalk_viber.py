import streamlit as st
import math
from kategoria_seged import github_adatok, github_json_betoltes, github_json_mentes
from vevoi_rendeles import kinalat_felho_mentes

def _app_url_betoltes():
    if "mentett_app_url" not in st.session_state:
        token, _ = github_adatok()
        if token:
            adat, sha = github_json_betoltes("app_beallitasok.json")
            if sha:
                st.session_state["gh_sha_app_beallitasok.json"] = sha
            st.session_state["mentett_app_url"] = adat.get("app_url", "") if isinstance(adat, dict) else ""
        else:
            st.session_state["mentett_app_url"] = ""
    return st.session_state["mentett_app_url"]

def megjelenit_viber_blokk(szerkesztett_df):
    st.divider()
    st.subheader("📱 Viber Árlista & Vevői Rendelési Link")

    vc1, vc2, vc3 = st.columns([1.4, 1.2, 1.2])
    with vc1:
        lista_nyelv = st.radio(
            "Árlista típusa:",
            ["🇭🇺 Magyar (Bruttó Ft)", "🇪🇺 EU / Román (0% ÁFA – LEI & Ft)"],
            horizontal=True
        )
    with vc2:
        ron_arfolyam = st.number_input(
            "1 RON (LEI) árfolyama (Ft):",
            min_value=50.0,
            max_value=150.0,
            value=78.0,
            step=0.5
        )
    with vc3:
        alap_url = _app_url_betoltes()
        app_url = st.text_input(
            "Rendelési oldal alapcíme (URL):",
            value=alap_url,
            placeholder="https://te-appod.streamlit.app"
        )
        if app_url != alap_url:
            st.session_state["mentett_app_url"] = app_url.strip()
            token, _ = github_adatok()
            if token:
                github_json_mentes("app_beallitasok.json", {"app_url": app_url.strip()}, "App URL mentese")

    # Kínálat publikálása a ?rendeles=1 linkre
    if st.button("🌐 Aktuális kínálat feltöltése a vevői rendelési linkre (?rendeles=1)", type="primary", use_container_width=True):
        kinalat_lista = []
        for _, row in szerkesztett_df.iterrows():
            nev = str(row.get("Terméknév", "")).strip()
            if not nev or nev.lower() == "nan":
                continue
            brutto_ar = int(round(float(row.get("Eladási ár (Ft)", 0))))
            netto_ar = int(round(brutto_ar / 1.27))
            kinalat_lista.append({
                "nev": nev,
                "kategoria": str(row.get("Kategória", "Egyéb")).strip(),
                "brutto_huf": brutto_ar,
                "netto_huf": netto_ar
            })
        if kinalat_felho_mentes(kinalat_lista, ron_arfolyam=ron_arfolyam):
            st.success(f"✅ Sikeresen publikálva ({len(kinalat_lista)} tétel)! A vevők mostantól látják a ?rendeles=1 linken.")

    eu_e = "EU" in lista_nyelv
    sorok = []
    if eu_e:
        sorok.append("🌿 FRESH PLANT & FLOWER OFFER (0% EU VAT) 🌿")
        sorok.append("")
    else:
        sorok.append("🌿 FRISS VIRÁG & NÖVÉNY KÍNÁLAT 🌿")
        sorok.append("")

    for _, row in szerkesztett_df.iterrows():
        nev = str(row.get("Terméknév", "")).strip()
        if not nev or nev.lower() == "nan":
            continue
        brutto_ar = int(round(float(row.get("Eladási ár (Ft)", 0))))
        if eu_e:
            netto_huf = int(round(brutto_ar / 1.27))
            netto_lei = math.ceil((netto_huf / ron_arfolyam) * 10) / 10.0
            sorok.append(f"• {nev} – {netto_lei:.2f} LEI ({netto_huf:,} Ft)".replace(",", " "))
        else:
            sorok.append(f"• {nev} – {brutto_ar:,} Ft".replace(",", " "))

    tiszta_url = app_url.strip().rstrip("/")
    if tiszta_url:
        rendeles_url = f"{tiszta_url}/?rendeles=1"
        sorok.append("")
        if eu_e:
            sorok.append(f"👉 Place your order online here: {rendeles_url}")
        else:
            sorok.append(f"👉 Rendelés leadása online itt: {rendeles_url}")

    viber_szoveg = "\n".join(sorok)
    st.text_area("Kimásolható Viber üzenet (a jobb felső sarokban lévő ikonnal egy kattintással másolható):", value=viber_szoveg, height=280)
