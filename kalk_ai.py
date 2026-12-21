import streamlit as st
import json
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

def _feldolgoz_egy_kep(kep_bytes, kulcs, modellek, prompt):
    parts = [
        {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(kep_bytes).decode("utf-8")}},
        {"text": prompt}
    ]
    utolso_hiba = "Ismeretlen hiba"
    for modell in modellek:
        gen_config = {"responseMimeType": "application/json", "temperature": 0.0}
        if "3.8" in modell or "4-" in modell:
            gen_config["thinkingConfig"] = {"thinkingBudget": 1024}
        elif "3.5" in modell:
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
            utolso_hiba = f"HTTP {he.code} ({modell}): {err_body[:150]}"
            continue
        except Exception as ex:
            utolso_hiba = f"{modell}: {str(ex)}"
            continue
    raise RuntimeError(utolso_hiba)

def ai_szamla_beolvasas(img_bytes_lista, api_kulcs):
    kulcs = api_kulcs.strip()
    modellek = ["gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-4-hydrogen"]
    prompt = """
    Olvasd le SZÓRÓL SZÓRA és SZÁMRÓL SZÁMRA a csatolt virág/növény számlán vagy kézzel írott listán szereplő tételeket!
    Szigorúan tilos bármilyen tételt kitalálni, helyettesíteni vagy tippelni – kizárólag azt írd le, ami ténylegesen olvasható a képen!

    Szabályok:
    1. A "termeknev" mezőbe pontosan a számlán szereplő növény/áru nevét írd (a vámtarifaszámokat, pl. 06,02, 06.02, 0602, 0603 hagyd ki).
    2. A "mennyiseg" legyen a darabszám (egész szám).
    3. Az "egysegar" legyen 1 darab egységára! Ha a számlán százalékos kedvezmény van feltüntetve (pl. 15% kedvezmény vagy /1,1), már a kedvezménnyel csökkentett 1 darabra jutó egységárat add meg (ne a sor végösszegét!).
    4. Pénznem ("penznem"): ha a számlán EUR vagy € szerepel, legyen "EUR", egyébként "HUF".
    5. ÁFA szorzó ("afa_szorzo"): ha a számla nettó egységárakat tartalmaz (pl. magyar 27%-os ÁFÁ-s számla vagy külföldi nettó számla), legyen 1.27; ha bruttó végáras vagy kézzel írott jegyzet, legyen 1.0.
    6. A szállítási / fuvardíj / göngyöleg sorokat hagyd ki.
    7. Olvasd ki a számla sorszámát ("szamlaszam", pl. "2026/12345"), ha nincs rajta, legyen üres "".

    Válaszolj KIZÁRÓLAG egy érvényes JSON tömbbel:
    [{"termeknev": "Pontos megnevezés a számláról", "mennyiseg": 10, "egysegar": 1500.0, "penznem": "HUF", "afa_szorzo": 1.27, "szamlaszam": ""}]
    """

    osszes = len(img_bytes_lista)
    osszes_tetel = []
    statusz_doboz = st.empty()

    for idx, kep_b in enumerate(img_bytes_lista, start=1):
        statusz_doboz.info(f"🔍 {idx} / {osszes}. kép pontos kiolvasása ({modellek[0]})...")
        tetelek = _feldolgoz_egy_kep(kep_b, kulcs, modellek, prompt)
        osszes_tetel.extend(tetelek)
        statusz_doboz.success(f"✅ {idx} / {osszes} kép kész ({len(osszes_tetel)} tétel kiolvasva)")

    statusz_doboz.empty()
    return json.dumps(osszes_tetel, ensure_ascii=False)
