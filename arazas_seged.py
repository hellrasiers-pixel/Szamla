import json
import streamlit as st
from datetime import datetime
from zoneinfo import ZoneInfo
from kategoria_seged import szoveg_normalizalas, github_adatok, github_json_betoltes, github_json_mentes

ARAZAS_FAJL = "arazas_memoria.json"

def kerekit_ar(ertek, lepes=50):
    val = float(ertek or 0)
    if val <= 0:
        return 0
    lepes_int = int(lepes or 0)
    if lepes_int <= 1:
        return int(round(val))
    return int(round(val / lepes_int) * lepes_int)

def biztosit_arazas_memoria():
    if "arazas_memoria" not in st.session_state:
        st.session_state["arazas_memoria"] = {"termekek": {}, "kategoriak": {}}
    if not st.session_state.get("github_arazas_betoltve", False):
        token, _ = github_adatok()
        if token:
            adat, sha = github_json_betoltes(ARAZAS_FAJL)
            if sha:
                st.session_state[f"gh_sha_{ARAZAS_FAJL}"] = sha
            if isinstance(adat, dict):
                st.session_state["arazas_memoria"]["termekek"].update(adat.get("termekek", {}))
                st.session_state["arazas_memoria"]["kategoriak"].update(adat.get("kategoriak", {}))
        st.session_state["github_arazas_betoltve"] = True

def mentes_arazas_memoria():
    biztosit_arazas_memoria()
    adat = {
        "termekek": st.session_state["arazas_memoria"].get("termekek", {}),
        "kategoriak": st.session_state["arazas_memoria"].get("kategoriak", {}),
        "frissitve": datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M")
    }
    return github_json_mentes(ARAZAS_FAJL, adat, "Okos arazasi memoria frissitese")

def ajanlott_szorzo(termeknev, kategoria, alap_szorzo=1.30):
    biztosit_arazas_memoria()
    mem = st.session_state["arazas_memoria"]
    norm_nev = szoveg_normalizalas(termeknev)
    if norm_nev and norm_nev in mem.get("termekek", {}):
        sz = float(mem["termekek"][norm_nev])
        if 1.01 <= sz <= 5.0:
            return round(sz, 3)

    kat_tiszta = str(kategoria or "").strip()
    if kat_tiszta and kat_tiszta in mem.get("kategoriak", {}):
        sz = float(mem["kategoriak"][kat_tiszta])
        if 1.01 <= sz <= 5.0:
            return round(sz, 3)

    return alap_szorzo

def tanul_tablazatbol(df, csak_ujak=False):
    biztosit_arazas_memoria()
    if df is None or df.empty:
        return 0
    termekek = st.session_state["arazas_memoria"].setdefault("termekek", {})
    kategoriak = st.session_state["arazas_memoria"].setdefault("kategoriak", {})
    kat_gyujto = {}
    tanult_db = 0

    for _, row in df.iterrows():
        if csak_ujak and bool(row.get("Mar_kiszamolt", False)):
            continue
        nev = str(row.get("Terméknév", "")).strip()
        kat = str(row.get("Kategória", "")).strip()
        beker = float(row.get("Bekerülési ár (Ft)", 0) or 0)
        elad = float(row.get("Eladási ár (Ft)", 0) or 0)
        haszon_sz = float(row.get("Haszon szorzó", 1.30) or 1.30)

        if beker > 0 and elad > 0:
            tenyleges_szorzo = round(elad / beker, 3)
        else:
            tenyleges_szorzo = round(haszon_sz, 3)

        if not (1.02 <= tenyleges_szorzo <= 5.0):
            continue

        norm_nev = szoveg_normalizalas(nev)
        if norm_nev:
            if norm_nev in termekek:
                termekek[norm_nev] = round((float(termekek[norm_nev]) + tenyleges_szorzo) / 2.0, 3)
            else:
                termekek[norm_nev] = tenyleges_szorzo
            tanult_db += 1

        if kat and kat != "Ismeretlen":
            kat_gyujto.setdefault(kat, []).append(tenyleges_szorzo)

    for kat, szorzok in kat_gyujto.items():
        atlag = round(sum(szorzok) / len(szorzok), 3)
        if kat in kategoriak:
            kategoriak[kat] = round((float(kategoriak[kat]) + atlag) / 2.0, 3)
        else:
            kategoriak[kat] = atlag

    if tanult_db > 0:
        mentes_arazas_memoria()
    return tanult_db

def tanul_korabbi_excelbol(xl_fajl, kategoria_felismeres, szamra_konvertal):
    import pandas as pd
    biztosit_arazas_memoria()
    xl = pd.ExcelFile(xl_fajl)
    lap = "Kalkulacio" if "Kalkulacio" in xl.sheet_names else xl.sheet_names[0]
    df = xl.parse(lap)
    sorok = []
    for _, r in df.iterrows():
        nev = str(r.get("Terméknév", r.get("Product Name", ""))).strip()
        if not nev or nev.lower() == "nan" or "összesen" in nev.lower():
            continue
        if str(r.get("Box", "")).strip().upper() == "SZKT" or str(r.get("NumberOfUnits", "")).strip().upper() == "SZKT":
            continue
        beker = szamra_konvertal(r.get("Bekerülési ár", r.get("Bekerülési ár (Ft)", r.get("Száll Ár", 0))))
        elad = szamra_konvertal(r.get("Eladási ár (+30%)", r.get("Eladási ár (Ft)", r.get("Elad Ár", 0))))
        kat = str(r.get("Kategória", "")).strip() if pd.notna(r.get("Kategória")) and str(r.get("Kategória")).strip() else kategoria_felismeres(nev)
        if beker > 0 and elad > 0:
            sorok.append({
                "Terméknév": nev,
                "Kategória": kat,
                "Bekerülési ár (Ft)": beker,
                "Eladási ár (Ft)": elad,
                "Haszon szorzó": round(elad / beker, 3)
            })
    if not sorok:
        return 0
    return tanul_tablazatbol(pd.DataFrame(sorok), csak_ujak=False)
