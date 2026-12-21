import urllib.parse
import json
import streamlit as st
import pandas as pd
import streamlit.components.v1 as components
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from kategoria_seged import github_adatok, github_json_mentes

def _kovetkezo_nyitas_szoveg():
    most = datetime.now(ZoneInfo("Europe/Budapest"))
    cel = most + timedelta(hours=2, minutes=30)
    percek = cel.hour * 60 + cel.minute
    ker_percek = round(percek / 15) * 15
    ora = (ker_percek // 60) % 24
    perc = ker_percek % 60
    return f"{ora:02d}:{perc:02d}"

def megjelenit_viber_blokk(szerkesztett_df):
    st.divider()
    st.subheader("📲 Viber Árlista & Vevői Rendelési Link")

    if szerkesztett_df is None or szerkesztett_df.empty:
        st.info("Nincs megjeleníthető tétel a Viber listához.")
        return

    vc1, vc2, vc3 = st.columns(3)
    with vc1:
        nyelv_mod = st.radio(
            "Árlista típusa / nyelve:",
            ["🇭🇺 Magyar (Bruttó Ft)", "🇪🇺 / 🇷🇴 EU / Román (0% ÁFA - LEI & Ft)"],
            key="viber_nyelv_mod"
        )
    with vc2:
        ron_arfolyam = st.number_input(
            "RON (LEI) árfolyam (1 RON = ? Ft):",
            min_value=50.0,
            max_value=150.0,
            value=float(st.session_state.get("viber_ron_arf", 81.0)),
            step=0.5,
            key="viber_ron_input"
        )
        st.session_state["viber_ron_arf"] = ron_arfolyam
    with vc3:
        nyitasi_ido = st.text_input(
            "Nyitási / átvételi idő:",
            value=_kovetkezo_nyitas_szoveg(),
            key="viber_nyitas_ido"
        )

    app_url_alap = st.text_input(
        "Alkalmazásod publikus webcíme (a rendelési linkhez):",
        value=st.session_state.get("viber_app_url", ""),
        placeholder="pl. https://virag-kalkulator.streamlit.app",
        key="viber_app_url_input"
    ).strip().rstrip("/")
    st.session_state["viber_app_url"] = app_url_alap

    rendeles_link = f"{app_url_alap}/?rendeles=1" if app_url_alap else ""

    # Kínálat publikálása a felhőbe a vevői rendelési oldalhoz
    if st.button("🌐 Kínálat feltöltése a vevői rendelési linkre", type="primary", use_container_width=True):
        token, _ = github_adatok()
        if not token:
            st.error("⚠️ Nincs beállítva GitHub token a Secrets-ben!")
        else:
            kinalat_tetelek = []
            for _, row in szerkesztett_df.iterrows():
                nev = str(row.get("Terméknév", "")).strip()
                if not nev or nev.lower() == "nan":
                    continue
                brutto_ft = int(round(float(row.get("Eladási ár (Ft)", 0) or 0)))
                if brutto_ft <= 0:
                    continue
                netto_ft = int(round(brutto_ft / 1.27))
                netto_lei = round(netto_ft / ron_arfolyam, 2) if ron_arfolyam > 0 else 0.0
                kat = str(row.get("Kategória", "Egyéb")).strip() or "Egyéb"
                kinalat_tetelek.append({
                    "termeknev": nev,
                    "kategoria": kat,
                    "brutto_ft": brutto_ft,
                    "netto_ft": netto_ft,
                    "netto_lei": netto_lei
                })
            csomag = {
                "frissitve": datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M"),
                "ron_arfolyam": ron_arfolyam,
                "nyitasi_ido": nyitasi_ido,
                "tetelek": kinalat_tetelek
            }
            if github_json_mentes("aktualis_kinalat.json", csomag, "Aktualis vevoi kinalat frissitese"):
                st.success(f"✅ {len(kinalat_tetelek)} db virág sikeresen publikálva a vevői rendelési linkre!")

    # Viber szöveg összeállítása
    eu_mod = "EU" in nyelv_mod
    sorok = []
    if eu_mod:
        sorok.append(f"🌸 FRESH FLOWERS & PLANTS LIST (0% VAT - EU) 🌸")
        sorok.append(f"🕒 Open / Pickup from: {nyitasi_ido}")
        sorok.append("")
    else:
        sorok.append(f"🌸 FRISS VIRÁG & NÖVÉNY KÍNÁLAT 🌸")
        sorok.append(f"🕒 Nyitás / Átvétel: {nyitasi_ido}-tól")
        sorok.append("")

    for _, row in szerkesztett_df.iterrows():
        nev = str(row.get("Terméknév", "")).strip()
        if not nev or nev.lower() == "nan":
            continue
        brutto_ft = int(round(float(row.get("Eladási ár (Ft)", 0) or 0)))
        if brutto_ft <= 0:
            continue
        if eu_mod:
            netto_ft = int(round(brutto_ft / 1.27))
            netto_lei = round(netto_ft / ron_arfolyam, 2) if ron_arfolyam > 0 else 0.0
            sorok.append(f"• {nev} — {netto_lei:.2f} LEI ({netto_ft:,} Ft) + 0% VAT".replace(",", " "))
        else:
            sorok.append(f"• {nev} — {brutto_ft:,} Ft".replace(",", " "))

    if rendeles_link:
        sorok.append("")
        if eu_mod:
            sorok.append(f"🛒 Order online here: {rendeles_link}")
        else:
            sorok.append(f"🛒 Rendelés leadása itt: {rendeles_link}")

    vegso_szoveg = "\n".join(sorok)

    st.markdown("**📋 Kimásolható Viber üzenet (a jobb felső sarokban lévő másolás ikonnal vagy az alábbi gombbal):**")
    st.code(vegso_szoveg, language=None)

    # Egykattintásos JS vágólapra másoló gomb (a hosszú listákat is hiánytalanul másolja)
    escaped_text = json.dumps(vegso_szoveg)
    components.html(
        f"""
        <button onclick='navigator.clipboard.writeText({escaped_text}).then(() => {{
            this.innerText = "✅ Sikeresen a vágólapra másolva!";
            this.style.backgroundColor = "#16a34a";
        }})' style="
            width: 100%;
            padding: 10px 16px;
            background-color: #7360f2;
            color: white;
            border: none;
            border-radius: 8px;
            font-size: 15px;
            font-weight: 600;
            cursor: pointer;
        ">📋 Teljes Viber árlista másolása vágólapra</button>
        """,
        height=52
    )
