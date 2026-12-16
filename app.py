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
from kategoria_seged import okos_kategoria_felismeres, szotar_oldalsav_ui, manualis_parosito_ui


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
    return okos_kategoria_felismeres(nev, KATEGORIA_SZOTAR)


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
    alap_url = "https://www.cib.hu/exportExchangeRatesArchive/"
    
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
    """Lekéri az adott API kulccsal valóban elérhető Gemini modelleket."""
    alap_lista = [
        "gemini-2.5-flash",
        "gemini-2.5-flash-lite",
        "gemini-2.0-flash",
        "gemini-2.0-flash-lite",
        "gemini-1.5-flash"
    ]
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models?key={api_kulcs.strip()}"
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
            # Preferáljuk a 2.5 / 2.0 / 3.x flash modelleket
            rendezett = sorted(talalt, key=lambda x: (0 if "2.5-flash" in x else (1 if "2.0-flash" in x else 2), len(x)))
            return rendezett
    except Exception:
        pass
    return alap_lista

def ai_szamla_beolvasas(img_bytes_lista, api_kulcs):
    """Egyszerre több képet is képes elküldeni egyetlen kérésben a Gemini API-nak (így nincs túlterhelés)."""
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
        api_url = f"https://generativelanguage.googleapis.com/v1beta/models/{modell}:generateContent?key={kulcs}"
        for probalkozas in range(2):
            try:
                req = urllib.request.Request(
                    api_url,
                    data=payload_bytes,
                    headers={"Content-Type": "application/json"}
                )
                with urllib.request.urlopen(req, timeout=60) as resp:
                    res_json = json.loads(resp.read().decode("utf-8"))
                    szoveg = res_json["candidates"][0]["content"]["parts"][0]["text"]
                    return szoveg
            except urllib.error.HTTPError as he:
                err_body = ""
                try:
                    err_body = he.read().decode("utf-8", errors="ignore")
                except Exception:
                    pass
                utolso_hiba_reszlet = f"HTTP {he.code} ({modell}): {err_body[:250]}"
                if he.code == 429:
                    time.sleep(3)
                    continue
                break
            except Exception as ex:
                utolso_hiba_reszlet = f"{modell}: {str(ex)}"
                time.sleep(1)
                continue

    raise RuntimeError(utolso_hiba_reszlet)

# === SESSION STATE INICIALIZÁLÁS ===
if "tetelek" not in st.session_state:
    st.session_state["tetelek"] = []
if "feldolgozott_fajlok" not in st.session_state:
    st.session_state["feldolgozott_fajlok"] = set()
if "transport_eur_osszeg" not in st.session_state:
    st.session_state["transport_eur_osszeg"] = 0.0
if "szkt_ft" not in st.session_state:
    st.session_state["szkt_ft"] = 84000
if "banki_dij_ft" not in st.session_state:
    st.session_state["banki_dij_ft"] = 0
if "korabbi_kategoria_df" not in st.session_state:
    st.session_state["korabbi_kategoria_df"] = None
if "foto_uploader_key" not in st.session_state:
    st.session_state["foto_uploader_key"] = 0

if "keszlet_beszerzes_df" not in st.session_state:
    st.session_state["keszlet_beszerzes_df"] = None
if "keszlet_eladas_df" not in st.session_state:
    st.session_state["keszlet_eladas_df"] = None
if "ellenorzo_bejovo_df" not in st.session_state:
    st.session_state["ellenorzo_bejovo_df"] = None
if "ellenorzo_kimeno_df" not in st.session_state:
    st.session_state["ellenorzo_kimeno_df"] = None
if "pipalt_szamlak" not in st.session_state:
    st.session_state["pipalt_szamlak"] = {}

# === OLDALSÁV: BEÁLLÍTÁSOK ===
with st.sidebar:
    st.header("⚙️ Beállítások")
    default_api_key = st.secrets.get("GEMINI_API_KEY", "") if hasattr(st, "secrets") else ""
    api_key = st.text_input(
        "Google Gemini API kulcs (számlafotókhoz):",
        value=default_api_key,
        type="password"
    )
    
    st.divider()
    arfolyamok = leker_cib_arfolyamok()
    alap_fx = arfolyamok["FX"] if arfolyamok["FX"] else 378.0
    
    st.subheader("💶 EUR Árfolyam (CIB)")
    if arfolyamok["FX"]:
        st.success(f"Lakossági deviza eladási (FX): **{arfolyamok['FX']} Ft**")
    if arfolyamok["COMMERCIAL"]:
        st.caption(f"Vállalati deviza eladási: {arfolyamok['COMMERCIAL']} Ft")
    if arfolyamok["CASH"]:
        st.caption(f"Valuta eladási: {arfolyamok['CASH']} Ft")
        
    eur_arfolyam = st.number_input(
        "Alkalmazott EUR árfolyam (Ft):",
        min_value=100.0,
        max_value=1000.0,
        value=float(alap_fx),
        step=0.5
    )

# === FŐ NAVIGÁCIÓ ===
st.title("🌿 Virág Rendelés & Készlet App")

aktiv_ful = st.radio(
    "Válassz nézetet:",
    [
        "📦 Napi Kalkuláció & Viber",
        "📊 Készlet & Eladás Összevetés",
        "🧾 Bejövő Számla Ellenőrző"
    ],
    horizontal=True,
    label_visibility="collapsed"
)

st.divider()

# ==============================================================================
# 1. FÜL: NAPI KALKULÁCIÓ & VIBER ÁRLISTA
# ==============================================================================
if aktiv_ful == "📦 Napi Kalkuláció & Viber":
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

    tab_xls, tab_foto = st.tabs(["📁 Külföldi XLS / XLSX egyesítés", "📸 Számlafotó / Jegyzet beolvasása (AI)"])

    with tab_xls:
        xls_fajlok = st.file_uploader(
            "Válassz ki 1 vagy több külföldi Excel fájlt:",
            type=["xls", "xlsx"],
            accept_multiple_files=True,
            key="xls_uploader"
        )
        if xls_fajlok:
            uj_beolvasva = False
            for f in xls_fajlok:
                fajl_id = f"xls_{f.name}_{f.size}"
                if fajl_id in st.session_state["feldolgozott_fajlok"]:
                    continue
                try:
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
                            osszes_db = box * db_box
                            alapar = szamra_konvertal(row.get("Alapár", 0))
                            suly = szamra_konvertal(row.get("Súlyozás", 0))
                            hossz = szamra_konvertal(row.get("Hossz", 0))
                            cserep = str(row.get("Cserép", "")).strip() if pd.notna(row.get("Cserép")) else ""
                            kat = str(row.get("Kategória", "")).strip() if pd.notna(row.get("Kategória")) and str(row.get("Kategória")).strip() else kategoria_felismeres(nev)
                            mentett_eladasi = int(round(szamra_konvertal(row.get("Eladási ár (+30%)", 0))))

                            # Külföldi (EUR) vagy magyar (Ft) tétel felismerése az alapár nagyságából
                            eur_sz = eur_arfolyam if 0 < alapar < 100 else 1.0

                            st.session_state["tetelek"].append({
                                "Terméknév": nev,
                                "Kategória": kat,
                                "Egység (Box)": box,
                                "Db / Egység": db_box,
                                "Összes db": osszes_db,
                                "Cserép": cserep,
                                "Hossz": hossz,
                                "Alapár": alapar,
                                "EUR szorzó": eur_sz,
                                "ÁFA szorzó": 1.27,
                                "Súlyozás": suly,
                                "Haszon szorzó": 1.30,
                                "Fix eladási ár": mentett_eladasi
                            })

                        # Az elmentett SZKT kiolvasása a táblázat aljáról
                        szkt_sorok = df_mentett[df_mentett["Box"].astype(str).str.strip() == "SZKT"]
                        if not szkt_sorok.empty:
                            mentett_szkt = int(round(szamra_konvertal(szkt_sorok.iloc[0].get("Összes db", 0))))
                            if mentett_szkt > 0:
                                st.session_state["szkt_ft"] = mentett_szkt

                        st.session_state["feldolgozott_fajlok"].add(fajl_id)
                        uj_beolvasva = True
                        continue

                    df_raw = pd.read_excel(f, sheet_name=0, header=None)
                    fejlec = []
                    fejlec_idx = 0
                    for r_idx in range(min(5, len(df_raw))):
                        sor_szoveg = [str(c).strip() for c in df_raw.iloc[r_idx]]
                        if any(k in sor_szoveg for k in ["Product Name", "Price Value", "length"]):
                            fejlec = sor_szoveg
                            fejlec_idx = r_idx
                            break
                    if not fejlec:
                        fejlec = [str(c).strip() for c in df_raw.iloc[0]]
                    
                    def get_idx(kulcsok):
                        for i, h in enumerate(fejlec):
                            for k in kulcsok:
                                if k.lower() in h.lower():
                                    return i
                        return None

                    idx_num = get_idx(["NumberOfUnits"])
                    idx_pieces = get_idx(["PiecesPerUnit"])
                    idx_name = get_idx(["Product Name"])
                    idx_pot = get_idx(["Potsize"])
                    idx_len = get_idx(["length", "hossz"])
                    idx_price = get_idx(["Price Value", "price"])

                    for i in range(fejlec_idx + 1, len(df_raw)):
                        if idx_name is None or pd.isna(df_raw.iloc[i, idx_name]):
                            continue
                        nev = str(df_raw.iloc[i, idx_name]).strip()
                        if not nev or nev.lower() == "nan":
                            continue
                        
                        num = szamra_konvertal(df_raw.iloc[i, idx_num]) if idx_num is not None else 1
                        pieces = szamra_konvertal(df_raw.iloc[i, idx_pieces]) if idx_pieces is not None else 1
                        if num == 0: num = 1
                        if pieces == 0: pieces = 1
                        osszes_db = int(round(num * pieces))
                        price = szamra_konvertal(df_raw.iloc[i, idx_price]) if idx_price is not None else 0.0
                        pot = str(df_raw.iloc[i, idx_pot]).strip() if idx_pot is not None and pd.notna(df_raw.iloc[i, idx_pot]) else ""
                        length = szamra_konvertal(df_raw.iloc[i, idx_len]) if idx_len is not None else 0

                        if "transport" in nev.lower():
                            st.session_state["transport_eur_osszeg"] += osszes_db * price
                            continue

                        st.session_state["tetelek"].append({
                            "Terméknév": nev,
                            "Kategória": kategoria_felismeres(nev),
                            "Egység (Box)": int(num),
                            "Db / Egység": int(pieces),
                            "Összes db": osszes_db,
                            "Cserép": pot,
                            "Hossz": length,
                            "Alapár": price,
                            "EUR szorzó": eur_arfolyam,
                            "ÁFA szorzó": 1.27,
                            "Súlyozás": price,
                            "Haszon szorzó": 1.30,
                            "Fix eladási ár": 0
                        })
                    st.session_state["feldolgozott_fajlok"].add(fajl_id)
                    uj_beolvasva = True
                except Exception as e:
                    st.error(f"Hiba a(z) {f.name} fájl beolvasásakor: {e}")
            
            if uj_beolvasva:
                if st.session_state["transport_eur_osszeg"] > 0:
                    st.session_state["szkt_ft"] = int(round(st.session_state["transport_eur_osszeg"] * eur_arfolyam))
                st.rerun()

    with tab_foto:
        st.info("💡 **Tipp több képhez mobilon:** A galériában tartsd hosszan nyomva az első képet, majd pipáld ki az összes többit egyszerre! Ha később még hozzáadnál képeket, csak töltsd fel az újabbakat.")
        kepek = st.file_uploader(
            "Válassz ki 1 vagy több számlaképet egyszerre:",
            type=["jpg", "jpeg", "png", "webp", "heic", "heif"],
            accept_multiple_files=True,
            key=f"foto_uploader_{st.session_state['foto_uploader_key']}"
        )
        if kepek:
            uj_kepek = [k for k in kepek if f"img_{k.name}_{k.size}" not in st.session_state["feldolgozott_fajlok"]]
            if uj_kepek:
                st.success(f"📸 **{len(uj_kepek)} db új számlafotó** készen áll a beolvasásra!")
                if not api_key:
                    st.warning("⚠️ A fotók beolvasásához add meg a Google Gemini API kulcsodat a bal oldali ⚙️ Beállítások menüben!")
                else:
                    if st.button(f"🔍 Összes ({len(uj_kepek)} db) új fotó beolvasása most", type="primary", use_container_width=True):
                        with st.spinner(f"{len(uj_kepek)} db kép feldolgozása egyszerre..."):
                            try:
                                img_bytes_lista = []
                                for kep in uj_kepek:
                                    img = Image.open(kep)
                                    img = ImageOps.exif_transpose(img)
                                    if img.mode != "RGB":
                                        img = img.convert("RGB")
                                    img.thumbnail((1400, 1400))
                                    buf = io.BytesIO()
                                    img.save(buf, format="JPEG", quality=82)
                                    img_bytes_lista.append(buf.getvalue())

                                valasz_szoveg = ai_szamla_beolvasas(img_bytes_lista, api_key)
                                tiszta_json = re.sub(r"^```json\s*|\s*```$", "", valasz_szoveg.strip())
                                adatok = json.loads(tiszta_json, strict=False)

                                if isinstance(adatok, dict):
                                    adatok = [adatok]

                                for t in adatok:
                                    nev = str(t.get("termeknev", "Ismeretlen")).strip()
                                    db = int(round(szamra_konvertal(t.get("mennyiseg", 1))))
                                    if db == 0: db = 1
                                    ar = szamra_konvertal(t.get("egysegar_ft", 0))
                                    afa = szamra_konvertal(t.get("afa_szorzo", 1.27))
                                    if afa == 0: afa = 1.0

                                    st.session_state["tetelek"].append({
                                        "Terméknév": nev,
                                        "Kategória": kategoria_felismeres(nev),
                                        "Egység (Box)": db,
                                        "Db / Egység": 1,
                                        "Összes db": db,
                                        "Cserép": "",
                                        "Hossz": 0,
                                        "Alapár": ar,
                                        "EUR szorzó": 1.0,
                                        "ÁFA szorzó": afa,
                                        "Súlyozás": 0.0,
                                        "Haszon szorzó": 1.30,
                                        "Fix eladási ár": 0
                                    })

                                for kep in uj_kepek:
                                    st.session_state["feldolgozott_fajlok"].add(f"img_{kep.name}_{kep.size}")
                                
                                # Feltöltő nullázása, hogy utána bármikor újabb adag képet is hozzáadhass!
                                st.session_state["foto_uploader_key"] += 1
                                st.rerun()
                            except Exception as e:
                                st.error(f"Hiba a fotók feldolgozásakor: {e}")
            else:
                st.info("✅ Ezek a képek már be vannak olvasva. Újabb képek hozzáadásához válassz ki más fotókat!")

    # === 2. LÉPÉS: KÖLTSÉGEK MEGADÁSA ===
    if st.session_state["tetelek"]:
        st.subheader("2️⃣ Szállítási költség és banki díj")
        c1, c2 = st.columns(2)
        with c1:
            if st.session_state["transport_eur_osszeg"] > 0:
                st.info(f"Fájlból kiolvasott Transport: **{st.session_state['transport_eur_osszeg']:.2f} EUR**")
            szkt_ft = st.number_input(
                "Szállítási költség (SZKT, Ft):",
                min_value=0,
                step=1000,
                key="szkt_ft"
            )
        with c2:
            banki_dij_ft = st.number_input(
                "Banki átutalási díj (Ft):",
                min_value=0,
                step=500,
                key="banki_dij_ft"
            )
        teljes_szkt = szkt_ft + banki_dij_ft

        # === 3. LÉPÉS: ÖSSZESÍTETT TÁBLÁZAT ÉS KALKULÁCIÓ ===
        st.subheader("3️⃣ Összesített Lista & Árazás (Szerkeszthető)")
        df_tetelek = pd.DataFrame(st.session_state["tetelek"])
        df_tetelek = df_tetelek.sort_values(by="Terméknév", key=lambda x: x.str.lower()).reset_index(drop=True)

        szerkesztett_df = st.data_editor(
            df_tetelek,
            use_container_width=True,
            num_rows="dynamic",
            key="tetelek_editor"
        )

        suly_osszeg = (szerkesztett_df["Összes db"] * szerkesztett_df["Súlyozás"]).sum()
        
        beker_brutto_lista = []
        szallitas_egyseg_lista = []
        vegso_beker_lista = []
        eladasi_ar_lista = []
        haszon_osszes_lista = []

        for _, row in szerkesztett_df.iterrows():
            db = float(row["Összes db"]) if pd.notna(row["Összes db"]) else 0.0
            alapar = float(row["Alapár"]) if pd.notna(row["Alapár"]) else 0.0
            eur_sz = float(row["EUR szorzó"]) if pd.notna(row["EUR szorzó"]) else 1.0
            afa_sz = float(row["ÁFA szorzó"]) if pd.notna(row["ÁFA szorzó"]) else 1.0
            suly = float(row["Súlyozás"]) if pd.notna(row["Súlyozás"]) else 0.0
            haszon_sz = float(row["Haszon szorzó"]) if pd.notna(row["Haszon szorzó"]) else 1.30
            fix_ar = float(row["Fix eladási ár"]) if pd.notna(row["Fix eladási ár"]) else 0.0

            beker_br = round(alapar * eur_sz * afa_sz)
            szall_egyseg = round((teljes_szkt / suly_osszeg) * suly) if (suly_osszeg > 0 and suly > 0) else 0
            vegso_beker = beker_br + szall_egyseg
            eladasi = round(fix_ar) if fix_ar > 0 else round(vegso_beker * haszon_sz)
            haszon_ossz = round((eladasi - vegso_beker) * db)

            beker_brutto_lista.append(beker_br)
            szallitas_egyseg_lista.append(szall_egyseg)
            vegso_beker_lista.append(vegso_beker)
            eladasi_ar_lista.append(eladasi)
            haszon_osszes_lista.append(haszon_ossz)

        szerkesztett_df["Bruttó ár (Ft)"] = beker_brutto_lista
        szerkesztett_df["Szállítás/db (Ft)"] = szallitas_egyseg_lista
        szerkesztett_df["Bekerülési ár (Ft)"] = vegso_beker_lista
        szerkesztett_df["Eladási ár (Ft)"] = eladasi_ar_lista
        szerkesztett_df["Össz. haszon (Ft)"] = haszon_osszes_lista

        m1, m2, m3 = st.columns(3)
        m1.metric("Összes növény", f"{int(szerkesztett_df['Összes db'].sum()):,} db".replace(",", " "))
        m2.metric("Összes bekerülés", f"{int((szerkesztett_df['Bekerülési ár (Ft)'] * szerkesztett_df['Összes db']).sum()):,} Ft".replace(",", " "))
        m3.metric("Tervezett haszon", f"{int(szerkesztett_df['Össz. haszon (Ft)'].sum()):,} Ft".replace(",", " "))

        with st.expander("➕ Korábbi havi Kategória Összesítő hozzáfűzése (opcionális)"):
            st.caption("Ha a hónapban már töltöttél le összesítőt, töltsd fel ide, és a program hozzáadja a mostani darabszámokat!")
            korabbi_xlsx = st.file_uploader("Korábbi virag_kalkulacio_...xlsx fájl:", type=["xlsx"], key="korabbi_kat_up")
            if korabbi_xlsx:
                try:
                    df_korabbi = pd.read_excel(korabbi_xlsx, sheet_name="Kategoria_Osszesito")
                    st.session_state["korabbi_kategoria_df"] = df_korabbi
                    st.success("Korábbi havi összesítő sikeresen betöltve és hozzáadva!")
                except Exception as e:
                    st.error(f"Nem található 'Kategoria_Osszesito' munkalap a fájlban: {e}")

        akt_kat = szerkesztett_df.groupby("Kategória", as_index=False).agg(
            Beszerzett_db=("Összes db", "sum"),
            Bekerulesi_ertek_Ft=("Bekerülési ár (Ft)", lambda x: int((x * szerkesztett_df.loc[x.index, "Összes db"]).sum())),
            Tervezett_haszon_Ft=("Össz. haszon (Ft)", "sum")
        )
        if st.session_state["korabbi_kategoria_df"] is not None:
            k_df = st.session_state["korabbi_kategoria_df"].copy()
            if "Kategória" in k_df.columns and "Beszerzett_db" in k_df.columns:
                k_df = k_df[k_df["Kategória"] != "Összesen:"]
                osszevont = pd.concat([k_df[["Kategória", "Beszerzett_db", "Bekerulesi_ertek_Ft", "Tervezett_haszon_Ft"]], akt_kat])
                akt_kat = osszevont.groupby("Kategória", as_index=False).sum()

        wb = Workbook()
        ws = wb.active
        ws.title = "Kalkulacio"

        headers = [
            "Box", "Db/Box", "Terméknév", "Összes db", "Cserép", "Súlyozás",
            "Hossz", "Alapár", "Bruttó ár (Ft)", "Össz. bruttó (Ft)",
            "Szállítás/db", "Bekerülési ár", "Eladási ár (+30%)",
            "Kategória", "Egyedi szállítás", "Össz. szállítás", "Haszon (Ft)"
        ]
        ws.append(headers)
        for col_idx in range(1, len(headers) + 1):
            ws.cell(row=1, column=col_idx).font = Font(bold=True)

        sarga = PatternFill(start_color="FFFF99", end_color="FFFF99", fill_type="solid")
        zold = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
        kek = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")

        n_sor = len(szerkesztett_df)
        sor_osszesen = n_sor + 2
        sor_szkt = n_sor + 3

        for idx, row in szerkesztett_df.iterrows():
            r = idx + 2
            ws[f"A{r}"] = int(row["Egység (Box)"])
            ws[f"B{r}"] = int(row["Db / Egység"])
            ws[f"C{r}"] = str(row["Terméknév"])
            ws[f"D{r}"] = f"=A{r}*B{r}"
            ws[f"E{r}"] = str(row["Cserép"])
            ws[f"F{r}"] = float(row["Súlyozás"])
            ws[f"G{r}"] = float(row["Hossz"])
            ws[f"H{r}"] = float(row["Alapár"])

            eur_sz = float(row["EUR szorzó"])
            afa_sz = float(row["ÁFA szorzó"])
            haszon_sz = float(row["Haszon szorzó"])
            fix_ar = float(row["Fix eladási ár"])

            ws[f"I{r}"] = f"=ROUND(H{r}*{eur_sz}*{afa_sz}, 0)"
            ws[f"J{r}"] = f"=ROUND(I{r}*D{r}, 0)"
            ws[f"K{r}"] = f'=ROUND(IF(LEN(O{r})>0,O{r},IF($O${sor_osszesen}>0,($O${sor_szkt}/$O${sor_osszesen})*F{r},0)), 0)'
            ws[f"L{r}"] = f"=ROUND(I{r}+K{r}, 0)"
            if fix_ar > 0:
                ws[f"M{r}"] = int(round(fix_ar))
            else:
                ws[f"M{r}"] = f"=ROUND(L{r}*{haszon_sz}, 0)"
            ws[f"N{r}"] = str(row["Kategória"])
            ws[f"P{r}"] = f"=ROUND(K{r}*D{r}, 0)"
            ws[f"Q{r}"] = f"=ROUND((M{r}-L{r})*D{r}, 0)"

            ws[f"I{r}"].fill = sarga
            ws[f"L{r}"].fill = zold
            ws[f"M{r}"].fill = kek

            for col_l in ["A", "B", "D", "I", "J", "K", "L", "M", "P", "Q"]:
                ws[f"{col_l}{r}"].number_format = "#,##0"

        ws[f"B{sor_osszesen}"] = "Összesen:"
        ws[f"D{sor_osszesen}"] = f"=SUM(D2:D{n_sor+1})"
        ws[f"J{sor_osszesen}"] = f"=SUM(J2:J{n_sor+1})"
        ws[f"O{sor_osszesen}"] = f'=SUMPRODUCT((O2:O{n_sor+1}="")*D2:D{n_sor+1},F2:F{n_sor+1})'
        ws[f"Q{sor_osszesen}"] = f"=SUM(Q2:Q{n_sor+1})"

        ws[f"A{sor_szkt}"] = "SZKT"
        ws[f"D{sor_szkt}"] = int(teljes_szkt)
        ws[f"O{sor_szkt}"] = f"=D{sor_szkt}-SUMPRODUCT(O2:O{n_sor+1},D2:D{n_sor+1})"

        for col_l in ["D", "J", "O", "Q"]:
            ws[f"{col_l}{sor_osszesen}"].number_format = "#,##0"
            ws[f"{col_l}{sor_osszesen}"].font = Font(bold=True)
        ws[f"D{sor_szkt}"].number_format = "#,##0"
        ws[f"D{sor_szkt}"].font = Font(bold=True)

        ws2 = wb.create_sheet(title="Kategoria_Osszesito")
        ws2.append(["Kategória", "Beszerzett_db", "Bekerulesi_ertek_Ft", "Tervezett_haszon_Ft"])
        for c in range(1, 5):
            ws2.cell(row=1, column=c).font = Font(bold=True)
        for idx2, r2 in akt_kat.iterrows():
            rr = idx2 + 2
            ws2[f"A{rr}"] = r2["Kategória"]
            ws2[f"B{rr}"] = int(r2["Beszerzett_db"])
            ws2[f"C{rr}"] = int(r2["Bekerulesi_ertek_Ft"])
            ws2[f"D{rr}"] = int(r2["Tervezett_haszon_Ft"])
            for col_l in ["B", "C", "D"]:
                ws2[f"{col_l}{rr}"].number_format = "#,##0"

        excel_buf = io.BytesIO()
        wb.save(excel_buf)
        excel_bytes = excel_buf.getvalue()

        ma_str = datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y_%m_%d")
        st.download_button(
            label="📥 Kész Excel Letöltése (.xlsx)",
            data=excel_bytes,
            file_name=f"virag_kalkulacio_{ma_str}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            type="primary",
            use_container_width=True
        )

        # === 4. LÉPÉS: VIBER ÁRLISTA KÜLDÉSE ===
        st.divider()
        st.subheader("📲 Viber Árlista Küldése a Csoportba")

        vc1, vc2 = st.columns(2)
        with vc1:
            mutat_db = st.checkbox("Darabszámok (készlet) megjelenítése", value=True)
        with vc2:
            nyitasi_uzenet_kell = st.checkbox("Nyitási üzenet hozzáadása (+2,5 óra)", value=False)

        nyitasi_szoveg = ""
        if nyitasi_uzenet_kell:
            javasolt_ido = kerekitett_nyitasi_ido()
            nyitasi_szoveg = st.text_input(
                "Nyitási üzenet szövege:",
                value=f"🕒 Sziasztok! Ma {javasolt_ido}-tól leszünk nyitva!"
            )

        nbsp = "\u00A0"
        sorok = []
        if nyitasi_uzenet_kell and nyitasi_szoveg.strip():
            sorok.append(nyitasi_szoveg.strip())
            sorok.append("")

        datum_szep = datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d.")
        sorok.append(f"🌸 *Aktuális kínálatunk ({datum_szep}):*")
        sorok.append("")

        for _, row in szerkesztett_df.iterrows():
            nev = str(row["Terméknév"]).strip()
            db = int(row["Összes db"])
            ar_str = f"{int(row['Eladási ár (Ft)']):,}".replace(",", nbsp)
            if mutat_db:
                sorok.append(f"🌿 *{nev}* ({db}{nbsp}db)")
            else:
                sorok.append(f"🌿 *{nev}*")
            sorok.append(f"   🏷️ *{ar_str}{nbsp}Ft/db*")
            sorok.append("")

        viber_szoveg = "\n".join(sorok).strip()

        with st.expander("✏️ Árlista szövegének módosítása küldés előtt"):
            viber_szoveg = st.text_area("Szerkeszthető szöveg:", value=viber_szoveg, height=220)

        st.caption("👇 Koppints a doboz jobb felső sarkában a **Másolás (két kis lap) ikonra**, majd nyomj a lila gombra!")
        st.code(viber_szoveg, language=None)

        st.link_button(
            "🟣 Megnyitás Viberben (Csoport kiválasztása)",
            url="viber://forward?text=%20",
            use_container_width=True
        )
    else:
        st.info("👆 Tölts fel egy külföldi XLS/XLSX fájlt vagy fotózz be egy számlát a kezdéshez!")


# ==============================================================================
# 2. FÜL: KÉSZLET & ELADÁS ÖSSZEVETÉS
# ==============================================================================
elif aktiv_ful == "📊 Készlet & Eladás Összevetés":
    st.subheader("📊 Havi Készlet & Számlázz.hu Eladások Összevetése")
    st.caption("A feltöltött fájlok megmaradnak a memóriában akkor is, ha átlépsz egy másik fülre!")

    col_b, col_e = st.columns(2)

    with col_b:
        st.markdown("#### 1️⃣ Beszerzési Kategória Összesítő")
        besz_fajlok = st.file_uploader(
            "Töltsd fel a kalkulációból letöltött Excel(eke)t vagy a Számlázz.hu tételes bejövő exportot:",
            type=["xlsx", "xls", "csv"],
            accept_multiple_files=True,
            key="keszlet_besz_up"
        )
        if besz_fajlok:
            besz_lista = []
            for bf in besz_fajlok:
                try:
                    raw = bf.getvalue()
                    if bf.name.lower().endswith(".xlsx"):
                        xl = pd.ExcelFile(io.BytesIO(raw))
                        if "Kategoria_Osszesito" in xl.sheet_names:
                            df_k = xl.parse("Kategoria_Osszesito")
                            df_k = df_k[df_k["Kategória"] != "Összesen:"]
                            for _, r in df_k.iterrows():
                                besz_lista.append({
                                    "Kategória": str(r["Kategória"]).strip(),
                                    "Beszerzett_db": int(szamra_konvertal(r["Beszerzett_db"]))
                                })
                            continue
                    
                    df_t = tabla_beolvasas_biztosan(bf)
                    if "Tétel" not in df_t.columns or "Mennyiség" not in df_t.columns:
                        st.error(
                            f"⚠️ A(z) **{bf.name}** fájl nem tételes lista (hiányzik belőle a 'Tétel' és 'Mennyiség' oszlop)! "
                            "Ide a programból letöltött **virag_kalkulacio_...xlsx** fájlt, vagy a Számlázz.hu **Főkönyvi adatexport (tételes)** fájlját töltsd fel."
                        )
                    else:
                        df_t = df_t[df_t["Tétel"].notna()]
                        for _, r in df_t.iterrows():
                            tetel_nev = str(r["Tétel"]).strip()
                            if "összesen" in tetel_nev.lower() or not tetel_nev:
                                continue
                            db = int(round(szamra_konvertal(r["Mennyiség"])))
                            besz_lista.append({
                                "Kategória": kategoria_felismeres(tetel_nev),
                                "Beszerzett_db": db
                            })
                except Exception as e:
                    st.error(f"Hiba a(z) {bf.name} beolvasásakor: {e}")
            
            if besz_lista:
                df_b_ossz = pd.DataFrame(besz_lista).groupby("Kategória", as_index=False)["Beszerzett_db"].sum()
                st.session_state["keszlet_beszerzes_df"] = df_b_ossz

        if st.session_state["keszlet_beszerzes_df"] is not None:
            st.success(f"✅ Betöltve ({int(st.session_state['keszlet_beszerzes_df']['Beszerzett_db'].sum())} db beszerzett növény)")
            if st.button("🗑️ Beszerzés törlése", key="del_besz"):
                st.session_state["keszlet_beszerzes_df"] = None
                st.rerun()

    with col_e:
        st.markdown("#### 2️⃣ Számlázz.hu Havi Eladási Export")
        elad_fajl = st.file_uploader(
            "Töltsd fel a Számlázz.hu tételes eladási CSV / Excel fájlt:",
            type=["csv", "xls", "xlsx"],
            key="keszlet_elad_up"
        )
        if elad_fajl:
            try:
                df_el = tabla_beolvasas_biztosan(elad_fajl)
                if "Tétel" not in df_el.columns or "Mennyiség" not in df_el.columns:
                    st.error(
                        "⚠️ Ez a fájl nem tételes eladási lista (hiányzik belőle a 'Tétel' és 'Mennyiség' oszlop)! "
                        "A Számlázz.hu-ban a **Listák → Főkönyvi adatexport → Kimenő számlák → Összes számlaadat (tételes)** listát töltsd le hozzá."
                    )
                else:
                    elad_lista = []
                    for _, r in df_el.iterrows():
                        if pd.isna(r["Tétel"]):
                            continue
                        tetel_nev = str(r["Tétel"]).strip()
                        if not tetel_nev or "összesen" in tetel_nev.lower():
                            continue
                        if any("összesen" in str(v).lower() for v in r.values if pd.notna(v)):
                            continue
                        db = int(round(szamra_konvertal(r["Mennyiség"])))
                        elad_lista.append({
                            "Kategória": kategoria_felismeres(tetel_nev),
                            "Eladott_db": db
                        })
                    if elad_lista:
                        df_e_ossz = pd.DataFrame(elad_lista).groupby("Kategória", as_index=False)["Eladott_db"].sum()
                        st.session_state["keszlet_eladas_df"] = df_e_ossz
            except Exception as e:
                st.error(f"Hiba az eladási fájl beolvasásakor: {e}")

        if st.session_state["keszlet_eladas_df"] is not None:
            st.success(f"✅ Betöltve ({int(st.session_state['keszlet_eladas_df']['Eladott_db'].sum())} db eladott növény)")
            if st.button("🗑️ Eladás törlése", key="del_elad"):
                st.session_state["keszlet_eladas_df"] = None
                st.rerun()

    df_b = st.session_state["keszlet_beszerzes_df"]
    df_e = st.session_state["keszlet_eladas_df"]

    if df_b is not None or df_e is not None:
        st.divider()
        st.subheader("📋 Kategóriánkénti Készletmérleg")

        if df_b is not None and df_e is not None:
            merleg = pd.merge(df_b, df_e, on="Kategória", how="outer").fillna(0)
        elif df_b is not None:
            merleg = df_b.copy()
            merleg["Eladott_db"] = 0
        else:
            merleg = df_e.copy()
            merleg["Beszerzett_db"] = 0

        merleg["Beszerzett_db"] = merleg["Beszerzett_db"].astype(int)
        merleg["Eladott_db"] = merleg["Eladott_db"].astype(int)
        merleg["Szabad_keszlet_db"] = merleg["Beszerzett_db"] - merleg["Eladott_db"]
        merleg = merleg.sort_values(by="Szabad_keszlet_db", ascending=False).reset_index(drop=True)

        km1, km2, km3 = st.columns(3)
        km1.metric("Összes beszerzett", f"{merleg['Beszerzett_db'].sum():,} db".replace(",", " "))
        km2.metric("Összes eladott", f"{merleg['Eladott_db'].sum():,} db".replace(",", " "))
        km3.metric("Szabad készlet", f"{merleg['Szabad_keszlet_db'].sum():,} db".replace(",", " "))

        csak_szabad = st.checkbox("Csak a még szabadon lévő (el nem adott > 0 db) kategóriák mutatása", value=False)
        megjelenitett = merleg[merleg["Szabad_keszlet_db"] > 0] if csak_szabad else merleg

        st.dataframe(
            megjelenitett.rename(columns={
                "Beszerzett_db": "Beszerzett (db)",
                "Eladott_db": "Eladott (db)",
                "Szabad_keszlet_db": "Szabad készlet (db)"
            }),
            use_container_width=True,
            hide_index=True
        )

        wb_k = Workbook()
        ws_k = wb_k.active
        ws_k.title = "Szabad_Keszlet"
        ws_k.append(["Kategória", "Beszerzett (db)", "Eladott (db)", "Szabad készlet (db)"])
        for c in range(1, 5):
            ws_k.cell(row=1, column=c).font = Font(bold=True)
        for idx, r in merleg.iterrows():
            rr = idx + 2
            ws_k[f"A{rr}"] = r["Kategória"]
            ws_k[f"B{rr}"] = int(r["Beszerzett_db"])
            ws_k[f"C{rr}"] = int(r["Eladott_db"])
            ws_k[f"D{rr}"] = f"=B{rr}-C{rr}"
            for col_l in ["B", "C", "D"]:
                ws_k[f"{col_l}{rr}"].number_format = "#,##0"

        k_buf = io.BytesIO()
        wb_k.save(k_buf)
        st.download_button(
            "📥 Szabad Készlet Lista Letöltése (.xlsx)",
            data=k_buf.getvalue(),
            file_name=f"szabad_keszlet_{datetime.now(ZoneInfo('Europe/Budapest')).strftime('%Y_%m_%d')}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            type="primary",
            use_container_width=True
        )


# ==============================================================================
# 3. FÜL: BEJÖVŐ SZÁMLA ELLENŐRZŐ
# ==============================================================================
elif aktiv_ful == "🧾 Bejövő Számla Ellenőrző":
    st.subheader("🧾 Számlázz.hu Bejövő Számlák Ellenőrzője & Havi Mérleg")
    st.caption("Szűri az útdíjat, telefont és üzemanyagot, és megjegyzi a pipáidat fülváltáskor is.")

    ec1, ec2 = st.columns(2)

    with ec1:
        st.markdown("#### 1️⃣ Bejövő számlák listája")
        bejovo_f = st.file_uploader(
            "Töltsd fel a Számlázz.hu Bejövő számlák exportját:",
            type=["csv", "xls", "xlsx"],
            key="ell_bejovo_up"
        )
        if bejovo_f:
            try:
                df_bej = tabla_beolvasas_biztosan(bejovo_f)
                kiallito_col = next((c for c in df_bej.columns if "kiállító" in c.lower() or "kiallito" in c.lower()), None)
                szamlaszam_col = next((c for c in df_bej.columns if "számlaszám" in c.lower() or "szamlaszam" in c.lower()), None)
                brutto_col = next((c for c in df_bej.columns if "bruttó" in c.lower() or "brutto" in c.lower()), None)
                netto_col = next((c for c in df_bej.columns if "nettó" in c.lower() or "netto" in c.lower()), None)
                kelt_col = next((c for c in df_bej.columns if "kelt" in c.lower() or "teljesítés" in c.lower()), None)

                if not kiallito_col or not szamlaszam_col:
                    st.error("Nem található 'Kiállító' vagy 'Számlaszám' oszlop ebben a fájlban.")
                else:
                    tisztitott_sorok = []
                    for _, r in df_bej.iterrows():
                        szam = str(r[szamlaszam_col]).strip() if pd.notna(r[szamlaszam_col]) else ""
                        kiall = str(r[kiallito_col]).strip() if pd.notna(r[kiallito_col]) else ""
                        if not szam or not kiall or "összesen" in szam.lower() or "összesen" in kiall.lower():
                            continue
                        brutto = szamra_konvertal(r[brutto_col]) if brutto_col else 0.0
                        netto = szamra_konvertal(r[netto_col]) if netto_col else 0.0
                        datum = str(r[kelt_col]).strip() if kelt_col and pd.notna(r[kelt_col]) else ""

                        rezsi_e = any(k in kiall.lower() for k in NEM_NOVENY_BESZALLITOK)
                        tisztitott_sorok.append({
                            "Feldolgozva": st.session_state["pipalt_szamlak"].get(szam, False),
                            "Dátum": datum,
                            "Számlaszám": szam,
                            "Kiállító": kiall,
                            "Típus": "Rezsi / Üzemanyag / Útdíj" if rezsi_e else "Növény beszállító",
                            "Nettó (Ft)": int(round(netto)),
                            "Bruttó (Ft)": int(round(brutto))
                        })
                    st.session_state["ellenorzo_bejovo_df"] = pd.DataFrame(tisztitott_sorok)
            except Exception as e:
                st.error(f"Hiba a bejövő számlák beolvasásakor: {e}")

        if st.session_state["ellenorzo_bejovo_df"] is not None:
            st.success("✅ Bejövő számlák betöltve!")
            if st.button("🗑️ Bejövő lista törlése", key="del_ell_bej"):
                st.session_state["ellenorzo_bejovo_df"] = None
                st.rerun()

    with ec2:
        st.markdown("#### 2️⃣ Kimenő számlák (opcionális, a mérleghez)")
        kimeno_f = st.file_uploader(
            "Töltsd fel a Számlázz.hu Kimenő számlák exportját:",
            type=["csv", "xls", "xlsx"],
            key="ell_kimeno_up"
        )
        if kimeno_f:
            try:
                df_kim = tabla_beolvasas_biztosan(kimeno_f)
                brutto_col = next((c for c in df_kim.columns if "bruttó" in c.lower() or "brutto" in c.lower()), None)
                szamlaszam_col = next((c for c in df_kim.columns if "számlaszám" in c.lower() or "szamlaszam" in c.lower()), None)
                if not brutto_col:
                    st.error("Nem található 'Bruttó' oszlop a kimenő számlák fájlban.")
                else:
                    osszes_brutto = 0.0
                    for _, r in df_kim.iterrows():
                        if szamlaszam_col and (pd.isna(r[szamlaszam_col]) or not str(r[szamlaszam_col]).strip()):
                            continue
                        if any("összesen" in str(v).lower() for v in r.values if pd.notna(v)):
                            continue
                        osszes_brutto += szamra_konvertal(r[brutto_col])
                    st.session_state["ellenorzo_kimeno_df"] = int(round(osszes_brutto))
            except Exception as e:
                st.error(f"Hiba a kimenő fájl beolvasásakor: {e}")

        if st.session_state["ellenorzo_kimeno_df"] is not None:
            st.success(f"✅ Kimenő forgalom betöltve: {st.session_state['ellenorzo_kimeno_df']:,} Ft".replace(",", " "))
            if st.button("🗑️ Kimenő törlése", key="del_ell_kim"):
                st.session_state["ellenorzo_kimeno_df"] = None
                st.rerun()

    if st.session_state["ellenorzo_bejovo_df"] is not None:
        st.divider()
        df_b_ell = st.session_state["ellenorzo_bejovo_df"]
        noveny_df = df_b_ell[df_b_ell["Típus"] == "Növény beszállító"].copy()
        rezsi_df = df_b_ell[df_b_ell["Típus"] != "Növény beszállító"].copy()

        em1, em2, em3 = st.columns(3)
        em1.metric("Növényszámlák", f"{len(noveny_df)} db ({noveny_df['Bruttó (Ft)'].sum():,} Ft)".replace(",", " "))
        em2.metric("Rezsi / Útdíj / Fuvar", f"{len(rezsi_df)} db ({rezsi_df['Bruttó (Ft)'].sum():,} Ft)".replace(",", " "))
        if st.session_state["ellenorzo_kimeno_df"] is not None:
            egyenleg = st.session_state["ellenorzo_kimeno_df"] - df_b_ell["Bruttó (Ft)"].sum()
            em3.metric("Kimenő - Bejövő egyenleg", f"{egyenleg:,} Ft".replace(",", " "))

        st.markdown("#### 🌿 Pipálható Növényszámla Ellenőrzőlista")
        szerk_ell = st.data_editor(
            noveny_df,
            use_container_width=True,
            hide_index=True,
            disabled=["Dátum", "Számlaszám", "Kiállító", "Típus", "Nettó (Ft)", "Bruttó (Ft)"],
            key="ell_editor"
        )
        for _, r in szerk_ell.iterrows():
            st.session_state["pipalt_szamlak"][r["Számlaszám"]] = bool(r["Feldolgozva"])
        st.session_state["ellenorzo_bejovo_df"].loc[noveny_df.index, "Feldolgozva"] = szerk_ell["Feldolgozva"]

        if len(rezsi_df) > 0:
            with st.expander(f"⛽ Kiszűrt rezsi / üzemanyag / útdíj számlák megtekintése ({len(rezsi_df)} db)"):
                st.dataframe(rezsi_df.drop(columns=["Feldolgozva"]), use_container_width=True, hide_index=True)
