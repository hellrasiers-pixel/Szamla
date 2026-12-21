import urllib.parse
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import streamlit as st
import pandas as pd
from kategoria_seged import github_adatok, github_json_betoltes, github_json_mentes


def _kerekített_nyitasi_ido():
    most = datetime.now(ZoneInfo("Europe/Budapest"))
    cel = most + timedelta(hours=2, minutes=30)
    ora = cel.hour
    perc = cel.minute

    if perc < 15:
        kerek_perc = 0
    elif perc < 38:
        kerek_perc = 30
    elif perc < 53:
        kerek_perc = 45
    else:
        kerek_perc = 0
        ora = (ora + 1) % 24

    return f"{ora:02d}:{kerek_perc:02d}"


def _tiszta_alap_url(nyers_url):
    if not nyers_url:
        return ""
    u = str(nyers_url).strip()
    if "?" in u:
        u = u.split("?")[0]
    return u.rstrip("/")


def _app_url_betoltes():
    if "viber_app_url" in st.session_state and st.session_state["viber_app_url"]:
        return _tiszta_alap_url(st.session_state["viber_app_url"])

    try:
        if "APP_URL" in st.secrets and str(st.secrets["APP_URL"]).strip():
            url = _tiszta_alap_url(st.secrets["APP_URL"])
            st.session_state["viber_app_url"] = url
            return url
    except Exception:
        pass

    token, _ = github_adatok()
    if token:
        adat, _ = github_json_betoltes("app_beallitasok.json")
        if isinstance(adat, dict) and adat.get("app_url"):
            url = _tiszta_alap_url(adat["app_url"])
            st.session_state["viber_app_url"] = url
            return url

    return ""


def _app_url_mentes(uj_url):
    tiszta = _tiszta_alap_url(uj_url)
    st.session_state["viber_app_url"] = tiszta
    token, _ = github_adatok()
    if token and tiszta:
        github_json_mentes(
            "app_beallitasok.json",
            {"app_url": tiszta},
            "Alkalmazas alap URL mentese"
        )


def _szam_tisztit(ertek):
    if ertek is None or (isinstance(ertek, float) and pd.isna(ertek)):
        return 0.0
    if isinstance(ertek, (int, float)):
        return float(ertek)
    s = str(ertek).replace("Ft", "").replace("LEI", "").replace("RON", "")
    s = s.replace("\xa0", "").replace(" ", "").replace(",", ".").strip()
    try:
        return float(s)
    except ValueError:
        return 0.0


def _nev_es_ar_kinyeres(sor):
    nev = ""
    for k in ["Terméknév", "Termeknev", "Megnevezés", "Megnevezes", "Név", "Nev", "nev"]:
        if k in sor and pd.notna(sor[k]) and str(sor[k]).strip():
            jelolt = str(sor[k]).strip()
            if jelolt.lower() not in ("tétel", "tetel", "szállítás", "szallitas", "fuvar"):
                nev = jelolt
                break

    eladasi_ar = 0.0
    for k in ["Eladási ár (Ft)", "Eladasi ar (Ft)", "Eladási ár", "Eladasi ar", "ar_huf", "Bruttó eladási ár"]:
        if k in sor:
            v = _szam_tisztit(sor[k])
            if v > 0:
                eladasi_ar = v
                break

    kategoria = ""
    for k in ["Kategória", "Kategoria", "kategoria"]:
        if k in sor and pd.notna(sor[k]) and str(sor[k]).strip():
            kategoria = str(sor[k]).strip()
            break

    return nev, int(round(eladasi_ar)), kategoria


def megjelenit_viber_blokk(df_tetelek, nyitasi_ido=None, eur_arfolyam=None, ron_arfolyam=None):
    st.divider()
    st.subheader("🟣 Viber Árlista & Vevői Rendelési Link")

    if ron_arfolyam is None:
        ron_arfolyam = float(st.session_state.get("ron_arfolyam", 78.0))
    if ron_arfolyam <= 0:
        ron_arfolyam = 78.0

    mentett_url = _app_url_betoltes()

    with st.expander("⚙️ Beállítások & Rendelési link címe", expanded=(not bool(mentett_url))):
        uc1, uc2 = st.columns([3, 1])
        with uc1:
            uj_url_input = st.text_input(
                "Alkalmazásod pontos webcíme (pl. https://te-appod.streamlit.app):",
                value=mentett_url,
                key="viber_url_beallito_input",
                placeholder="https://sajat-neved.streamlit.app"
            )
        with uc2:
            st.write("")
            st.write("")
            if st.button("💾 Link mentése", use_container_width=True, key="viber_url_mentes_gomb"):
                _app_url_mentes(uj_url_input)
                st.success("✅ Webcím elmentve a felhőbe!")
                st.rerun()

    aktiv_alap_url = _tiszta_alap_url(uj_url_input if "uj_url_input" in locals() and uj_url_input else mentett_url)
    rendelesi_link = f"{aktiv_alap_url}/?rendeles=1" if aktiv_alap_url else ""

    c1, c2 = st.columns(2)
    with c1:
        lista_tipus = st.radio(
            "Árlista nyelve és pénzneme:",
            ["🇭🇺 Magyar (Bruttó Ft)", "🇪🇺 / 🇷🇴 EU / Román (0% ÁFA - LEI & Ft)"],
            horizontal=True,
            key="viber_lista_tipus"
        )
    with c2:
        nyitas_pipa = st.checkbox(
            "⏰ Nyitási időpont (+2,5 óra kerekítve) beillesztése",
            value=False,
            key="viber_nyitas_pipa"
        )
        megadott_ido = _kerekített_nyitasi_ido()
        if nyitas_pipa:
            megadott_ido = st.text_input(
                "Nyitási időpont:",
                value=megadott_ido,
                key="viber_nyitas_ido_mezo"
            )

    tiszta_tetelek = []
    if df_tetelek is not None and not df_tetelek.empty:
        for _, r in df_tetelek.iterrows():
            tipus_str = str(r.get("Típus", "")).strip().lower()
            if "szállít" in tipus_str or "fuvar" in tipus_str:
                continue
            nev, ar_huf, kat = _nev_es_ar_kinyeres(r)
            if not nev or ar_huf <= 0:
                continue
            netto_huf_0 = int(round(ar_huf / 1.27))
            ar_lei_0 = round(netto_huf_0 / ron_arfolyam, 2)
            tiszta_tetelek.append({
                "nev": nev,
                "kategoria": kat or "Egyéb",
                "ar_huf": ar_huf,
                "ar_huf_0": netto_huf_0,
                "ar_lei_0": ar_lei_0
            })

    magyar_mod = lista_tipus.startswith("🇭🇺")
    sorok = []

    if nyitas_pipa and megadott_ido.strip():
        if magyar_mod:
            sorok.append(f"Sziasztok ma {megadott_ido.strip()} perckor leszünk nyitva.")
        else:
            sorok.append(f"Hello! Today we open at {megadott_ido.strip()}.")
        sorok.append("")

    for t in tiszta_tetelek:
        sorok.append(f"🌿 {t['nev']}")
        if magyar_mod:
            ar_str = f"{t['ar_huf']:,}".replace(",", " ")
            sorok.append(f"💰 {ar_str} Ft / db")
        else:
            huf0_str = f"{t['ar_huf_0']:,}".replace(",", " ")
            sorok.append(f"💰 {t['ar_lei_0']:.2f} LEI ({huf0_str} Ft) / pc (0% VAT)")
        sorok.append("")

    if rendelesi_link:
        if magyar_mod:
            sorok.append(f"🛒 Rendelés leadása itt:\n{rendelesi_link}")
        else:
            sorok.append(f"🛒 Place your order here:\n{rendelesi_link}")

    vegso_szoveg = "\n".join(sorok).strip()

    if st.button("🌐 Kínálat feltöltése a vevői rendelési linkre", type="primary", use_container_width=True, key="kinalat_publikalas_gomb"):
        token, _ = github_adatok()
        if not token:
            st.error("❌ Nincs beállítva GitHub token a felhő mentéshez!")
        elif not tiszta_tetelek:
            st.warning("⚠️ Nincs feltölthető tétel a listában.")
        else:
            csomag = {
                "frissitve": datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M"),
                "ron_arfolyam": ron_arfolyam,
                "tetelek": tiszta_tetelek
            }
            github_json_mentes(
                "aktualis_kinalat.json",
                csomag,
                "Aktualis vevoi kinalat frissitese"
            )
            st.success(f"✅ {len(tiszta_tetelek)} db növény sikeresen feltöltve a rendelési linkre!")

    st.code(vegso_szoveg, language=None)

    bc1, bc2 = st.columns(2)
    with bc1:
        rovid_indito = urllib.parse.quote(rendelesi_link if rendelesi_link else "Árlista")
        st.link_button(
            "🟣 Viber megnyitása",
            f"viber://forward?text={rovid_indito}",
            use_container_width=True
        )
    with bc2:
        if rendelesi_link:
            st.link_button(
                "🔗 Rendelési oldal megnyitása",
                rendelesi_link,
                use_container_width=True
            )
