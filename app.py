import streamlit as st
import pandas as pd
import numpy as np
import io
import re
import json
import time
import base64
import urllib.parse
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from PIL import Image, ImageOps
from openpyxl import Workbook, load_workbook
from openpyxl.styles import PatternFill, Font, Alignment

st.set_page_config(
    page_title="Virág Rendelés & Készlet App",
    page_icon="🌿",
    layout="wide"
)

# === KATEGÓRIA SZÓTÁR ===
KATEGORIA_SZOTAR = {
    "phalaenopsis": "Orchidea",
    "phala": "Orchidea",
    "orchi": "Orchidea",
    "orhidea": "Orchidea",
    "orchidea": "Orchidea",
    "cymbidium": "Orchidea",
    "dendrobium": "Orchidea",
    "angel": "Orchidea",
    "hyacint": "Hyacint (Jácint)",
    "hyacinth": "Hyacint (Jácint)",
    "jacint": "Hyacint (Jácint)",
    "jácint": "Hyacint (Jácint)",
    "játcint": "Hyacint (Jácint)",
    "kalandiva": "Korallvirág",
    "kalanchoe": "Korallvirág",
    "korall": "Korallvirág",
    "rosa": "Rózsa",
    "rózsa": "Rózsa",
    "rozsa": "Rózsa",
    "schlumbergera": "Schlumbergera (Karácsonyi kaktusz)",
    "karácsonyi": "Schlumbergera (Karácsonyi kaktusz)",
    "karacsonyi": "Schlumbergera (Karácsonyi kaktusz)",
    "cyclamen": "Ciklámen",
    "ciklamen": "Ciklámen",
    "ciklámen": "Ciklámen",
    "ciki": "Ciklámen",
    "anthurium": "Anthurium",
    "flamingo": "Anthurium",
    "spathiphyllum": "Spathiphyllum",
    "spatiphyllum": "Spathiphyllum",
    "spathyphillum": "Spathiphyllum",
    "spathy": "Spathiphyllum",
    "picea": "Fenyő / Tuja",
    "pice": "Fenyő / Tuja",
    "chamaecyparis": "Fenyő / Tuja",
    "tuja": "Fenyő / Tuja",
    "araucaria": "Araucaria",
    "zamioculcas": "Zamioculcas",
    "zamiaculcas": "Zamioculcas",
    "zamia": "Zamioculcas",
    "sansevieria": "Sansevieria",
    "sansaveria": "Sansevieria",
    "sansavrieria": "Sansevieria",
    "amarilis": "Amarillisz",
    "amaryllis": "Amarillisz",
    "azalea": "Azálea",
    "bromelia": "Bromélia",
    "bromélia": "Bromélia",
    "guzmania": "Guzmania",
    "guzmánia": "Guzmania",
    "vriesea": "Vriesea",
    "calathea": "Calathea",
    "calatea": "Calathea",
    "dracena": "Dracéna",
    "dracéna": "Dracéna",
    "dracaena": "Dracéna",
    "ficus": "Fikusz",
    "ficusz": "Fikusz",
    "helleborus": "Helleborus (Hunyor)",
    "mikulas": "Mikulásvirág",
    "mikulás": "Mikulásvirág",
    "poinsettia": "Mikulásvirág",
    "tillandsia": "Tillandsia",
    "tillandisa": "Tillandsia",
    "yucca": "Yucca",
    "liliom": "Liliom",
    "lilium": "Liliom",
    "ardisia": "Ardisia",
    "fokföldi": "Fokföldi ibolya",
    "saintpaulia": "Fokföldi ibolya",
    "echeveria": "Pozsgás / Echeveria",
    "pozsgás": "Pozsgás / Echeveria",
    "rododendron": "Rododendron",
    "rhododendron": "Rododendron",
    "cycas": "Cycas",
    "hedera": "Borostyán (Hedera)",
    "kaspó": "Kaspó / Kellék",
    "kaspo": "Kaspó / Kellék",
    "dekoracio": "Dekoráció / Összeültetés",
    "összeültetés": "Dekoráció / Összeültetés"
}

NEM_NOVENY_BESZALLITOK = [
    "magyar közút", "útdíj", "telekom", "shell", "mol ", "omv",
    "mega-truck", "nav ", "könyvel", "bank", "biztosít", "posta"
]

def kategoria_felismeres(nev):
    if not nev or pd.isna(nev):
        return "Ismeretlen"
    eredeti = str(nev).strip()
    nev_lower = eredeti.lower()
    for kulcsszo, kategoria in KATEGORIA_SZOTAR.items():
        if kulcsszo in nev_lower:
            return kategoria
    return eredeti

def szamra_konvertal(ertek):
    if pd.isna(ertek) or ertek is None:
        return 0.0
    if isinstance(ertek, (int, float)):
        return float(ertek)
    szoveg = str(ertek).strip().replace(",", ".")
    tisztitott = re.sub(r"[^\d.-]", "", szoveg)
    try:
        return float(tisztitott) if tisztitott else 0.0
    except ValueError:
        return 0.0

def duplikaciok_osszevonasa(tetelek_lista):
    if not tetelek_lista:
        return []
    osszevont = {}
    for t in tetelek_lista:
        nev_kulcs = str(t.get("Terméknév", "")).strip().lower()
        ar_kulcs = round(szamra_konvertal(t.get("Alapár", 0)), 2)
        cserep_kulcs = str(t.get("Cserép", "")).strip().lower()
        fix_kulcs = int(round(szamra_konvertal(t.get("Fix eladási ár", 0))))
        kulcs = (nev_kulcs, ar_kulcs, cserep_kulcs, fix_kulcs)

        if kulcs not in osszevont:
            osszevont[kulcs] = t.copy()
        else:
            uj_db = int(szamra_konvertal(osszevont[kulcs]["Összes db"])) + int(szamra_konvertal(t.get("Összes db", 0)))
            osszevont[kulcs]["Összes db"] = uj_db
            osszevont[kulcs]["Egység (Box)"] = uj_db
            osszevont[kulcs]["Db / Egység"] = 1
    return list(osszevont.values())

def tabla_beolvasas_biztosan(uploaded_file):
    name = uploaded_file.name.lower()
    raw_bytes = uploaded_file.getvalue()
    if name.endswith((".xls", ".xlsx")):
        return pd.read_excel(io.BytesIO(raw_bytes))
    
    for enc in ["utf-8-sig", "utf-8", "cp1250", "latin2", "iso-8859-2"]:
        try:
            text = raw_bytes.decode(enc)
            for sep in [",", ";", "\t"]:
                try:
                    df = pd.read_csv(io.StringIO(text), sep=sep)
                    if len(df.columns) > 1:
                        df.columns = [str(c).replace("\ufeff", "").strip() for c in df.columns]
                        return df
                except Exception:
                    continue
        except Exception:
            continue
    raise ValueError("Nem sikerült értelmezni a fájl formátumát vagy karakterkódolását.")

@st.cache_data(ttl=1800)
def leker_cib_arfolyamok():
    eredmeny = {"FX": None, "COMMERCIAL": None, "CASH": None}
    ma = datetime.now()
    kezdet = (ma - timedelta(days=7)).strftime("%Y%m%d")
    veg = ma.strftime("%Y%m%d")
    alap_url = "https://cib.hu"
    
    for tipus in ["FX", "COMMERCIAL", "CASH"]:
        try:
            url = f"{alap_url}CIB-HUF-EUR-{kezdet}-{veg}-{tipus}.xml"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                xml_data = resp.read()
            root_xml = ET.fromstring(xml_data)
            eladasi = []
            for elem in root_xml.iter():
                tag = elem.tag.lower()
                if "sell" in tag or "elad" in tag:
                    if elem.text:
                        eladasi.append(float(elem.text.strip().replace(",", ".")))
            if eladasi:
                eredmeny[tipus] = eladasi[-1]
        except Exception:
            pass
    return eredmeny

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
    alap_lista = [
        "gemini-2.5-flash",
        "gemini-2.5-flash-lite",
        "gemini-2.0-flash",
        "gemini-2.0-flash-lite",
        "gemini-1.5-flash"
    ]
    try:
        url = f"https://googleapis.com{api_kulcs.strip()}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        talalt = []
        for m in data.get("models", []):
            nev = m.get("name", "").replace("models/", "")
            methods = m.get("supportedGenerationMethods", [])
            if "generateContent" in methods and "flash" in nev.lower() and "audio" not in nev.lower() and "image" not in nev.lower():
                talalt.append(nev)
        if talalt:
            rendezett = sorted(talalt, key=lambda x: (0 if "2.5-flash" in x else (1 if "2.0-flash" in x else 2), len(x)))
            return rendezett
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
    [
      {
        "termeknev": "Növény pontos neve",
        "mennyiseg": 10,
        "egysegar_ft": 1500.0,
        "afa_szorzo": 1.27
      }
    ]
    """

    parts = []
    for b in img_bytes_lista:
        parts.append({
            "inline_data": {
                "mime_type": "image/jpeg",
                "data": base64.b64encode(b).decode("utf-8")
            }
        })
    parts.append({"text": prompt})

    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.1
        }
    }
    payload_bytes = json.dumps(payload).encode("utf-8")

    utolso_hiba_reszlet = "Ismeretlen hiba"
    for modell in modellek:
        api_url = f"https://googleapis.com{modell}:generateContent?key={kulcs}"
        for probalkozas in range(2):
            try:
                req = urllib.request.Request(
                    api_url,
