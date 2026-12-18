import re
import json
import base64
import urllib.request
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

@st.cache_data
def elokeszit_alap_szotar(alap_szotar):
    norm = dict()
    for k, v in alap_szotar.items():
        nk = szoveg_normalizalas(k)
        if nk:
            norm[nk] = v
    return norm

def github_adatok():
    if hasattr(st, "secrets"):
        token = st.secrets.get("GITHUB_TOKEN", "").strip()
        repo = st.secrets.get("GITHUB_REPO", "").strip()
        if token and repo:
            return token, repo
    return None, None

def github_json_betoltes(fajlnev):
    token, repo = github_adatok()
    if not token or not repo:
        return dict(), None
    p = chr(47)
    host = "api" + "." + "github" + "." + "com"
    url = f"https:{p}{p}{host}{p}repos{p}{repo}{p}contents{p}{fajlnev}"
    try:
        req = urllib.request.Request(url, headers={
            "Authorization": f"token {token}",
            "Accept": "application/vnd.github.v3+json",
            "User-Agent": "StreamlitApp"
        })
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            sha = data.get("sha")
            tartalom = base64.b64decode(data["content"]).decode("utf-8")
            betoltott = json.loads(tartalom)
            return (betoltott if isinstance(betoltott, dict) else dict()), sha
    except Exception:
        return dict(), None

def github_json_mentes(fajlnev, adat_dict, uzenet="Adatok mentese"):
    token, repo = github_adatok()
    if not token or not repo:
        return False
    p = chr(47)
    host = "api" + "." + "github" + "." + "com"
    url = f"https:{p}{p}{host}{p}repos{p}{repo}{p}contents{p}{fajlnev}"
    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json",
        "Content-Type": "application/json",
        "User-Agent": "StreamlitApp"
    }
    sha_kulcs = f"gh_sha_{fajlnev}"
    sha = st.session_state.get(sha_kulcs)
    if not sha:
        try:
            req_get = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req_get, timeout=8) as resp:
                sha = json.loads(resp.read().decode("utf-8")).get("sha")
        except Exception:
            sha = None

    uj_tartalom = json.dumps(adat_dict, ensure_ascii=False, indent=2).encode("utf-8")
    payload = {
        "message": uzenet,
        "content": base64.b64encode(uj_tartalom).decode("utf-8")
    }
    if sha:
        payload["sha"] = sha

    try:
        req_put = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="PUT")
        with urllib.request.urlopen(req_put, timeout=10) as resp:
            res = json.loads(resp.read().decode("utf-8"))
            st.session_state[sha_kulcs] = res.get("content", {}).get("sha")
        return True
    except Exception as e:
        st.toast(f"⚠️ GitHub mentési hiba ({fajlnev}): {e}")
        return False

def github_szotar_betoltes():
    adat, sha = github_json_betoltes("sajat_szotar.json")
    if sha:
        st.session_state["gh_sha_sajat_szotar.json"] = sha
    return adat

def github_szotar_mentes(szotar_dict):
    return github_json_mentes("sajat_szotar.json", szotar_dict, "Sajat kategoria szotar frissitese")
    
def github_pipalt_betoltes():
    adat, sha = github_json_betoltes("pipalt_szamlak.json")
    if sha:
        st.session_state["gh_sha_pipalt_szamlak.json"] = sha
    return adat

def github_pipalt_mentes(pipalt_dict):
    return github_json_mentes("pipalt_szamlak.json", pipalt_dict, "Pipalt szamlak frissitese")

def biztosit_szotar_betoltve():
    if "egyeni_szotar" not in st.session_state:
        st.session_state["egyeni_szotar"] = dict()
    if not st.session_state.get("github_szotar_betoltve", False):
        token, _ = github_adatok()
        if token:
            adat = github_szotar_betoltes()
            if adat:
                st.session_state["egyeni_szotar"].update(adat)
        st.session_state["github_szotar_betoltve"] = True

def okos_kategoria_felismeres(nev, alap_szotar):
    biztosit_szotar_betoltve()
    if not nev or pd.isna(nev):
        return "Ismeretlen"
    eredeti = str(nev).strip()
    tiszta_nev = szoveg_normalizalas(eredeti)
    if not tiszta_nev:
        return eredeti

    szavak = tiszta_nev.split()
    szavak_halmaz = set(szavak)
    norm_szotar = elokeszit_alap_szotar(alap_szotar)
    egyeni_szotar = st.session_state.get("egyeni_szotar", dict())

    for kulcs, kat in egyeni_szotar.items():
        norm_k = szoveg_normalizalas(kulcs)
        if not norm_k:
            continue
        if norm_k in szavak_halmaz or (len(norm_k) >= 4 and norm_k in tiszta_nev):
            return kat

    for szo in szavak:
        if szo in norm_szotar:
            return norm_szotar[szo]

    for kulcsszo, kategoria in norm_szotar.items():
        if len(kulcsszo) >= 4 and kulcsszo in tiszta_nev:
            return kategoria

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
        github_szotar_mentes(st.session_state["egyeni_szotar"])
    st.session_state["szotar_up_key"] = st.session_state.get("szotar_up_key", 0) + 1

def szotar_oldalsav_ui():
    biztosit_szotar_betoltve()
    if "szotar_up_key" not in st.session_state:
        st.session_state["szotar_up_key"] = 0

    st.divider()
    st.subheader("📚 Saját Kategória Szótár")
    token, _ = github_adatok()
    if token:
        st.success("☁️ Felhő szinkron aktív (GitHub)")
        if st.button("🔄 Szótár frissítése felhőből", use_container_width=True):
            st.session_state["github_szotar_betoltve"] = False
            st.rerun()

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

    with st.expander("💾 Kézi mentés / visszatöltés (.json)"):
        szotar_fajl = st.file_uploader(
            "Mentett szótár visszatöltése:",
            type=["json"],
            key=f"szotar_up_{st.session_state['szotar_up_key']}"
        )
        if szotar_fajl:
            try:
                betoltott = json.loads(szotar_fajl.getvalue().decode("utf-8"))
                if isinstance(betoltott, dict):
                    st.session_state["egyeni_szotar"].update(betoltott)
                    github_szotar_mentes(st.session_state["egyeni_szotar"])
                    st.session_state["szotar_up_key"] += 1
                    st.rerun()
            except Exception as e:
                st.error(f"Hibás szótárfájl: {e}")

        if st.session_state["egyeni_szotar"]:
            st.download_button(
                "📥 Letöltés fájlként (.json)",
                data=json.dumps(st.session_state["egyeni_szotar"], ensure_ascii=False, indent=2).encode("utf-8"),
                file_name="sajat_kategoria_szotar.json",
                mime="application/json",
                use_container_width=True
            )

def manualis_parosito_ui(alap_szotar, df_b, df_e, mentes_callback=None):
    biztosit_szotar_betoltve()
    ismert_kats = sorted(list(set(alap_szotar.values())))
    ossz_kat = set(
        list(df_b["Kategória"] if df_b is not None else list()) +
        list(df_e["Kategória"] if df_e is not None else list())
    )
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
                cel_opciok = ["➕ Új kategória létrehozása..."] + sorted(
                    list(set(ismert_kats) | set(st.session_state["egyeni_szotar"].values()))
                )
                valasztott_kat = st.selectbox("Melyik kategóriába tartozik?", cel_opciok, key="par_kat")
                if valasztott_kat == "➕ Új kategória létrehozása...":
                    cel_kategoria = st.text_input(
                        "Új kategória neve:",
                        value=valasztott_tetel,
                        key=f"par_uj_kat_{valasztott_tetel}"
                    ).strip()
                else:
                    cel_kategoria = valasztott_kat
            with pc3:
                st.write("")
                st.write("")
                if st.button("➕ Párosítás", use_container_width=True) and cel_kategoria:
                    kulcs = szoveg_normalizalas(valasztott_tetel) or valasztott_tetel.lower()
                    st.session_state["egyeni_szotar"][kulcs] = cel_kategoria
                    github_szotar_mentes(st.session_state["egyeni_szotar"])

                    if df_b is not None:
                        df_b["Kategória"] = df_b["Kategória"].replace(valasztott_tetel, cel_kategoria)
                        st.session_state["keszlet_beszerzes_df"] = (
                            df_b.groupby("Kategória", as_index=False)["Beszerzett_db"].sum()
                        )
                    if df_e is not None:
                        df_e["Kategória"] = df_e["Kategória"].replace(valasztott_tetel, cel_kategoria)
                        st.session_state["keszlet_eladas_df"] = (
                            df_e.groupby("Kategória", as_index=False)["Eladott_db"].sum()
                        )

                    if mentes_callback:
                        mentes_callback()
                    st.toast(f"✅ Párosítva: {valasztott_tetel} ➔ {cel_kategoria}")
                    st.rerun()

