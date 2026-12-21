import streamlit as st
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import urllib.parse
import json
import base64
import urllib.request
from kategoria_seged import github_adatok

def _kinalat_github_mentes(fajlnev, adat_dict, uzenet):
    token, repo = github_adatok()
    if not token or not repo:
        return False, "Nincs beállítva GitHub token vagy repo a Secrets-ben."
    api_url = f"https://api.github.com/repos/{repo}/contents/{fajlnev}"
    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json",
        "User-Agent": "Streamlit-Virag-App"
    }
    sha = None
    try:
        req_get = urllib.request.Request(api_url, headers=headers, method="GET")
        with urllib.request.urlopen(req_get, timeout=10) as resp:
            res_data = json.loads(resp.read().decode("utf-8"))
            sha = res_data.get("sha")
    except Exception:
        pass

    tartalom = json.dumps(adat_dict, ensure_ascii=False, indent=2)
    b64_content = base64.b64encode(tartalom.encode("utf-8")).decode("utf-8")
    payload = {"message": uzenet, "content": b64_content}
    if sha:
        payload["sha"] = sha

    try:
        req_put = urllib.request.Request(
            api_url,
            data=json.dumps(payload).encode("utf-8"),
            headers={**headers, "Content-Type": "application/json"},
            method="PUT"
        )
        with urllib.request.urlopen(req_put, timeout=15) as resp:
            return True, "OK"
    except Exception as e:
        return False, str(e)

def _kinalat_github_betoltes(fajlnev):
    token, repo = github_adatok()
    if not token or not repo:
        return {}
    api_url = f"https://api.github.com/repos/{repo}/contents/{fajlnev}"
    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json",
        "User-Agent": "Streamlit-Virag-App"
    }
    try:
        req_get = urllib.request.Request(api_url, headers=headers, method="GET")
        with urllib.request.urlopen(req_get, timeout=10) as resp:
            res_data = json.loads(resp.read().decode("utf-8"))
            raw = base64.b64decode(res_data.get("content", "")).decode("utf-8")
            return json.loads(raw)
    except Exception:
        return {}

def _kerekített_nyitas_alap():
    most = datetime.now(ZoneInfo("Europe/Budapest"))
    perc = ((most.minute // 15) + 1) * 15
    if perc == 60:
        cel = (most + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
    else:
        cel = most.replace(minute=perc, second=0, microsecond=0)
    return cel.strftime("%H:%M")

def megjelenit_viber_blokk(df_kalk, nyitasi_ido=None, eur_arfolyam=None, ron_arfolyam=None):
    st.divider()
    st.subheader("📲 Viber Árlista & Vevői Rendelési Link")

    if eur_arfolyam is None:
        eur_arfolyam = float(st.session_state.get("eur_arfolyam", 385.0))
    if ron_arfolyam is None:
        ron_arfolyam = float(st.session_state.get("ron_arfolyam", 77.0))
    if nyitasi_ido is None:
        nyitasi_ido = st.session_state.get("viber_nyitasi_ido", _kerekített_nyitas_alap())

    # Mentett APP_URL betöltése Secrets-ből vagy felhőből
    if "mentett_app_url" not in st.session_state:
        alap_url = ""
        try:
            if "APP_URL" in st.secrets:
                alap_url = str(st.secrets["APP_URL"]).strip()
        except Exception:
            pass
        if not alap_url:
            regi_kinalat = _kinalat_github_betoltes("aktualis_kinalat.json")
            alap_url = str(regi_kinalat.get("app_url", "")).strip()
        st.session_state["mentett_app_url"] = alap_url

    vc1, vc2, vc3 = st.columns([1.2, 1.5, 1.3])
    with vc1:
        valasztott_nyitas = st.text_input("🕒 Nyitási időpont:", value=str(nyitasi_ido), key="viber_nyitas_input")
        st.session_state["viber_nyitasi_ido"] = valasztott_nyitas
    with vc2:
        nyelv_mod = st.radio(
            "🌍 Lista nyelve és pénzneme:",
            ["🇭🇺 Magyar (Bruttó HUF)", "🇪🇺 / 🇷🇴 EU / Román (0% VAT LEI & HUF)"],
            horizontal=False,
            key="viber_nyelv_radio"
        )
    with vc3:
        opcios_uzenet = st.checkbox(
            "⏳ 2,5 órás opciós figyelmeztetés",
            value=False,
            key="viber_opcios_chk"
        )

    # Alkalmazás link kezelése (egyszeri mentéssel)
    with st.expander("🔗 Rendelési oldal webcímének beállítása (egyszer kell elmenteni)", expanded=not bool(st.session_state["mentett_app_url"])):
        u_col1, u_col2 = st.columns([3, 1])
        with u_col1:
            beirt_url = st.text_input(
                "Alkalmazásod publikus webcíme:",
                value=st.session_state["mentett_app_url"],
                placeholder="https://te-appod.streamlit.app",
                key="app_url_beviteli_mezo"
            )
        with u_col2:
            st.write("")
            st.write("")
            if st.button("💾 Link mentése", use_container_width=True):
                tiszta_u = beirt_url.strip().split("?")[0].rstrip("/")
                st.session_state["mentett_app_url"] = tiszta_u
                regi = _kinalat_github_betoltes("aktualis_kinalat.json")
                regi["app_url"] = tiszta_u
                ok, err = _kinalat_github_mentes("aktualis_kinalat.json", regi, "APP_URL mentese")
                if ok:
                    st.toast("✅ Webcím elmentve a felhőbe!")
                else:
                    st.warning(f"Helyileg megjegyezve, felhő hiba: {err}")

    rendeles_link = ""
    if st.session_state["mentett_app_url"]:
        alap_tiszta = st.session_state["mentett_app_url"].split("?")[0].rstrip("/")
        rendeles_link = f"{alap_tiszta}/?rendeles=1"

    # Tételek feldolgozása
    kinalat_tetelek = []
    for _, sor in df_kalk.iterrows():
        nev = str(sor.get("Terméknév", "")).strip()
        if not nev or nev.lower() in ["nan", "none", "tétel", "tetel"]:
            continue
        kat = str(sor.get("Kategória", "Egyéb")).strip() or "Egyéb"

        ar_huf = 0
        for oszlop in ["Eladási ár (Ft)", "Fix eladási ár", "Bruttó eladási ár (Ft)", "Eladási ár"]:
            if oszlop in sor and sor[oszlop] is not None:
                try:
                    val_str = str(sor[oszlop]).replace("Ft", "").replace(" ", "").replace(" ", "").replace(",", ".").strip()
                    if val_str and val_str.lower() != "nan":
                        v = int(round(float(val_str)))
                        if v > 0:
                            ar_huf = v
                            break
                except Exception:
                    pass

        if ar_huf <= 0:
            continue

        netto_huf = ar_huf / 1.27
        ar_lei_0 = round(netto_huf / ron_arfolyam, 2) if ron_arfolyam > 0 else 0.0

        kinalat_tetelek.append({
            "nev": nev,
            "kategoria": kat,
            "ar_huf": ar_huf,
            "ar_lei_0": ar_lei_0
        })

    # Viber szöveg összeállítása pontosan az eredeti formátumban
    eu_mod = "EU / Román" in nyelv_mod
    sorok = []
    if not eu_mod:
        sorok.append(f"Sziasztok ma {valasztott_nyitas} perckor leszünk nyitva.")
        if opcios_uzenet:
            sorok.append(f"⏳ A kiküldött lista árai és készlete a nyitástól számított 2,5 óráig érvényesek!")
        sorok.append("")
        for t in kinalat_tetelek:
            ar_form = f"{t['ar_huf']:,}".replace(",", " ")
            sorok.append(f"🌿 {t['nev']}")
            sorok.append(f"💰 {ar_form} Ft / db")
            sorok.append("")
        if rendeles_link:
            sorok.append(f"🛒 Rendelés leadása itt: {rendeles_link}")
    else:
        sorok.append(f"Hello, today we will be open at {valasztott_nyitas}.")
        if opcios_uzenet:
            sorok.append(f"⏳ Prices and availability are valid for 2.5 hours from opening!")
        sorok.append("")
        for t in kinalat_tetelek:
            netto_huf_kerek = int(round(t["ar_huf"] / 1.27))
            netto_huf_form = f"{netto_huf_kerek:,}".replace(",", " ")
            sorok.append(f"🌿 {t['nev']}")
            sorok.append(f"💰 {t['ar_lei_0']:.2f} LEI ({netto_huf_form} Ft) / pc (0% VAT)")
            sorok.append("")
        if rendeles_link:
            sorok.append(f"🛒 Place your order here: {rendeles_link}")

    vegleges_szoveg = "\n".join(sorok).strip()

    if st.button("🌐 Kínálat feltöltése a vevői rendelési linkre", type="primary", use_container_width=True):
        if not kinalat_tetelek:
            st.warning("Nincs érvényes árazott tétel a listában.")
        else:
            publikus_csomag = {
                "frissitve": datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M"),
                "nyitas": valasztott_nyitas,
                "ron_arfolyam": ron_arfolyam,
                "app_url": st.session_state["mentett_app_url"],
                "tetelek": kinalat_tetelek
            }
            ok, uzenet = _kinalat_github_mentes("aktualis_kinalat.json", publikus_csomag, f"Kinalat frissites ({len(kinalat_tetelek)} tetel)")
            if ok:
                st.success(f"✅ {len(kinalat_tetelek)} tétel feltöltve a vevői rendelési linkre!")
            else:
                st.error(f"GitHub feltöltési hiba: {uzenet}")

    st.code(vegleges_szoveg, language=None)

    rovid_szoveg = urllib.parse.quote(vegleges_szoveg[:800])
    st.link_button("🟣 Viber megnyitása", f"viber://forward?text={rovid_szoveg}", use_container_width=True)
