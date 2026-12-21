import streamlit as st
import json
import time
import re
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
    alap_lista = ["gemini-2.5-flash", "gemini-2.5-flash-lite"]
    try:
        req = urllib.request.Request(API_ALAP, headers={"User-Agent": "Mozilla/5.0", "x-goog-api-key": api_kulcs.strip()})
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        talalt = [
            m.get("name", "").replace("models/", "")
            for m in data.get("models", [])
            if "generateContent" in m.get("supportedGenerationMethods", [])
            and "flash" in m.get("name", "").lower()
            and "audio" not in m.get("name", "").lower()
            and "image" not in m.get("name", "").lower()
            and "tts" not in m.get("name", "").lower()
            and "1.5" not in m.get("name", "")
            and "2.0" not in m.get("name", "")
        ]
        if talalt:
            return sorted(talalt, key=lambda x: (1 if "lite" in x else 0, len(x)))
    except Exception:
        pass
    return alap_lista

def _feldolgoz_egy_kep(kep_bytes, kulcs, modellek, prompt):
    parts = [
        {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(kep_bytes).decode("utf-8")}},
        {"text": prompt}
    ]
    utolso_hiba = "Ismeretlen hiba"
    for modell in modellek:
        gen_config = {"responseMimeType": "application/json", "temperature": 0.1}
        if "2.5" in modell or "3." in modell:
            gen_config["thinkingConfig"] = {"thinkingBudget": 512}

        payload_bytes = json.dumps({"contents": [{"parts": parts}], "generationConfig": gen_config}).encode("utf-8")
        api_url = f"{API_ALAP}/{modell}:generateContent"

        try:
            req = urllib.request.Request(api_url, data=payload_bytes, headers={"Content-Type": "application/json", "x-goog-api-key": kulcs})
            with urllib.request.urlopen(req, timeout=25) as resp:
                res_json = json.loads(resp.read().decode("utf-8"))
                nyers = res_json["candidates"][0]["content"]["parts"][0]["text"]
                tiszta = re.sub(r"^```json\s*|\s*```$", "", nyers.strip())
                adat = json.loads(tiszta, strict=False)
                return adat if isinstance(adat, list) else [adat]
        except urllib.error.HTTPError as he:
            err_body = he.read().decode("utf-8", errors="ignore") if he else ""
            utolso_hiba = f"HTTP {he.code} ({modell}): {err_body[:120]}"
            continue
        except Exception as ex:
            utolso_hiba = f"{modell}: {str(ex)}"
            continue
    raise RuntimeError(utolso_hiba)

def ai_szamla_beolvasas(img_bytes_lista, api_kulcs):
    kulcs = api_kulcs.strip()
    modellek = elerheto_gemini_modellek(kulcs)
    prompt = """
    Elemezd a csatolt virág/növény számlát vagy kézzel írott jegyzetet!
    Nyerd ki belőle az ÖSSZES növény- vagy terméktételt egyetlen JSON tömbbe.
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

    osszes = len(img_bytes_lista)
    osszes_tetel = []
    haladas_sav = st.progress(0, text=f"⏳ Indítás... (0 / {osszes} kép kész)")

    for idx, kep_b in enumerate(img_bytes_lista, start=1):
        haladas_sav.progress((idx - 1) / osszes, text=f"🔍 {idx} / {osszes}. kép elemzése folyamatban...")
        tetelek = _feldolgoz_egy_kep(kep_b, kulcs, modellek, prompt)
        osszes_tetel.extend(tetelek)
        haladas_sav.progress(idx / osszes, text=f"✅ {idx} / {osszes} kép kész ({len(osszes_tetel)} tétel eddig)")

    haladas_sav.empty()
    return json.dumps(osszes_tetel, ensure_ascii=False)
