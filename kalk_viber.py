import streamlit as st
import urllib.parse
from datetime import datetime
from zoneinfo import ZoneInfo
from kalk_ai import kerekitett_nyitasi_ido
from kategoria_seged import github_adatok, github_json_mentes

def megjelenit_viber_blokk(szerkesztett_df):
    st.divider()
    st.subheader("4️⃣ Viber Árlista & Vevői Rendelési Link")

    vc1, vc2, vc3 = st.columns(3)
    with vc1:
        nyelv = st.radio("Viber üzenet nyelve:", ["🇭🇺 Magyar (Bruttó Ft)", "🇬🇧 Angol / EU (0% VAT - LEI & Ft)"], key="viber_nyelv")
    with vc2:
        ron_arfolyam = st.number_input("RON (LEI) árfolyam (1 RON = Ft):", min_value=50.0, max_value=120.0, value=78.5, step=0.1, key="viber_ron_arf")
    with vc3:
        alap_nyitas = kerekitett_nyitasi_ido()
        nyitas_ido = st.text_input("Nyitás / Átvétel időpontja:", value=alap_nyitas, key="viber_nyitas")

    app_url = st.text_input(
        "🌐 Alkalmazásod publikus webcíme (a rendelési linkhez):",
        value=st.session_state.get("publikus_app_url", ""),
        placeholder="pl. https://te-appod.streamlit.app",
        key="viber_app_url_input"
    )
    if app_url:
        st.session_state["publikus_app_url"] = app_url.strip().rstrip("/")

    tiszta_url = st.session_state.get("publikus_app_url", "").strip().rstrip("/")
    rendeles_link = f"{tiszta_url}/?rendeles=1" if tiszta_url else ""

    if st.button("🌐 Kínálat feltöltése a vevői rendelési linkre (Felhő)", type="primary", use_container_width=True):
        token, _ = github_adatok()
        if not token:
            st.error("⚠️ Nincs megadva GitHub token a Secrets-ben!")
        else:
            tetelek_lista = []
            for _, row in szerkesztett_df.iterrows():
                nev = str(row.get("Terméknév", "")).strip()
                if not nev:
                    continue
                brutto_ft = int(round(float(row.get("Eladási ár (Ft)", 0))))
                afa_sz = float(row.get("ÁFA szorzó", 1.27)) or 1.27
                netto_ft = int(round(brutto_ft / afa_sz)) if afa_sz > 1.0 else brutto_ft
                netto_lei = round(netto_ft / ron_arfolyam, 2) if ron_arfolyam > 0 else 0.0
                tetelek_lista.append({
                    "termeknev": nev,
                    "kategoria": str(row.get("Kategória", "")).strip(),
                    "brutto_ft": brutto_ft,
                    "netto_ft": netto_ft,
                    "netto_lei": netto_lei
                })
            kinalat_adat = {
                "frissitve": datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M"),
                "nyitas_ido": nyitas_ido,
                "ron_arfolyam": ron_arfolyam,
                "tetelek": tetelek_lista
            }
            if github_json_mentes("aktualis_kinalat.json", kinalat_adat, "Aktualis kinalat frissitese a vevoi linkhez"):
                st.success(f"✅ Sikeresen publikálva ({len(tetelek_lista)} tétel)! A vevők már látják a friss kínálatot.")

    ma_str = datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d.")
    magyar_e = "Magyar" in nyelv

    if magyar_e:
        sorok = [f"🌸 *FRISS VIRÁG KÍNÁLAT ({ma_str})* 🌸", f"🕒 Átvétel / Nyitás: *{nyitas_ido}*", ""]
        for _, row in szerkesztett_df.iterrows():
            nev = str(row.get("Terméknév", "")).strip()
            if not nev:
                continue
            ar = int(round(float(row.get("Eladási ár (Ft)", 0))))
            sorok.append(f"🌿 {nev} – *{ar:,} Ft*".replace(",", " "))
        if rendeles_link:
            sorok.extend(["", f"🛒 *Rendelés leadása itt (kattints a linkre):*", rendeles_link])
    else:
        sorok = [f"🌸 *FRESH FLOWER OFFER ({ma_str})* 🌸", f"🕒 Pickup / Opening: *{nyitas_ido}*", "*(0% EU VAT net prices)*", ""]
        for _, row in szerkesztett_df.iterrows():
            nev = str(row.get("Terméknév", "")).strip()
            if not nev:
                continue
            brutto_ft = float(row.get("Eladási ár (Ft)", 0))
            afa_sz = float(row.get("ÁFA szorzó", 1.27)) or 1.27
            netto_ft = int(round(brutto_ft / afa_sz)) if afa_sz > 1.0 else int(round(brutto_ft))
            netto_lei = netto_ft / ron_arfolyam if ron_arfolyam > 0 else 0.0
            sorok.append(f"🌿 {nev} – *{netto_lei:.2f} LEI* ({netto_ft:,} Ft)".replace(",", " "))
        if rendeles_link:
            sorok.extend(["", f"🛒 *Place your order here (click the link):*", rendeles_link])

    viber_szoveg = "\n".join(sorok)

    st.text_area("📋 Elkészült Viber üzenet (előnézet és másolás):", value=viber_szoveg, height=280, key="viber_preview_box")

    kodolt_szoveg = urllib.parse.quote(viber_szoveg)
    viber_uri = f"viber://forward?text={kodolt_szoveg}"

    bc1, bc2 = st.columns(2)
    with bc1:
        st.link_button("🟣 Viber megnyitása és küldés", url=viber_uri, type="primary", use_container_width=True)
    with bc2:
        if rendeles_link:
            st.link_button("👀 Vevői rendelési oldal megnyitása", url=rendeles_link, use_container_width=True)
