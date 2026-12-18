import streamlit as st
import json
import time
import re
import base64
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed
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
    alap_lista = ["gemini-3.5-flash", "gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
    try:
        req = urllib.request.Request(API_ALAP, headers={"User-Agent": "Mozilla/5.0", "x-goog-api-key": api_kulcs.strip()})
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        talalt = [
            m.get("name", "").replace("models/", "")
            for m in data.get("models", [])
            if "generateContent" in m.get("supportedGenerationMethods", [])
            and "flash" in m.get("name", "").lower()
            and "2.0" not in m.get("name", "")
            and "1.5" not in m.get("name", "")
            and "audio" not in m.get("name", "").lower()
            and "image" not in m.get("name", "").lower()
            and "tts" not in m.get("name", "").lower()
            and "live" not in m.get("name", "").lower()
        ]
        if talalt:
            return sorted(talalt, key=lambda x: (0 if ("flash" in x and "lite" not in x) else 1, len(x)))
    except Exception:
        pass
    return alap_lista

def _feldolgoz_egy_kepet(img_bytes, kulcs, modellek, prompt):
    parts = [
        {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(img_bytes).decode("utf-8")}},
        {"text": prompt}
    ]

    utolso_hiba = "Ismeretlen hiba"
    for modell in modellek:
        gen_config = {"responseMimeType": "application/json", "temperature": 0.0}
        if any(v in modell for v in ["2.5", "3.", "3.5", "3.8"]):
            gen_config["thinkingConfig"] = {"thinkingBudget": 1024}

        payload_bytes = json.dumps({"contents": [{"parts": parts}], "generationConfig": gen_config}).encode("utf-8")
        api_url = f"{API_ALAP}/{modell}:generateContent"

        try:
            req = urllib.request.Request(api_url, data=payload_bytes, headers={"Content-Type": "application/json", "x-goog-api-key": kulcs})
            with urllib.request.urlopen(req, timeout=30) as resp:
                res_json = json.loads(resp.read().decode("utf-8"))
                nyers = res_json["candidates"][0]["content"]["parts"][0]["text"]
                tiszta = re.sub(r"^```json\s*|\s*```$", "", nyers.strip())
                adat = json.loads(tiszta, strict=False)
                return adat if isinstance(adat, list) else [adat]
        except urllib.error.HTTPError as he:
            err_body = he.read().decode("utf-8", errors="ignore") if he else ""
            utolso_hiba = f"HTTP {he.code} ({modell}): {err_body[:150]}"
            continue
        except Exception as ex:
            utolso_hiba = f"{modell}: {str(ex)}"
            continue
    raise RuntimeError(utolso_hiba)

def ai_szamla_beolvasas(img_bytes_lista, api_kulcs):
    kulcs = api_kulcs.strip()
    modellek = elerheto_gemini_modellek(kulcs)
    prompt = """
    Elemezd ezt az EGY virág/növény számlát vagy kézzel írott jegyzetet!
    Nyerd ki belőle az ÖSSZES növény- vagy terméktételt sorról sorra, nagy pontossággal!
    Szigorú szabályok:
    1. MINDEN egyes sornak a SAJÁT, pontos egységárát olvasd ki a saját sorából! Soha ne másold át az egyik sor árát a másikra!
    2. Ha a számlán százalékos kedvezmény van feltüntetve (pl. 15% kedvezmény vagy /1,1), már a kedvezménnyel csökkentett egységárat add meg!
    3. Állapítsd meg a pénznemet: ha a számla euróban (EUR / €) van kiállítva, a "penznem" legyen "EUR", egyébként "HUF".
    4. Ha a számla nettó árakat tartalmaz (pl. magyar ÁFÁ-s számla vagy külföldi nettó számla), az afa_szorzo legyen 1.27, ha már bruttó végár vagy kézzel írott lista, akkor 1.0.
    5. A szállítási / fuvardíj / göngyöleg sorokat hagyd ki (ne vedd fel termékként).
    6. A vámtarifaszámokat (pl. 06,02, 06.02, 0602, 0603...) hagyd ki a terméknévből!
    7. Olvasd ki a számla sorszámát / azonosítóját is (ha szerepel a képen, pl. "2026/12345" vagy "SZ-00123", különben legyen üres "").
    Válaszolj KIZÁRÓLAG egy érvényes JSON tömbbel (lista), ilyen mezőkkel minden tételhez:
    [{"termeknev": "Növény pontos neve", "mennyiseg": 10, "egysegar": 1500.0, "penznem": "HUF", "afa_szorzo": 1.27, "szamlaszam": "2026/12345"}]
    """

    ossz_kep = len(img_bytes_lista)
    allapot_szoveg = st.empty()
    haladas_csik = st.progress(0)
    allapot_szoveg.info(f"⏳ Számlák feldolgozása: 0 / {ossz_kep} kép kész...")

    osszes_tetel = []
    kesz_kep = 0

    with ThreadPoolExecutor(max_workers=3) as executor:
        feladatok = {executor.submit(_feldolgoz_egy_kepet, img_b, kulcs, modellek, prompt): idx for idx, img_b in enumerate(img_bytes_lista)}
        for f in as_completed(feladatok):
            osszes_tetel.extend(f.result())
            kesz_kep += 1
            haladas_csik.progress(kesz_kep / ossz_kep)
            allapot_szoveg.info(f"⏳ Számlák feldolgozása: {kesz_kep} / {ossz_kep} kép kész ({len(osszes_tetel)} tétel eddig)...")

    haladas_csik.empty()
    allapot_szoveg.empty()

    return json.dumps(osszes_tetel, ensure_ascii=False)
