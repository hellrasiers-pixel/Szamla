import urllib.parse
from datetime import datetime
from zoneinfo import ZoneInfo
import streamlit as st
import pandas as pd
from kategoria_seged import github_adatok, github_json_mentes
from kalk_ai import kerekitett_nyitasi_ido

def _biztos_float(ertek, alap=0.0):
    if ertek is None:
        return alap
    try:
        if isinstance(ertek, (int, float)):
            if pd.isna(ertek):
                return alap
            return float(ertek)
        s = str(ertek).replace(" ", "").replace("\xa0", "").replace("Ft", "").replace("LEI", "").replace(",", ".").strip()
        return float(s) if s else alap
    except Exception:
        return alap

def _biztos_int(ertek, alap=0):
    return int(round(_biztos_float(ertek, float(alap))))

def megjelenit_viber_blokk(szerkesztett_df, nyitasi_ido=None, eur_arfolyam=None, ron_arfolyam=None):
    st.divider()
    st.subheader("📱 Viber Árlista & Rendelési Link Kiküldése")

    if nyitasi_ido is None:
        nyitasi_ido = st.session_state.get("viber_nyitasi_ido") or kerekitett_nyitasi_ido()
    if eur_arfolyam is None:
        eur_arfolyam = _biztos_float(st.session_state.get("eur_arfolyam", 390.0), 390.0)
    if ron_arfolyam is None:
        ron_arfolyam = _biztos_float(st.session_state.get("ron_arfolyam", 78.5), 78.5)

    vc1, vc2, vc3 = st.columns([1.2, 1.2, 1.6])
    with vc1:
        nyelv_mod = st.radio(
            "Árlista nyelve és pénzneme:",
            ["🇭🇺 Magyar (Bruttó Ft)", "🇪🇺 / 🇷🇴 EU / Román (0% VAT LEI & Ft)"],
            key="viber_nyelv_radio"
        )
    with vc2:
        beirt_nyitas = st.text_input(
            "Nyitás / átvétel időpontja:",
            value=str(nyitasi_ido),
            key="viber_nyitas_input"
        )
    with vc3:
        app_url = st.text_input(
            "Rendelési oldal alap webcíme (opcionális):",
            value=st.session_state.get("sajat_app_url", ""),
            placeholder="pl. https://te-appod.streamlit.app",
            key="viber_app_url_input"
        )
        st.session_state["sajat_app_url"] = app_url.strip()

    tetelek_lista = []
    if szerkesztett_df is not None and not szerkesztett_df.empty:
        for _, r in szerkesztett_df.iterrows():
            nev = str(r.get("Terméknév", "")).strip()
            if not nev:
                continue

            fix_ar = _biztos_int(r.get("Fix eladási ár", 0), 0)
            szamolt_ar = _biztos_int(r.get("Eladási ár (Ft)", 0), 0)
            brutto_huf = fix_ar if fix_ar > 0 else szamolt_ar
            if brutto_huf <= 0:
                continue

            netto_huf = int(round(brutto_huf / 1.27))
            netto_ron = round(netto_huf / ron_arfolyam, 2) if ron_arfolyam > 0 else 0.0
            kategoria = str(r.get("Kategória", "Egyéb")).strip() or "Egyéb"

            egyseg = _biztos_float(r.get("Egység (Box)", 1), 1.0)
            db_per_egys = _biztos_float(r.get("Db / Egység", 1), 1.0)
            ossz_db = int(round(egyseg * db_per_egys))

            tetelek_lista.append({
                "termeknev": nev,
                "kategoria": kategoria,
                "brutto_huf": brutto_huf,
                "netto_huf": netto_huf,
                "netto_ron": netto_ron,
                "keszlet_db": ossz_db
            })

    # Kínálat publikálása a vevői rendelési linkhez
    if st.button("🌐 Kínálat feltöltése a vevői rendelési linkre (?rendeles=1)", use_container_width=True):
        token, _ = github_adatok()
        if not token:
            st.error("❌ Nincs beállítva GitHub token a felhő mentéshez!")
        elif not tetelek_lista:
            st.warning("⚠️ Nincs feltölthető tétel a táblázatban!")
        else:
            csomag = {
                "frissitve": datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M"),
                "nyitasi_ido": beirt_nyitas,
                "ron_arfolyam": ron_arfolyam,
                "eur_arfolyam": eur_arfolyam,
                "tetelek": tetelek_lista
            }
            if github_json_mentes("aktualis_kinalat.json", csomag, "Aktualis vevoi kinalat frissitese"):
                st.success(f"✅ Sikeresen publikálva ({len(tetelek_lista)} tétel)! A vásárlók már látják a rendelési linken.")

    # Viber szöveg összeállítása
    ma_str = datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d.")
    sorok = []
    if "Magyar" in nyelv_mod:
        sorok.append(f"🌸 FRISS ÁRUKÉSZLET – {ma_str} 🌸")
        if beirt_nyitas:
            sorok.append(f"🕒 Nyitás / átvétel: {beirt_nyitas}-tól")
        sorok.append("💰 Az árak bruttó (27% ÁFÁ-s) forint árak:")
        sorok.append("")
        for t in tetelek_lista:
            ar_str = f"{t['brutto_huf']:,}".replace(",", " ")
            sorok.append(f"▪️ {t['termeknev']} – {ar_str} Ft")
    else:
        sorok.append(f"🌸 FRESH ARRIVALS / OFERTĂ FLORI – {ma_str} 🌸")
        if beirt_nyitas:
            sorok.append(f"🕒 Opening / Deschidere: {beirt_nyitas}")
        sorok.append("💰 Prices are NET (0% EU VAT):")
        sorok.append("")
        for t in tetelek_lista:
            huf_str = f"{t['netto_huf']:,}".replace(",", " ")
            sorok.append(f"▪️ {t['termeknev']} – {t['netto_ron']:.2f} LEI ({huf_str} Ft)")

    tiszta_url = app_url.strip().rstrip("/")
    if tiszta_url:
        if "?rendeles=1" not in tiszta_url:
            rendeles_link = f"{tiszta_url}/?rendeles=1"
        else:
            rendeles_link = tiszta_url
        sorok.append("")
        if "Magyar" in nyelv_mod:
            sorok.append(f"🛒 Rendelés leadása itt: {rendeles_link}")
        else:
            sorok.append(f"🛒 Place your order / Comandă aici: {rendeles_link}")

    viber_szoveg = "\n".join(sorok)

    st.caption("📋 Kattints a szövegdoboz jobb felső sarkában lévő másolás ikonra, majd nyisd meg a Vibert:")
    st.code(viber_szoveg, language=None)

    st.link_button("🟣 Viber megnyitása", "viber://chat", use_container_width=True)
