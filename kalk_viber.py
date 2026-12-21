import urllib.parse
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import streamlit as st
import pandas as pd
from kategoria_seged import github_adatok, github_json_betoltes, github_json_mentes


def _szam(val):
    if pd.isna(val):
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).replace("Ft", "").replace("LEI", "").replace("EUR", "")
    s = s.replace("\u00a0", "").replace(" ", "").replace(",", ".").strip()
    try:
        return float(s)
    except ValueError:
        return 0.0


def _kovetkezo_nyitas_szoveg():
    most = datetime.now(ZoneInfo("Europe/Budapest"))
    cel = most + timedelta(minutes=30)
    perc = cel.minute
    if perc < 30:
        cel = cel.replace(minute=30, second=0, microsecond=0)
    else:
        cel = (cel + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
    hatarido = cel + timedelta(hours=2, minutes=30)
    return cel.strftime("%H:%M"), hatarido.strftime("%H:%M")


def _app_url_betolt():
    if st.session_state.get("mentett_app_url"):
        return st.session_state["mentett_app_url"]
    try:
        if "APP_URL" in st.secrets and str(st.secrets["APP_URL"]).strip():
            url = str(st.secrets["APP_URL"]).strip()
            st.session_state["mentett_app_url"] = url
            return url
    except Exception:
        pass
    token, _ = github_adatok()
    if token and not st.session_state.get("app_url_keresve", False):
        st.session_state["app_url_keresve"] = True
        adat, _ = github_json_betoltes("app_beallitasok.json")
        if isinstance(adat, dict) and adat.get("app_url"):
            st.session_state["mentett_app_url"] = str(adat["app_url"]).strip()
            return st.session_state["mentett_app_url"]
    return ""


def _rendeles_link_keszit(alap_url):
    u = str(alap_url or "").strip()
    if not u:
        return ""
    if "rendeles=1" in u:
        return u
    elvalaszto = "&" if "?" in u else "?"
    return f"{u}{elvalaszto}rendeles=1"


def megjelenit_viber_blokk(df, nyitasi_ido=None, eur_arfolyam=None, ron_arfolyam=None):
    st.divider()
    st.subheader("📲 Viber Árlista & Vevői Rendelési Link")

    if df is None or df.empty:
        st.info("Nincs megjeleníthető tétel az árlistához.")
        return

    if eur_arfolyam is None:
        eur_arfolyam = float(st.session_state.get("eur_arfolyam", 395.0))
    if ron_arfolyam is None:
        ron_arfolyam = float(st.session_state.get("ron_arfolyam", 79.5))
    if ron_arfolyam <= 0:
        ron_arfolyam = 79.5

    alap_nyitas, alap_hatarido = _kovetkezo_nyitas_szoveg()

    c1, c2, c3 = st.columns([1.2, 1, 1])
    with c1:
        mod = st.radio(
            "Árlista típusa:",
            ["🇭🇺 Magyar (Bruttó Ft)", "🇪🇺 / 🇷🇴 EU / Román (0% ÁFA - LEI & Ft)"],
            horizontal=True,
            key="viber_arlista_mod"
        )
    with c2:
        opcio_kell = st.checkbox("⏳ 2,5 órás opciós üzenet hozzáadása", value=True, key="viber_opcio_chk")
    with c3:
        nyitas_str = st.text_input("Nyitás / átvétel kezdete:", value=alap_nyitas, key="viber_nyitas_inp")

    # Saját app URL automatikus betöltése és egyszeri mentése
    mentett_url = _app_url_betolt()
    u1, u2 = st.columns([3, 1])
    with u1:
        app_url_inp = st.text_input(
            "Saját alkalmazás webcíme (egyszer kell elmenteni):",
            value=mentett_url,
            placeholder="https://te-appod.streamlit.app",
            key="viber_app_url_inp"
        )
    with u2:
        st.write("")
        st.write("")
        if st.button("💾 Link mentése", use_container_width=True, key="viber_url_mentes_btn"):
            tiszta_u = app_url_inp.strip()
            st.session_state["mentett_app_url"] = tiszta_u
            token, _ = github_adatok()
            if token:
                github_json_mentes("app_beallitasok.json", {"app_url": tiszta_u}, "Alkalmazas webcim mentese")
            st.toast("✅ Webcím elmentve! Többé nem kell bemásolnod.")

    rendeles_url = _rendeles_link_keszit(app_url_inp)

    # Tételek előkészítése a felhőhöz és a Viber szöveghez
    kinalat_lista = []
    sorok_hu = ["🌸 *FRISS KÍNÁLAT* 🌸", ""]
    sorok_eu = ["🌸 *FRESH ARRIVALS (0% VAT)* 🌸", ""]

    try:
        ora, perc = map(int, nyitas_str.strip().split(":"))
        h_dt = datetime(2026, 1, 1, ora, perc) + timedelta(hours=2, minutes=30)
        hatarido_str = h_dt.strftime("%H:%M")
    except Exception:
        hatarido_str = alap_hatarido

    if opcio_kell:
        sorok_hu.append(f"⏳ *Nyitás: {nyitas_str}* — A rendeléseket {hatarido_str}-ig tudjuk opcióban tartani!")
        sorok_hu.append("")
        sorok_eu.append(f"⏳ *Opening: {nyitas_str}* — Orders are held on option until {hatarido_str}!")
        sorok_eu.append("")

    for _, r in df.iterrows():
        nev = ""
        for k in ["Terméknév", "Megnevezés", "Név", "nev"]:
            if k in df.columns and pd.notna(r[k]) and str(r[k]).strip():
                nev = str(r[k]).strip()
                break
        if not nev:
            continue

        ar_huf = 0
        for k in ["Eladási ár (Ft)", "Eladási ár", "Bruttó eladási ár", "Fix eladási ár", "ar_huf"]:
            if k in df.columns:
                v = _szam(r[k])
                if v > 0:
                    ar_huf = int(round(v))
                    break

        kat = str(r["Kategória"]).strip() if "Kategória" in df.columns and pd.notna(r["Kategória"]) else "Egyéb"

        netto_huf = int(round(ar_huf / 1.27)) if ar_huf > 0 else 0
        ar_lei_0 = round(netto_huf / ron_arfolyam, 2) if netto_huf > 0 else 0.0

        kinalat_lista.append({
            "nev": nev,
            "kategoria": kat,
            "ar_huf": ar_huf,
            "netto_huf": netto_huf,
            "ar_lei_0": ar_lei_0
        })

        ar_huf_fmt = f"{ar_huf:,}".replace(",", " ")
        netto_huf_fmt = f"{netto_huf:,}".replace(",", " ")

        sorok_hu.append(f"🌿 {nev}")
        sorok_hu.append(f"💰 {ar_huf_fmt} Ft / db")
        sorok_hu.append("")

        sorok_eu.append(f"🌿 {nev}")
        sorok_eu.append(f"💰 {ar_lei_0:.2f} LEI / pc ({netto_huf_fmt} HUF)")
        sorok_eu.append("")

    if rendeles_url:
        sorok_hu.append(f"🛒 *Rendelés leadása itt:* {rendeles_url}")
        sorok_eu.append(f"🛒 *Place your order here:* {rendeles_url}")

    vegso_szoveg = "\n".join(sorok_hu if mod.startswith("🇭🇺") else sorok_eu).strip()

    b1, b2 = st.columns(2)
    with b1:
        if st.button("🌐 Kínálat feltöltése a vevői rendelési linkre", use_container_width=True, type="primary"):
            token, _ = github_adatok()
            if not token:
                st.error("Nincs beállítva GitHub token a felhőmentéshez!")
            else:
                csomag = {
                    "frissitve": datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M"),
                    "ron_arfolyam": ron_arfolyam,
                    "tetelek": kinalat_lista
                }
                ok, uzenet = github_json_mentes("aktualis_kinalat.json", csomag, "Aktualis kinalat frissitese")
                if ok:
                    st.success(f"✅ Kínálat feltöltve ({len(kinalat_lista)} tétel)! A rendelési link már az új listát mutatja.")
                else:
                    st.error(f"Hiba a feltöltéskor: {uzenet}")

    with b2:
        rovid_indito = urllib.parse.quote(f"Friss kínálat: {rendeles_url}" if rendeles_url else "Friss kínálat")
        st.link_button("🟣 Viber megnyitása", f"viber://forward?text={rovid_indito}", use_container_width=True)

    st.caption("📋 A doboz jobb felső sarkában lévő másolás ikonnal egy kattintással kimásolhatod a teljes listát:")
    st.code(vegso_szoveg, language=None)
