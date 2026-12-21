import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import urllib.parse
import json
import urllib.request
import base64
from kategoria_seged import github_adatok

def _szam(val):
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).replace("Ft", "").replace("LEI", "").replace(" ", "").replace("\xa0", "").replace(",", ".").strip()
    try:
        return float(s)
    except Exception:
        return 0.0

def _kerekített_nyitasi_ido():
    most = datetime.now(ZoneInfo("Europe/Budapest"))
    cel = most + timedelta(hours=2, minutes=30)
    perc = cel.minute
    if perc < 15:
        uj_perc = 0
        plusz_ora = 0
    elif perc < 38:
        uj_perc = 30
        plusz_ora = 0
    elif perc < 53:
        uj_perc = 45
        plusz_ora = 0
    else:
        uj_perc = 0
        plusz_ora = 1
    vegso = cel.replace(minute=0, second=0, microsecond=0) + timedelta(hours=plusz_ora, minutes=uj_perc)
    return vegso.strftime("%H:%M")

def _github_fajl_olvas(fajlnev):
    token, repo = github_adatok()
    if not token or not repo:
        return {}
    url = f"https://api.github.com/repos/{repo}/contents/{fajlnev}"
    req = urllib.request.Request(url, headers={
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json"
    })
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            res = json.loads(resp.read().decode("utf-8"))
            tartalom = base64.b64decode(res["content"]).decode("utf-8")
            return json.loads(tartalom)
    except Exception:
        return {}

def _github_fajl_ment(fajlnev, adat_dict, uzenet):
    token, repo = github_adatok()
    if not token or not repo:
        return False, "Nincs beállítva GitHub token vagy repo."
    url = f"https://api.github.com/repos/{repo}/contents/{fajlnev}"
    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json",
        "Content-Type": "application/json"
    }
    sha = None
    try:
        req_get = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req_get, timeout=8) as resp:
            res = json.loads(resp.read().decode("utf-8"))
            sha = res.get("sha")
    except Exception:
        pass

    tartalom_b64 = base64.b64encode(json.dumps(adat_dict, ensure_ascii=False, indent=2).encode("utf-8")).decode("utf-8")
    payload = {"message": uzenet, "content": tartalom_b64}
    if sha:
        payload["sha"] = sha

    try:
        req_put = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="PUT")
        with urllib.request.urlopen(req_put, timeout=10) as resp:
            return True, "Sikeres mentés"
    except Exception as e:
        return False, str(e)

def _app_url_betolt():
    if "mentett_app_url" in st.session_state and st.session_state["mentett_app_url"]:
        return st.session_state["mentett_app_url"]
    try:
        if "APP_URL" in st.secrets and st.secrets["APP_URL"]:
            url = str(st.secrets["APP_URL"]).strip().rstrip("/")
            st.session_state["mentett_app_url"] = url
            return url
    except Exception:
        pass
    adat = _github_fajl_olvas("app_beallitasok.json")
    url = str(adat.get("app_url", "")).strip().rstrip("/")
    st.session_state["mentett_app_url"] = url
    return url

def megjelenit_viber_blokk(szerkesztett_df, nyitasi_ido=None, eur_arfolyam=None, ron_arfolyam=None):
    st.divider()
    st.subheader("📲 Viber Árlista & Rendelési Link Küldése")

    if ron_arfolyam is None:
        ron_arfolyam = float(st.session_state.get("ron_arfolyam", 78.0))
    if ron_arfolyam <= 0:
        ron_arfolyam = 78.0

    alap_url = _app_url_betolt()

    c1, c2 = st.columns([2, 1])
    with c1:
        nyelv_mod = st.radio(
            "Árlista nyelve és pénzneme:",
            ["🇭🇺 Magyar (Bruttó Ft)", "🇪🇺 / 🇷🇴 EU / Román (0% ÁFA - LEI & Ft)"],
            horizontal=True,
            key="viber_nyelv_radio"
        )
    with c2:
        nyitas_bekapcs = st.checkbox(
            "⏰ Nyitási időpont (+2,5 óra kerekítve) beillesztése",
            value=True,
            key="viber_nyitas_cb"
        )

    ido_str = nyitasi_ido if nyitasi_ido else _kerekített_nyitasi_ido()
    if nyitas_bekapcs:
        ido_str = st.text_input("Nyitási időpont (módosítható):", value=ido_str, key="viber_ido_input")

    # Tetelek kinyerese a szerkesztett tablazatbol
    tetelek_lista = []
    if szerkesztett_df is not None and not szerkesztett_df.empty:
        nev_oszlopok = ["Terméknév", "Megnevezés", "Név", "nev"]
        ar_oszlopok = ["Eladási ár (Ft)", "Bruttó eladási ár (Ft)", "eladasi_ar", "ar_huf", "Ár (Ft)"]
        kat_oszlopok = ["Kategória", "kategoria", "Típus"]

        nev_col = next((c for c in nev_oszlopok if c in szerkesztett_df.columns), None)
        ar_col = next((c for c in ar_oszlopok if c in szerkesztett_df.columns), None)
        kat_col = next((c for c in kat_oszlopok if c in szerkesztett_df.columns), None)

        if nev_col:
            for _, row in szerkesztett_df.iterrows():
                nev = str(row.get(nev_col, "")).strip()
                if not nev or nev.lower() in ("nan", "none", "tétel"):
                    continue
                ar_huf = int(round(_szam(row.get(ar_col, 0)))) if ar_col else 0
                if ar_huf <= 0:
                    for col in szerkesztett_df.columns:
                        if "elad" in col.lower() or "brut" in col.lower():
                            v = int(round(_szam(row.get(col, 0))))
                            if v > 0:
                                ar_huf = v
                                break
                kat = str(row.get(kat_col, "Egyéb")).strip() if kat_col else "Egyéb"
                if not kat or kat.lower() in ("nan", "none"):
                    kat = "Egyéb"

                ar_huf_0 = int(round(ar_huf / 1.27))
                ar_lei_0 = round(ar_huf_0 / ron_arfolyam, 2)

                tetelek_lista.append({
                    "nev": nev,
                    "kategoria": kat,
                    "ar_huf": ar_huf,
                    "ar_huf_0": ar_huf_0,
                    "ar_lei_0": ar_lei_0
                })

    # Rendelesi link kezelese
    rendeles_link = ""
    if alap_url:
        tiszta = alap_url.split("?")[0].rstrip("/")
        rendeles_link = f"{tiszta}/?rendeles=1"

    with st.expander("🔗 Saját alkalmazás webcímének beállítása (egyszeri mentés)", expanded=(not bool(alap_url))):
        uc1, uc2 = st.columns([3, 1])
        with uc1:
            uj_url = st.text_input(
                "Alkalmazásod webcíme (pl. https://te-appod.streamlit.app):",
                value=alap_url,
                key="viber_app_url_input"
            )
        with uc2:
            st.write("")
            st.write("")
            if st.button("💾 Link mentése", use_container_width=True, key="viber_save_url_btn"):
                tiszta_uj = uj_url.strip().split("?")[0].rstrip("/")
                st.session_state["mentett_app_url"] = tiszta_uj
                ok, msg = _github_fajl_ment("app_beallitasok.json", {"app_url": tiszta_uj}, "App URL mentese")
                if ok:
                    st.success("✅ Webcím elmentve a felhőbe!")
                    st.rerun()
                else:
                    st.warning(f"Munkamenetbe mentve (GitHub: {msg})")

        if uj_url.strip():
            tiszta = uj_url.strip().split("?")[0].rstrip("/")
            rendeles_link = f"{tiszta}/?rendeles=1"

    # Kinalat feltoltese a vevoi linkre
    if st.button("🌐 Kínálat feltöltése a vevői rendelési linkre", type="primary", use_container_width=True, key="viber_pub_btn"):
        if not tetelek_lista:
            st.warning("⚠️ Nincs feltölthető tétel a táblázatban.")
        else:
            csomag = {
                "frissitve": datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M"),
                "ron_arfolyam": ron_arfolyam,
                "tetelek": tetelek_lista
            }
            ok, msg = _github_fajl_ment("aktualis_kinalat.json", csomag, "Aktualis vevoi kinalat frissitese")
            if ok:
                st.success(f"✅ {len(tetelek_lista)} tétel feltöltve a rendelési linkre!")
            else:
                st.error(f"❌ Feltöltési hiba: {msg}")

    # Viber uzenet osszeallitasa (eredeti ketsoros formatum + pontos nyitasi szoveg)
    magyar_e = nyelv_mod.startswith("🇭🇺")
    sorok = []

    if magyar_e:
        if nyitas_bekapcs and ido_str:
            sorok.append(f"Sziasztok ma {ido_str} perckor leszünk nyitva.")
            sorok.append("")
        for t in tetelek_lista:
            ar_str = f"{t['ar_huf']:,}".replace(",", " ")
            sorok.append(f"🌿 {t['nev']}")
            sorok.append(f"💰 {ar_str} Ft / db")
            sorok.append("")
        if rendeles_link:
            sorok.append(f"🛒 Rendelés leadása itt: {rendeles_link}")
    else:
        if nyitas_bekapcs and ido_str:
            sorok.append(f"Hello, today we will be open at {ido_str}.")
            sorok.append("")
        for t in tetelek_lista:
            huf0_str = f"{t['ar_huf_0']:,}".replace(",", " ")
            lei_str = f"{t['ar_lei_0']:.2f}".replace(".", ",")
            sorok.append(f"🌿 {t['nev']}")
            sorok.append(f"💰 {lei_str} LEI / pc (0% VAT | {huf0_str} Ft)")
            sorok.append("")
        if rendeles_link:
            sorok.append(f"🛒 Place your order here: {rendeles_link}")

    vegso_szoveg = "\n".join(sorok).strip()

    st.markdown("**📋 Kimásolható Viber üzenet (kattints a jobb felső sarokban a másolás ikonra):**")
    st.code(vegso_szoveg, language=None)

    rovid_indito = urllib.parse.quote("Sziasztok!")
    st.link_button("🟣 Viber megnyitása", f"viber://forward?text={rovid_indito}", use_container_width=True)
