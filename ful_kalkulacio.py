import streamlit as st
import pandas as pd
import io
import re
import json
import time
import base64
import urllib.request
import urllib.error
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from PIL import Image, ImageOps
from openpyxl import Workbook
from openpyxl.styles import PatternFill, Font

def kerekitett_nyitasi_ido():
    most = datetime.now(ZoneInfo("Europe/Budapest"))
    cel = most + timedelta(hours=2, minutes=30)
    percek = cel.hour * 60 + cel.minute
    kerekitett_percek = round(percek / 15) * 15
    ora = (kerekitett_percek // 60) % 24
    perc = kerekitett_percek % 60
    return f"{ora:02d}:{perc:02d}"

@st.cache_data(ttl=3600)
def elerheto_gemini_modellek(api_kulcs):
    alap_lista = ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash", "gemini-2.0-flash-lite", "gemini-1.5-flash"]
    try:
        url = "https://googleapis.com"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "x-goog-api-key": api_kulcs.strip()})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        talalt = [
            m.get("name", "").replace("models/", "")
            for m in data.get("models", [])
            if "generateContent" in m.get("supportedGenerationMethods", [])
            and "flash" in m.get("name", "").lower()
            and "audio" not in m.get("name", "").lower()
            and "image" not in m.get("name", "").lower()
        ]
        if talalt:
            return sorted(talalt, key=lambda x: (0 if "2.5-flash" in x else (1 if "2.0-flash" in x else 2), len(x)))
    except Exception:
        pass
    return alap_lista

def ai_szamla_beolvasas(img_bytes_lista, api_kulcs):
    kulcs = api_kulcs.strip()
    modellek = elerheto_gemini_modellek(kulcs)
    prompt = """
    Elemezd a csatolt virág/növény számlákat vagy kézzel írott jegyzeteket (lehet több kép is)!
    Nyerd ki belőlük az ÖSSZES növény- vagy terméktételt az összes képről egyetlen listába.
    Szabályok:
    1. Ha a számlán százalékos kedvezmény van feltüntetve (pl. 15% kedvezmény vagy /1,1), már a kedvezménnyel csökkentett egységárat add meg!
    2. Ha a számla nettó árakat tartalmaz (pl. magyar ÁFÁ-s számla), az afa_szorzo legyen 1.27, ha már bruttó végár vagy kézzel írott lista, akkor 1.0.
    3. A szállítási / fuvardíj sorokat hagyd ki (vagy ne termékként vedd fel).
    Válaszolj KIZÁRÓLAG egy érvényes JSON tömbbel (lista), ilyen mezőkkel minden tételhez:
    [{"termeknev": "Növény pontos neve", "mennyiseg": 10, "egysegar_ft": 1500.0, "afa_szorzo": 1.27}]
    """
    parts = [{"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(b).decode("utf-8")}} for b in img_bytes_lista]
    parts.append({"text": prompt})
    payload_bytes = json.dumps({"contents": [{"parts": parts}], "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1}}).encode("utf-8")

    utolso_hiba = "Ismeretlen hiba"
    for modell in modellek:
        api_url = f"https://googleapis.com{modell}:generateContent"
        for _ in range(2):
            try:
                req = urllib.request.Request(api_url, data=payload_bytes, headers={"Content-Type": "application/json", "x-goog-api-key": kulcs})
                with urllib.request.urlopen(req, timeout=60) as resp:
                    res_json = json.loads(resp.read().decode("utf-8"))
                    return res_json["candidates"][0]["content"]["parts"][0]["text"]
            except urllib.error.HTTPError as he:
                err_body = he.read().decode("utf-8", errors="ignore") if he else ""
                utolso_hiba = f"HTTP {he.code} ({modell}): {err_body[:250]}"
                if he.code == 429:
                    time.sleep(3)
                    continue
                break
            except Exception as ex:
                utolso_hiba = f"{modell}: {str(ex)}"
                time.sleep(1)
    raise RuntimeError(utolso_hiba)

def megjelenit_kalkulacio(api_key, eur_arfolyam, kategoria_felismeres, szamra_konvertal):
    col_head1, col_head2 = st.columns([3, 1])
    with col_head1:
        st.subheader("1️⃣ Számlák és fájlok betöltése")
    with col_head2:
        if st.button("🗑️ Új lista indítása", use_container_width=True):
            st.session_state["tetelek"] = []
            st.session_state["feldolgozott_fajlok"] = set()
            st.session_state["transport_eur_osszeg"] = 0.0
            st.session_state["szkt_ft"] = 84000
            st.session_state["banki_dij_ft"] = 0
            st.session_state["foto_uploader_key"] += 1
            st.rerun()

    tab_xls, tab_foto = st.tabs(["📁 Excel beolvasás (Külföldi / Mentett)", "📸 Számlafotó / Jegyzet beolvasása (AI)"])

    with tab_xls:
        xls_fajlok = st.file_uploader("Válassz ki 1 vagy több Excel fájlt (külföldi vagy korábban mentett):", type=["xls", "xlsx"], accept_multiple_files=True, key="xls_uploader")
        if xls_fajlok:
            uj_beolvasva = False
            for f in xls_fajlok:
                fajl_id = f"xls_{f.name}_{f.size}"
                if fajl_id in st.session_state["feldolgozott_fajlok"]:
                    continue
                try:
                    xl_check = pd.ExcelFile(f)
                    if "Kalkulacio" in xl_check.sheet_names:
                        df_mentett = xl_check.parse("Kalkulacio")
                        for _, row in df_mentett.iterrows():
                            nev = str(row.get("Terméknév", "")).strip()
                            if not nev or nev.lower() == "nan":
                                continue
                            box = int(round(szamra_konvertal(row.get("Box", 1)))) or 1
                            db_box = int(round(szamra_konvertal(row.get("Db/Box", 1)))) or 1
                            alapar = szamra_konvertal(row.get("Alapár", 0))
                            suly = szamra_konvertal(row.get("Súlyozás", 0))
                            hossz = szamra_konvertal(row.get("Hossz", 0))
                            cserep = str(row.get("Cserép", "")).strip() if pd.notna(row.get("Cserép")) else ""
                            kat = str(row.get("Kategória", "")).strip() if pd.notna(row.get("Kategória")) and str(row.get("Kategória")).strip() else kategoria_felismeres(nev)
                            mentett_eladasi = int(round(szamra_konvertal(row.get("Eladási ár (+30%)", 0))))
                            eur_sz = eur_arfolyam if 0 < alapar < 100 else 1.0

                            st.session_state["tetelek"].append({
                                "Terméknév": nev, "Kategória": kat, "Egység (Box)": box, "Db / Egység": db_box,
                                "Összes db": box * db_box, "Cserép": cserep, "Hossz": hossz, "Alapár": alapar,
                                "EUR szorzó": eur_sz, "ÁFA szorzó": 1.27, "Súlyozás": suly,
                                "Haszon szorzó": 1.30, "Fix eladási ár": mentett_eladasi
                            })

                        szkt_sorok = df_mentett[df_mentett["Box"].astype(str).str.strip() == "SZKT"]
                        if not szkt_sorok.empty:
                            mentett_szkt = int(round(szamra_konvertal(szkt_sorok.iloc[0].get("Összes db", 0))))
                            if mentett_szkt > 0:
                                st.session_state["szkt_ft"] = mentett_szkt

                        st.session_state["feldolgozott_fajlok"].add(fajl_id)
                        uj_beolvasva = True
                        continue

                    df_raw = pd.read_excel(f, sheet_name=0, header=None)
                    fejlec, fejlec_idx = [], 0
                    for r_idx in range(min(5, len(df_raw))):
                        sor_szoveg = [str(c).strip() for c in df_raw.iloc[r_idx]]
                        if any(k in sor_szoveg for k in ["Product Name", "Price Value", "length"]):
                            fejlec, fejlec_idx = sor_szoveg, r_idx
                            break
                    if not fejlec:
                        fejlec = [str(c).strip() for c in df_raw.iloc[0]]

                    def get_idx(kulcsok):
                        for i, h in enumerate(fejlec):
                            if any(k.lower() in h.lower() for k in kulcsok):
                                return i
                        return None

                    idx_num, idx_pieces = get_idx(["NumberOfUnits"]), get_idx(["PiecesPerUnit"])
                    idx_name, idx_pot = get_idx(["Product Name"]), get_idx(["Potsize"])
                    idx_len, idx_price = get_idx(["length", "hossz"]), get_idx(["Price Value", "price"])

                    for i in range(fejlec_idx + 1, len(df_raw)):
                        if idx_name is None or pd.isna(df_raw.iloc[i, idx_name]):
                            continue
                        nev = str(df_raw.iloc[i, idx_name]).strip()
                        if not nev or nev.lower() == "nan":
                            continue
                        num = szamra_konvertal(df_raw.iloc[i, idx_num]) if idx_num is not None else 1
                        pieces = szamra_konvertal(df_raw.iloc[i, idx_pieces]) if idx_pieces is not None else 1
                        num = num or 1
                        pieces = pieces or 1
                        osszes_db = int(round(num * pieces))
                        price = szamra_konvertal(df_raw.iloc[i, idx_price]) if idx_price is not None else 0.0
                        pot = str(df_raw.iloc[i, idx_pot]).strip() if idx_pot is not None and pd.notna(df_raw.iloc[i, idx_pot]) else ""
                        length = szamra_konvertal(df_raw.iloc[i, idx_len]) if idx_len is not None else 0

                        if "transport" in nev.lower():
                            st.session_state["transport_eur_osszeg"] += osszes_db * price
                            continue

