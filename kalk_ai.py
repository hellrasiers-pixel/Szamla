import streamlit as st
import json
import time
import base64
import urllib.request
import urllib.error
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

API_ALAP = "".join(["https://", "generativelanguage", ".", "googleapis", ".", "com", "/v1beta/models"])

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
        req = urllib.request.Request(API_ALAP, headers={"User-Agent": "Mozilla/5.0", "x-goog-api-key": api_kulcs.strip()})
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
    2. Állapítsd meg a pénznemet: ha a számla euróban (EUR / €) van kiállítva, a "penznem" legyen "EUR", egyébként "HUF".
    3. Ha a számla nettó árakat tartalmaz (pl. magyar ÁFÁ-s számla vagy külföldi nettó számla), az afa_szorzo legyen 1.27, ha már bruttó végár vagy kézzel írott lista, akkor 1.0.
    4. A szállítási / fuvardíj sorokat hagyd ki (vagy ne termékként vedd fel).
    5. A vámtarifaszámokat (pl. 06,02, 06.02, 0602, 0603...) hagyd ki a terméknévből!
    6. Olvasd ki a számla sorszámát / azonosítóját is (ha szerepel a képen, pl. "2026/12345" vagy "SZ-00123", különben legyen üres "").
    Válaszolj KIZÁRÓLAG egy érvényes JSON tömbbel (lista), ilyen mezőkkel minden tételhez:
    [{"termeknev": "Növény pontos neve", "mennyiseg": 10, "egysegar": 1500.0, "penznem": "HUF", "afa_szorzo": 1.27, "szamlaszam": "2026/12345"}]
    """

    """

    parts = [{"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(b).decode("utf-8")}} for b in img_bytes_lista]
    parts.append({"text": prompt})
    payload_bytes = json.dumps({"contents": [{"parts": parts}], "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1}}).encode("utf-8")

    utolso_hiba = "Ismeretlen hiba"
    for modell in modellek:
        api_url = f"{API_ALAP}/{modell}:generateContent"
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
