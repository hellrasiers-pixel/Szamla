import io
import os
import re
import json
import urllib.parse
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import urllib.request
import xml.etree.ElementTree as ET

import streamlit as st
import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.styles import PatternFill, Font
from PIL import Image
import google.generativeai as genai

# === OLDAL BEÁLLÍTÁSOK (MOBILBARÁT) ===
st.set_page_config(
    page_title="Virág Rendelés & Készlet App",
    page_icon="🌷",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# === KATEGÓRIA SZÓTÁR ===
KATEGORIA_SZOTAR = {
    "phalaenopsis": "Orchidea",
    "orchidea": "Orchidea",
    "orhidea": "Orchidea",
    "orchi": "Orchidea",
    "cymbidium": "Orchidea",
    "dendrobium": "Orchidea",
    "angel": "Orchidea",
    "schlumbergera": "Schlumbergera (Karácsonyi kaktusz)",
    "karácsonyi": "Schlumbergera (Karácsonyi kaktusz)",
    "hyacint": "Hyacint (Jácint)",
    "jácint": "Hyacint (Jácint)",
    "játcint": "Hyacint (Jácint)",
    "kalanchoe": "Korallvirág",
    "kalandiva": "Korallvirág",
    "korall": "Korallvirág",
    "rosa": "Rózsa",
    "rózsa": "Rózsa",
    "cyclamen": "Ciklámen",
    "ciklámen": "Ciklámen",
    "ciklamen": "Ciklámen",
    "ciki": "Ciklámen",
    "anthurium": "Anthurium (Flamingóvirág)",
    "flamingo": "Anthurium (Flamingóvirág)",
    "ant ": "Anthurium (Flamingóvirág)",
    "spathiphyllum": "Spathiphyllum",
    "spatiphyllum": "Spathiphyllum",
    "spathyphillum": "Spathiphyllum",
    "spathy": "Spathiphyllum",
    "picea": "Fenyő / Örökzöld",
    "pice": "Fenyő / Örökzöld",
    "chamaecyparis": "Fenyő / Örökzöld",
    "araucaria": "Fenyő / Örökzöld",
    "tuja": "Fenyő / Örökzöld",
    "sansevieria": "Zöldnövény",
    "sansaveria": "Zöldnövény",
    "sansavrieria": "Zöldnövény",
    "zamioculcas": "Zöldnövény",
    "zamiaculcas": "Zöldnövény",
    "zamia": "Zöldnövény",
    "tálas": "Összeültetés / Dekor",
    "glitter": "Összeültetés / Dekor",
    "fali": "Összeültetés / Dekor",
    "dekoracio": "Összeültetés / Dekor",
    "beültetös": "Összeültetés / Dekor",
    "amarilis": "Amarillisz",
    "azalea": "Azálea",
    "bromélia": "Bromélia",
    "guzmania": "Bromélia",
    "guzmánia": "Bromélia",
    "vriesea": "Bromélia",
    "tillandsia": "Bromélia",
    "tillandisa": "Bromélia",
    "calatea": "Calathea",
    "calathea": "Calathea",
    "cycas": "Cycas",
    "dracéna": "Dracéna",
    "echeveria": "Echeveria / Pozsgás",
    "pozsgás": "Echeveria / Pozsgás",
    "ficusz": "Ficus",
    "fokföldi": "Fokföldi ibolya",
    "helleborus": "Helleborus",
    "kaspó": "Kaspó",
    "liliom": "Liliom",
    "marantha": "Marantha",
    "amarantha": "Marantha",
    "mikulás": "Mikulásvirág",
    "rododendron": "Rododendron",
    "yucca": "Yucca",
}

NEM_NOVENY_CEGEK = [
    "közút", "útdíj", "telekom", "shell", "mol ", "omv", "mega-truck", "truck",
    "számlázz", "könyvel", "posta", "nav ", "vízmű", "mvm", "e.on", "eon"
]

def meghataroz_kategoria(nev):
    nev_kis = str(nev).lower().strip()
    for kulcsszo, kat in KATEGORIA_SZOTAR.items():
        if kulcsszo in nev_kis:
            return kat
    return str(nev).strip()

def magyar_most():
    return datetime.now(ZoneInfo("Europe/Budapest"))

def kerekített_nyitasi_idopont():
    most = magyar_most()
    cel = most + timedelta(hours=2, minutes=30)
    ossz_perc = cel.hour * 60 + cel.minute + (cel.second / 60.0)
    kerek_perc = round(ossz_perc / 15) * 15
    ora = (kerek_perc // 60) % 24
    perc = kerek_perc % 60
    return f"{ora:02d}:{perc:02d}"

def leker_cib_tipus_eladasi(tipus):
    try:
        ma = magyar_most()
        kezdet = (ma - timedelta(days=7)).strftime("%Y%m%d")
        veg = ma.strftime("%Y%m%d")
        alap_url = "https://www.cib.hu/exportExchangeRatesArchive/"
        url = f"{alap_url}CIB-HUF-EUR-{kezdet}-{veg}-{tipus}.xml"
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=5) as response:
            xml_data = response.read()
        root_xml = ET.fromstring(xml_data)
        eladasi_ertekek = []
        for elem in root_xml.iter():
            tag = elem.tag.lower()
            if 'sell' in tag or 'elad' in tag:
                if elem.text:
                    eladasi_ertekek.append(float(elem.text.strip().replace(",", ".")))
        if eladasi_ertekek:
            return eladasi_ertekek[-1]
    except Exception:
        pass
    return None

def szamra_konvertal(ertek):
    if pd.isna(ertek):
        return 0.0
    if isinstance(ertek, (int, float)):
        return float(ertek)
    szoveg = str(ertek).strip().replace(" ", "").replace(" ", "").replace("Ft", "").replace("FT", "").replace(",", ".")
    tisztitott = re.sub(r'[^\d.-]', '', szoveg)
    try:
        return float(tisztitott) if tisztitott else 0.0
    except ValueError:
        return 0.0

def ai_szamla_beolvasas(api_kulcs, kepek_lista):
    genai.configure(api_key=api_kulcs)
    prompt = """
    Olvasd ki a mellékelt számlafotó(k)ról vagy kézzel írott jegyzetekről az összes növény/áru tételt!
    Add vissza az eredményt KIZÁRÓLAG érvényes JSON listaként (markdown jelölések nélkül), az alábbi mezőkkel minden tételhez:
    [
      {
        "Terméknév": "pontos név",
        "Mennyiség": 10,
        "Egységár": 1500.0,
        "Pénznem": "HUF",
        "ÁFA_szorzó": 1.27,
        "Megjegyzés": "beszállító neve vagy kedvezmény"
      }
    ]
    Szabályok:
    - Ha kedvezmény van a számlán, már a kedvezménnyel csökkentett egységárat írd be!
    - Ha nettó az egységár a számlán, az ÁFA_szorzó legyen 1.27 (vagy a számlán szereplő ÁFA kulcs szerint). Ha már bruttó az ár (pl. kézzel írott jegyzet), az ÁFA_szorzó legyen 1.0!
    - Ha fuvardíj / Transport szerepel, azt is vedd fel tételként "Transport" néven!
    - A szövegekben NE legyen sortörés (\n), csak egyetlen sorba írd a nevet és megjegyzést!
    """
    tartalom = [prompt]
    for img in kepek_lista:
        img_copy = img.copy()
        img_copy.thumbnail((1600, 1600))
        tartalom.append(img_copy)

    modellek = ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-2.0-flash"]
    utolso_hiba = None
    valasz = None
    for m_nev in modellek:
        try:
            model = genai.GenerativeModel(
                m_nev,
                generation_config={"response_mime_type": "application/json"}
            )
            valasz = model.generate_content(tartalom)
            break
        except Exception as e:
            utolso_hiba = e
            continue

    if valasz is None:
        raise utolso_hiba

    szoveg = valasz.text.strip()
    szoveg = re.sub(r'^```json\s*', '', szoveg)
    szoveg = re.sub(r'\s*```$', '', szoveg)
    start_idx = szoveg.find("[")
    end_idx = szoveg.rfind("]")
    if start_idx != -1 and end_idx != -1:
        szoveg = szoveg[start_idx:end_idx + 1]

    return json.loads(szoveg, strict=False)

def general_viber_szoveg(adat_sorok, eur_arfolyam, szallitasi_keret, banki_dij, mutassa_db=True, nyitasi_uzenet=""):
    teljes_szkt = szallitasi_keret + banki_dij
    
    osszes_sulyozott_db = 0.0
    for s in adat_sorok:
        db = round(s['num'] * s['pieces'])
        suly = float(s.get('suly', s['price'] if s.get('penznem', 'EUR') == 'EUR' else 0.0))
        osszes_sulyozott_db += db * suly

    ma_str = magyar_most().strftime("%Y.%m.%d.")
    sorok = []
    if nyitasi_uzenet.strip():
        sorok.append(f"🕒 *{nyitasi_uzenet.strip()}*")
        sorok.append("")

    sorok.append(f"🌷 *FRISS ÁRLISTA ({ma_str})* 🌷")
    sorok.append("")

    nbsp = " "

    rendezett = sorted(adat_sorok, key=lambda x: str(x['name']).lower())
    for s in rendezett:
        db = round(s['num'] * s['pieces'])
        arfolyam_szorzo = eur_arfolyam if s.get('penznem', 'EUR') == 'EUR' else 1.0
        afa_szorzo = float(s.get('afa', 1.27))
        suly = float(s.get('suly', s['price'] if s.get('penznem', 'EUR') == 'EUR' else 0.0))

        beszer_brutto = round(s['price'] * arfolyam_szorzo * afa_szorzo)
        szall_egyseg = round((teljes_szkt / osszes_sulyozott_db) * suly) if osszes_sulyozott_db > 0 else 0
        szall_ar = beszer_brutto + szall_egyseg
        elad_ar = round(szall_ar * 1.3)

        ar_formazva = f"{elad_ar:,}".replace(",", nbsp)
        ar_blokk = f"   🏷️{nbsp}*{ar_formazva}{nbsp}Ft/db*"

        if mutassa_db:
            db_blokk = f"({db}{nbsp}db)"
            sorok.append(f"🌿 *{s['name']}* {db_blokk}")
        else:
            sorok.append(f"🌿 *{s['name']}*")
        sorok.append(ar_blokk)
        sorok.append("")

    sorok.append("📩 *Rendelésedet írd meg itt üzenetben!*")
    return "\n".join(sorok)

def general_excel(adat_sorok, eur_arfolyam, szallitasi_keret, banki_dij, sablon_file=None, korabbi_kat_df=None):
    if sablon_file is not None:
        wb = load_workbook(sablon_file, data_only=False)
        ws = wb.active
        for r in range(2, 500):
            for col in range(1, 22):
                cell = ws.cell(row=r, column=col)
                cell.value = None
                cell.fill = PatternFill(fill_type=None)
    else:
        wb = Workbook()
        ws = wb.active
        ws.title = "Kalkulacio"
        fejlecek = [
            "NumberOfUnits", "PiecesPerUnit", "Product Name", "All Pieces",
            "Potsize", "Súlyozás", "Length / ÁFA", "Price Value",
            "Beszer Ár (Bruttó)", "Ft ért", "SZ ktg / db", "Száll Ár",
            "Elad Ár (+30%)", "Product Name", "Fix Száll", "Száll/Fajta", "Haszon"
        ]
        ws.append(fejlecek)
        for cell in ws[1]:
            cell.font = Font(bold=True)

    ws["Q1"] = "Haszon"
    ws["Q1"].font = Font(bold=True)

    adat_sorok = sorted(adat_sorok, key=lambda x: str(x['name']).lower())
    forras_sorok_szama = len(adat_sorok) + 1
    sor_osszesen = forras_sorok_szama + 1
    sor_szkt = forras_sorok_szama + 2
    teljes_szallitasi_keret = szallitasi_keret + banki_dij

    sarga = PatternFill(start_color="FFFF99", end_color="FFFF99", fill_type="solid")
    zold = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
    kek = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")

    egesz_formatum = "#,##0"
    egesz_oszlopok = ["A", "B", "D", "E", "I", "J", "K", "L", "M", "O", "P", "Q"]

    for idx, sor in enumerate(adat_sorok):
        i = idx + 2
        arfolyam_szorzo = eur_arfolyam if sor.get('penznem', 'EUR') == 'EUR' else 1.0
        afa_szorzo = sor.get('afa', 1.27)
        suly = sor.get('suly', sor['price'] if sor.get('penznem', 'EUR') == 'EUR' else 0.0)

        ws[f"A{i}"] = round(sor['num'])
        ws[f"B{i}"] = round(sor['pieces'])
        ws[f"C{i}"] = sor['name']
        ws[f"N{i}"] = sor['name']
        ws[f"E{i}"] = sor.get('pot', 0)
        ws[f"F{i}"] = suly
        ws[f"G{i}"] = afa_szorzo
        ws[f"H{i}"] = sor['price']

        ws[f"D{i}"] = f"=A{i}*B{i}"
        ws[f"I{i}"] = f"=ROUND(H{i}*{arfolyam_szorzo}*G{i}, 0)"
        ws[f"J{i}"] = f"=ROUND(I{i}*D{i}, 0)"
        ws[f"K{i}"] = f'=ROUND(IF(LEN(O{i})>0,O{i},IF($O${sor_osszesen}>0,($O${sor_szkt}/$O${sor_osszesen})*F{i},0)), 0)'
        ws[f"L{i}"] = f"=ROUND(I{i}+K{i}, 0)"
        ws[f"M{i}"] = f"=ROUND(L{i}*1.3, 0)"
        ws[f"P{i}"] = f"=ROUND(K{i}*D{i}, 0)"
        ws[f"Q{i}"] = f"=ROUND((M{i}-L{i})*D{i}, 0)"

        ws[f"I{i}"].fill = sarga
        ws[f"L{i}"].fill = zold
        ws[f"M{i}"].fill = kek

        for oszlop in egesz_oszlopok:
            ws[f"{oszlop}{i}"].number_format = egesz_formatum
        if sor.get('penznem', 'EUR') == 'HUF':
            ws[f"H{i}"] = round(sor['price'])
            ws[f"H{i}"].number_format = egesz_formatum

    ws[f"B{sor_osszesen}"] = "Összesen:"
    ws[f"D{sor_osszesen}"] = f"=SUM(D2:D{forras_sorok_szama})"
    ws[f"J{sor_osszesen}"] = f"=SUM(J2:J{forras_sorok_szama})"
    ws[f"O{sor_osszesen}"] = f'=SUMPRODUCT((O2:O{forras_sorok_szama}="")*D2:D{forras_sorok_szama},F2:F{forras_sorok_szama})'
    ws[f"Q{sor_osszesen}"] = f"=SUM(Q2:Q{forras_sorok_szama})"

    ws[f"A{sor_szkt}"] = "SZKT"
    ws[f"D{sor_szkt}"] = round(teljes_szallitasi_keret)
    if banki_dij > 0:
        ws[f"E{sor_szkt}"] = f"(SZKT: {round(szallitasi_keret)} Ft + Bank: {round(banki_dij)} Ft)"
    ws[f"C{sor_szkt}"] = f"=ROUND(D{sor_szkt}/D{sor_osszesen}, 0)"
    ws[f"O{sor_szkt}"] = f'=ROUND(D{sor_szkt}-SUMPRODUCT(O2:O{forras_sorok_szama},D2:D{forras_sorok_szama}), 0)'

    for r_sum in [sor_osszesen, sor_szkt]:
        for oszlop in ["C", "D", "J", "O", "Q"]:
            ws[f"{oszlop}{r_sum}"].number_format = egesz_formatum

    ws_kat = wb.create_sheet(title="Kategoria_Osszesito")
    ws_kat.append(["Hónap", "Kategória", "Összes darabszám", "Bekerülési összérték (Ft)", "Tervezett haszon (Ft)"])
    for cell in ws_kat[1]:
        cell.font = Font(bold=True)

    aktualis_honap = magyar_most().strftime("%Y.%m")
    kat_osszesites = {}

    if korabbi_kat_df is not None and not korabbi_kat_df.empty:
        for _, r in korabbi_kat_df.iterrows():
            kat = str(r["Kategória"]).strip()
            kat_osszesites[kat] = {
                "db": int(r["Összes darabszám"]),
                "beker": int(r["Bekerülési összérték (Ft)"]),
                "haszon": int(r["Tervezett haszon (Ft)"])
            }

    for sor in adat_sorok:
        kat = sor.get("kategoria") or meghataroz_kategoria(sor['name'])
        db = round(sor['num'] * sor['pieces'])
        arfolyam_szorzo = eur_arfolyam if sor.get('penznem', 'EUR') == 'EUR' else 1.0
        brutto_egyseg = round(sor['price'] * arfolyam_szorzo * sor.get('afa', 1.27))
        beker = brutto_egyseg * db
        haszon = round(beker * 0.30)
        if kat not in kat_osszesites:
            kat_osszesites[kat] = {"db": 0, "beker": 0, "haszon": 0}
        kat_osszesites[kat]["db"] += db
        kat_osszesites[kat]["beker"] += beker
        kat_osszesites[kat]["haszon"] += haszon

    for r_idx, (kat, ertekek) in enumerate(sorted(kat_osszesites.items()), start=2):
        ws_kat.append([aktualis_honap, kat, int(ertekek["db"]), int(round(ertekek["beker"])), int(round(ertekek["haszon"]))])
        for c_idx in [3, 4, 5]:
            ws_kat.cell(row=r_idx, column=c_idx).number_format = egesz_formatum

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return output

def beolvas_tablazat_fajl(fajl):
    nev = fajl.name.lower()
    if nev.endswith(".csv") or nev.endswith(".tsv") or nev.endswith(".txt"):
        raw = fajl.getvalue()
        szoveg = None
        for enc in ["utf-8-sig", "utf-8", "cp1250", "latin2"]:
            try:
                szoveg = raw.decode(enc)
                break
            except Exception:
                continue
        if szoveg is None:
            szoveg = raw.decode("utf-8", errors="replace")

        elso_sor = szoveg.splitlines()[0] if szoveg.splitlines() else ""
        if elso_sor.count(";") >= elso_sor.count(",") and elso_sor.count(";") >= elso_sor.count("\t"):
            sep = ";"
        elif elso_sor.count("\t") > elso_sor.count(","):
            sep = "\t"
        else:
            sep = ","

        df = pd.read_csv(io.StringIO(szoveg), sep=sep)
        df.columns = [str(c).strip().lstrip("\ufeff") for c in df.columns]
        return df
    else:
        xl = pd.ExcelFile(fajl)
        lap = "Kategoria_Osszesito" if "Kategoria_Osszesito" in xl.sheet_names else xl.sheet_names[0]
        df = pd.read_excel(xl, sheet_name=lap)
        df.columns = [str(c).strip() for c in df.columns]
        return df

def keres_oszlop(df, kulcsszavak):
    for col in df.columns:
        c_low = str(col).lower().strip()
        for k in kulcsszavak:
            if c_low == k or k in c_low:
                return col
    return None

def beolvas_kategoria_osszesito(fajl):
    df = beolvas_tablazat_fajl(fajl)
    tetel_col = keres_oszlop(df, ["tétel", "tetel", "megnevezés", "megnevezes"])
    menny_col = keres_oszlop(df, ["mennyiség", "mennyiseg"])
    brutto_col = keres_oszlop(df, ["bruttó ár", "brutto ar", "bruttó", "brutto"])
    szamla_col = keres_oszlop(df, ["számlaszám", "szamlaszam"])

    if tetel_col is not None and menny_col is not None:
        if szamla_col is not None:
            df = df[df[szamla_col].notna()].copy()
        df = df[df[tetel_col].notna()].copy()
        df[tetel_col] = df[tetel_col].astype(str).str.strip()
        df = df[~df[tetel_col].str.lower().str.startswith("összesen")].copy()
        df = df[~df[tetel_col].str.lower().str.contains("transport|fuvardíj|szállítás", regex=True)].copy()

        df["Összes darabszám"] = df[menny_col].apply(szamra_konvertal).round().astype(int)
        df["Bekerülési összérték (Ft)"] = df[brutto_col].apply(szamra_konvertal).round().astype(int) if brutto_col else 0
        df["Tervezett haszon (Ft)"] = (df["Bekerülési összérték (Ft)"] * 0.30).round().astype(int)
        df["Kategória"] = df[tetel_col].apply(meghataroz_kategoria)
        return df.groupby("Kategória", as_index=False)[["Összes darabszám", "Bekerülési összérték (Ft)", "Tervezett haszon (Ft)"]].sum()

    oszlop_map = {}
    for col in df.columns:
        c_low = str(col).lower()
        if "kateg" in c_low:
            oszlop_map[col] = "Kategória"
        elif "darab" in c_low or "db" in c_low or "menny" in c_low:
            oszlop_map[col] = "Összes darabszám"
        elif "beker" in c_low:
            oszlop_map[col] = "Bekerülési összérték (Ft)"
        elif "haszon" in c_low:
            oszlop_map[col] = "Tervezett haszon (Ft)"
    df = df.rename(columns=oszlop_map)
    for k_col in ["Összes darabszám", "Bekerülési összérték (Ft)", "Tervezett haszon (Ft)"]:
        if k_col not in df.columns:
            df[k_col] = 0
        df[k_col] = pd.to_numeric(df[k_col], errors="coerce").fillna(0).astype(int)
    df = df[df["Kategória"].notna()].copy()
    df["Kategória"] = df["Kategória"].astype(str).str.strip()
    df = df[~df["Kategória"].str.lower().isin(["összesen", "összesen:", "nan", ""])]
    return df.groupby("Kategória", as_index=False)[["Összes darabszám", "Bekerülési összérték (Ft)", "Tervezett haszon (Ft)"]].sum()

def beolvas_szamlazz_hu_export(fajl):
    """Kezeli mind a tételes exportot (van Tétel/Mennyiség), mind a számla-összesítő exportot (nincs Tétel, csak Bruttó)."""
    df = beolvas_tablazat_fajl(fajl)
    szamla_col = keres_oszlop(df, ["számlaszám", "szamlaszam"])
    tetel_col = keres_oszlop(df, ["tétel", "tetel"])
    menny_col = keres_oszlop(df, ["mennyiség", "mennyiseg"])
    brutto_col = keres_oszlop(df, ["bruttó ár", "brutto ar", "bruttó", "brutto"])

    if szamla_col is not None:
        df = df[df[szamla_col].notna()].copy()
        df = df[~df[szamla_col].astype(str).str.lower().str.contains("összesen")].copy()

    # Ha tételes export (van Tétel oszlop)
    if tetel_col is not None:
        df = df[df[tetel_col].notna()].copy()
        df[tetel_col] = df[tetel_col].astype(str).str.strip()
        df = df[~df[tetel_col].str.lower().str.startswith("összesen")].copy()

        df["Eladott_db"] = df[menny_col].apply(szamra_konvertal) if menny_col else 0
        df["Brutto_ar_Ft"] = df[brutto_col].apply(szamra_konvertal) if brutto_col else 0
        df["Kategória"] = df[tetel_col].apply(meghataroz_kategoria)

        osszesitett = df.groupby("Kategória", as_index=False).agg(
            Eladott_db=("Eladott_db", "sum"),
            Eladasi_bevetel_Ft=("Brutto_ar_Ft", "sum")
        )
        osszesitett["Eladott_db"] = osszesitett["Eladott_db"].round().astype(int)
        osszesitett["Eladasi_bevetel_Ft"] = osszesitett["Eladasi_bevetel_Ft"].round().astype(int)
        return osszesitett

    # Ha számla-összesítő export (nincs Tétel oszlop, csak Bruttó végösszeg)
    if brutto_col is not None:
        osszes_brutto = int(round(df[brutto_col].apply(szamra_konvertal).sum()))
        return pd.DataFrame([{
            "Kategória": "Összes kimenő számla",
            "Eladott_db": 0,
            "Eladasi_bevetel_Ft": osszes_brutto
        }])

    raise ValueError(f"Nem található sem 'Tétel', sem 'Bruttó' oszlop! Talált oszlopok: {', '.join(df.columns)}")

def beolvas_bejovo_szamlalista(fajl):
    df = beolvas_tablazat_fajl(fajl)
    szamla_col = keres_oszlop(df, ["számlaszám", "szamlaszam"])
    kiallito_col = keres_oszlop(df, ["kiállító", "kiallito", "partner", "eladó", "elado"])
    netto_col = keres_oszlop(df, ["nettó", "netto"])
    brutto_col = keres_oszlop(df, ["bruttó", "brutto"])
    datum_col = keres_oszlop(df, ["teljesítés", "teljesites", "kelt"])

    if kiallito_col is None or szamla_col is None:
        raise ValueError(f"Nem ismerhető fel a Bejövő számlák lista! Talált oszlopok: {', '.join(df.columns)}")

    df = df[df[szamla_col].notna() & df[kiallito_col].notna()].copy()
    df["Számlaszám"] = df[szamla_col].astype(str).str.strip()
    df["Kiállító"] = df[kiallito_col].astype(str).str.strip()
    df = df[~df["Számlaszám"].str.lower().str.contains("összesen")].copy()

    df["Nettó_Ft"] = df[netto_col].apply(szamra_konvertal).round().astype(int) if netto_col else 0
    df["Bruttó_Ft"] = df[brutto_col].apply(szamra_konvertal).round().astype(int) if brutto_col else 0
    df["Dátum"] = df[datum_col].astype(str) if datum_col else ""

    def tipus_besorolas(kiallito):
        k_low = kiallito.lower()
        for szo in NEM_NOVENY_CEGEK:
            if szo in k_low:
                return "Egyéb költség (Üzemanyag / Útdíj / Rezsi)"
        return "🌿 Növény / Kertészeti beszállító"

    df["Típus_kat"] = df["Kiállító"].apply(tipus_besorolas)
    return df[["Dátum", "Számlaszám", "Kiállító", "Típus_kat", "Nettó_Ft", "Bruttó_Ft"]]

# === ALKALMAZÁS FELÜLET ===
st.title("🌷 Virág Rendelés & Készlet App")

if "osszes_tetel" not in st.session_state:
    st.session_state["osszes_tetel"] = []
if "feldolgozott_fajlok" not in st.session_state:
    st.session_state["feldolgozott_fajlok"] = set()
if "alap_szkt" not in st.session_state:
    st.session_state["alap_szkt"] = 0

with st.sidebar:
    st.header("⚙️ Beállítások")
    gemini_kulcs = st.text_input(
        "Google Gemini API kulcs (a számlafotókhoz):",
        type="password",
        value=os.environ.get("GEMINI_API_KEY", ""),
        help="Ingyenesen kérhető a Google AI Studio (aistudio.google.com) oldalon."
    )
    sablon_feltoltve = st.file_uploader("Saját sablon.xlsx (opcionális)", type=["xlsx"])

fo_mod = st.radio(
    "Válassz funkciót:",
    [
        "📦 Napi Kalkuláció & Viber",
        "📊 Készlet & Eladás Összevetés",
        "🧾 Bejövő Számla Ellenőrző"
    ],
    horizontal=True
)

st.divider()

# ==============================================================================
# 1. FŐ MÓD: NAPI KALKULÁCIÓ + GÖNGYÖLÍTETT KATEGÓRIA ÖSSZESÍTŐ
# ==============================================================================
if fo_mod == "📦 Napi Kalkuláció & Viber":
    st.subheader("1. Napi CIB EUR Árfolyam")
    if "cib_fx" not in st.session_state:
        with st.spinner("CIB Lakossági deviza eladási árfolyam lekérése..."):
            fx = leker_cib_tipus_eladasi("FX")
            st.session_state["cib_fx"] = fx if fx else 378.0

    eur_arfolyam = st.number_input("CIB EUR Eladási árfolyam (Ft)", value=float(st.session_state["cib_fx"]), step=0.1, format="%.2f")

    st.subheader("2. Számlák és Listák Hozzáadása")
    tab1, tab2, tab3 = st.tabs(["📁 Külföldi XLS / XLSX egyesítés", "📸 Számlafotó beolvasása (AI)", "✍️ Kézi tétel hozzáadása"])

    with tab1:
        xls_fajlok = st.file_uploader("Válassz ki egy vagy több XLS/XLSX fájlt", type=["xls", "xlsx"], accept_multiple_files=True)
        if st.button("XLS tételek beolvasása a listába", type="primary") and xls_fajlok:
            transport_eur = 0.0
            uj_db = 0
            kihagyott_fajlok = []
            for f in xls_fajlok:
                fajl_azonosito = f"{f.name}_{f.size}"
                if fajl_azonosito in st.session_state["feldolgozott_fajlok"]:
                    kihagyott_fajlok.append(f.name)
                    continue

                df = pd.read_excel(f, sheet_name=0, header=None)
                fejlec = []
                fejlec_idx = 0
                for r_idx in range(min(5, len(df))):
                    sor_szov = [str(c).strip() for c in df.iloc[r_idx]]
                    if "Product Name" in sor_szov or "Price Value" in sor_szov:
                        fejlec = sor_szov
                        fejlec_idx = r_idx
                        break
                if not fejlec:
                    fejlec = [str(c).strip() for c in df.iloc[0]]

                def get_idx(name):
                    return fejlec.index(name) if name in fejlec else None

                i_num = get_idx("NumberOfUnits")
                i_pieces = get_idx("PiecesPerUnit")
                i_name = get_idx("Product Name")
                i_pot = get_idx("Potsize")
                i_price = get_idx("Price Value")

                for i in range(fejlec_idx + 1, len(df)):
                    if i_name is not None and pd.isna(df.iloc[i, i_name]):
                        continue
                    nev = str(df.iloc[i, i_name]).strip()
                    num = szamra_konvertal(df.iloc[i, i_num]) if i_num is not None else 1.0
                    pieces = szamra_konvertal(df.iloc[i, i_pieces]) if i_pieces is not None else 1.0
                    ar = szamra_konvertal(df.iloc[i, i_price]) if i_price is not None else 0.0

                    if "transport" in nev.lower():
                        transport_eur += (num * pieces) * ar
                        continue

                    st.session_state["osszes_tetel"].append({
                        "num": num,
                        "pieces": pieces,
                        "name": nev,
                        "pot": df.iloc[i, i_pot] if i_pot is not None and pd.notna(df.iloc[i, i_pot]) else 0,
                        "price": ar,
                        "penznem": "EUR",
                        "afa": 1.27,
                        "suly": ar,
                        "kategoria": meghataroz_kategoria(nev)
                    })
                    uj_db += 1
                st.session_state["feldolgozott_fajlok"].add(fajl_azonosito)

            if kihagyott_fajlok:
                st.warning(f"Ezek a fájlok már be voltak olvasva, ezért nem dupláztam őket: {', '.join(kihagyott_fajlok)}")
            if transport_eur > 0:
                kalk_szkt = int(round(transport_eur * eur_arfolyam))
                st.session_state["alap_szkt"] += kalk_szkt
                st.info(f"Talált Transport tétel ({transport_eur:g} EUR = {kalk_szkt:,} Ft) automatikusan hozzáadva lent a Szállítási költséghez!")
            if uj_db > 0:
                st.success(f"{uj_db} új külföldi tétel hozzáadva!")

    with tab2:
        kepek = st.file_uploader("Fotózd le vagy töltsd fel a számlákat", type=["jpg", "jpeg", "png", "webp"], accept_multiple_files=True)
        if st.button("Számlafotók kiolvasása", type="primary"):
            if not gemini_kulcs:
                st.error("Add meg a Google Gemini API kulcsodat a bal oldali menüben (⚙️ Beállítások)!")
            elif not kepek:
                st.warning("Tölts fel legalább egy képet!")
            else:
                uj_kepek = []
                kihagyott_kepek = []
                for k in kepek:
                    k_id = f"{k.name}_{k.size}"
                    if k_id in st.session_state["feldolgozott_fajlok"]:
                        kihagyott_kepek.append(k.name)
                    else:
                        uj_kepek.append((k, k_id))

                if kihagyott_kepek:
                    st.warning(f"Ezek a fotók már ki voltak olvasva, nem dupláztam őket: {', '.join(kihagyott_kepek)}")

                if uj_kepek:
                    with st.spinner("Számlák elemzése és tételek kinyerése..."):
                        try:
                            pil_kepek = [Image.open(k[0]) for k in uj_kepek]
                            kinyert = ai_szamla_beolvasas(gemini_kulcs, pil_kepek)
                            for t in kinyert:
                                nev = str(t.get("Terméknév", "Ismeretlen")).replace("\n", " ").strip()
                                menny = float(t.get("Mennyiség", 1))
                                ar = float(t.get("Egységár", 0))
                                penz = t.get("Pénznem", "HUF")
                                if "transport" in nev.lower():
                                    szkt_plusz = int(round(menny * ar * (eur_arfolyam if penz == "EUR" else 1.0)))
                                    st.session_state["alap_szkt"] += szkt_plusz
                                    continue
                                st.session_state["osszes_tetel"].append({
                                    "num": menny,
                                    "pieces": 1.0,
                                    "name": nev,
                                    "pot": 0,
                                    "price": ar,
                                    "penznem": penz,
                                    "afa": float(t.get("ÁFA_szorzó", 1.27)),
                                    "suly": ar if penz == "EUR" else 0.0,
                                    "kategoria": meghataroz_kategoria(nev)
                                })
                            for _, k_id in uj_kepek:
                                st.session_state["feldolgozott_fajlok"].add(k_id)
                            st.success(f"{len(kinyert)} tétel sikeresen kiolvasva a fotókról!")
                        except Exception as e:
                            st.error(f"Hiba a képbeolvasásnál: {e}")

    with tab3:
        c_nev, c_db, c_ar, c_penz, c_afa = st.columns([3, 1, 2, 1, 1])
        with c_nev:
            k_nev = st.text_input("Terméknév (pl. Cymbidium)")
        with c_db:
            k_db = st.number_input("Darab", min_value=1, value=1)
        with c_ar:
            k_ar = st.number_input("Egységár", min_value=0.0, value=0.0)
        with c_penz:
            k_penz = st.selectbox("Pénznem", ["HUF", "EUR"])
        with c_afa:
            k_afa = st.selectbox("ÁFA szorzó", [1.27, 1.0])
        if st.button("Tétel hozzáadása") and k_nev:
            st.session_state["osszes_tetel"].append({
                "num": float(k_db),
                "pieces": 1.0,
                "name": k_nev,
                "pot": 0,
                "price": float(k_ar),
                "penznem": k_penz,
                "afa": float(k_afa),
                "suly": float(k_ar) if k_penz == "EUR" else 0.0,
                "kategoria": meghataroz_kategoria(k_nev)
            })
            st.success(f"{k_nev} hozzáadva!")

    if st.session_state["osszes_tetel"]:
        st.divider()
        st.subheader("3. Szállítási költség (SZKT) és Banki díj")
        col_sz1, col_sz2 = st.columns(2)
        with col_sz1:
            alap_szkt = st.number_input(
                "Szállítási költség - SZKT (Ft)",
                value=int(st.session_state["alap_szkt"]),
                step=1000
            )
            st.session_state["alap_szkt"] = alap_szkt
        with col_sz2:
            banki_dij = st.number_input("Banki átutalási díj (Ft)", value=0, step=500)

        st.subheader("4. Összesített Lista & Kategória Ellenőrzés")
        df_lista = pd.DataFrame(st.session_state["osszes_tetel"])
        szerkesztett_df = st.data_editor(
            df_lista[["name", "kategoria", "num", "pieces", "price", "penznem", "afa", "suly"]],
            num_rows="dynamic",
            width="stretch"
        )

        vegleges_sorok = szerkesztett_df.to_dict(orient="records")

        with st.expander("➕ Korábbi havi Kategória Összesítő hozzáfűzése (opcionális)"):
            st.caption("Ha már van egy korábbi kalkulációs Excel fájlod ebből a hónapból, töltsd fel ide, és a program hozzáadja az új tételeket a meglévő havi összesítőhöz!")
            korabbi_excel_file = st.file_uploader("Előző virag_kalkulacio_...xlsx feltöltése", type=["xlsx"], key="korabbi_kat_up")
            korabbi_kat_df = None
            if korabbi_excel_file is not None:
                try:
                    korabbi_kat_df = beolvas_kategoria_osszesito(korabbi_excel_file)
                    st.success(f"Sikeresen betöltve {len(korabbi_kat_df)} korábbi kategória! A letöltött Excelben már összeadva fog szerepelni.")
                except Exception as e:
                    st.error(f"Nem sikerült beolvasni a korábbi összesítőt: {e}")

        st.subheader("📲 Viber Árlista Küldése a Csoportba")
        nyitasi_idopont = kerekített_nyitasi_idopont()
        alap_nyitasi_szoveg = f"Sziasztok! Ma {nyitasi_idopont}-tól leszünk nyitva!"

        col_opt1, col_opt2 = st.columns(2)
        with col_opt1:
            mutassa_db = st.checkbox("Darabszámok (készlet) is látszódjanak", value=True)
        with col_opt2:
            kuld_nyitast = st.checkbox(f"Nyitási üzenet hozzáadása ({nyitasi_idopont}-tól)", value=False)

        nyitasi_szoveg_vegso = ""
        if kuld_nyitast:
            nyitasi_szoveg_vegso = st.text_input(
                "Nyitási köszöntő (igény szerint átírható):",
                value=alap_nyitasi_szoveg
            )

        alap_viber_szoveg = general_viber_szoveg(
            vegleges_sorok,
            eur_arfolyam,
            alap_szkt,
            banki_dij,
            mutassa_db=mutassa_db,
            nyitasi_uzenet=nyitasi_szoveg_vegso if kuld_nyitast else ""
        )

        if st.session_state.get("utolso_alap_viber") != alap_viber_szoveg:
            st.session_state["viber_egyedi_szoveg"] = alap_viber_szoveg
            st.session_state["utolso_alap_viber"] = alap_viber_szoveg
            st.session_state["viber_editor"] = alap_viber_szoveg

        st.code(st.session_state["viber_egyedi_szoveg"], language=None)

        with st.expander("✏️ Árlista szövegének módosítása küldés előtt"):
            vegso_viber_szoveg = st.text_area(
                "Szöveg szerkesztése:",
                value=st.session_state["viber_egyedi_szoveg"],
                height=200,
                key="viber_editor",
                label_visibility="collapsed"
            )
            if st.button("✅ Módosítások alkalmazása", type="secondary", width="stretch"):
                st.session_state["viber_egyedi_szoveg"] = vegso_viber_szoveg
                st.rerun()

        viber_link = f"viber://forward?text={urllib.parse.quote(' ')}"
        st.link_button(
            label="🟣 Megnyitás Viberben (Csoport kiválasztása)",
            url=viber_link,
            type="primary",
            width="stretch"
        )

        st.subheader("📊 Havi Kategória Összesítő (Előnézet)")
        szerkesztett_df["Ossz_db"] = (szerkesztett_df["num"] * szerkesztett_df["pieces"]).round().astype(int)
        szerkesztett_df["Beker_Ft"] = szerkesztett_df.apply(
            lambda r: round(r["price"] * (eur_arfolyam if r["penznem"] == "EUR" else 1.0) * r["afa"]) * r["Ossz_db"], axis=1
        ).astype(int)
        kat_tabla = szerkesztett_df.groupby("kategoria", as_index=False).agg(
            Darabszam=("Ossz_db", "sum"),
            Bekerulesi_Ertek_Ft=("Beker_Ft", "sum")
        )
        kat_tabla["Becsult_Haszon_30_szazalek"] = (kat_tabla["Bekerulesi_Ertek_Ft"] * 0.30).round().astype(int)
        st.dataframe(kat_tabla, width="stretch")

        col_dl, col_clr = st.columns([2, 1])
        with col_dl:
            excel_bytes = general_excel(vegleges_sorok, eur_arfolyam, alap_szkt, banki_dij, sablon_feltoltve, korabbi_kat_df=korabbi_kat_df)
            st.download_button(
                label="📥 Kész Excel letöltése (Kalkuláció + Kategória összesítő)",
                data=excel_bytes,
                file_name=f"virag_kalkulacio_{magyar_most().strftime('%Y_%m_%d')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                type="secondary",
                width="stretch"
            )
        with col_clr:
            if st.button("🗑️ Új lista indítása (Törlés)", width="stretch"):
                st.session_state["osszes_tetel"] = []
                st.session_state["feldolgozott_fajlok"] = set()
                st.session_state["alap_szkt"] = 0
                st.rerun()

# ==============================================================================
# 2. FŐ MÓD: HAVI BESZERZÉS ÉS SZÁMLÁZZ.HU ELADÁSOK ÖSSZEVETÉSE (SZABAD KÉSZLET)
# ==============================================================================
elif fo_mod == "📊 Készlet & Eladás Összevetés":
    st.subheader("📊 Havi Készlet & Számlázz.hu Eladások Összevetése")
    st.info("Töltsd fel a havi **Kategória Összesítő** Excel fájl(oka)t (vagy a Számlázz.hu tételes bejövő exportot) és a **Számlázz.hu kimenő eladási exportot**, és a program kiszámolja kategóriánként, mennyi szabad készlet maradt!")

    col_up1, col_up2 = st.columns(2)
    with col_up1:
        beszer_fajlok = st.file_uploader(
            "1️⃣ Beszerzési Kategória Összesítő(k) vagy Tételes Bejövő Export",
            type=["xlsx", "xls", "csv"],
            accept_multiple_files=True,
            help="Többet is kijelölhetsz egyszerre (pl. heti kalkulációs Excel + Számlázz.hu tételes bejövő CSV/XLS)!"
        )
    with col_up2:
        eladas_fajl = st.file_uploader(
            "2️⃣ Számlázz.hu Havi Kimenő Eladási Export (.csv / .xls / .xlsx)",
            type=["csv", "xls", "xlsx"]
        )

    if beszer_fajlok and eladas_fajl:
        try:
            beszer_listak = [beolvas_kategoria_osszesito(f) for f in beszer_fajlok]
            osszes_beszer = pd.concat(beszer_listak, ignore_index=True)
            osszes_beszer = osszes_beszer.groupby("Kategória", as_index=False)["Összes darabszám"].sum()
            osszes_beszer = osszes_beszer.rename(columns={"Összes darabszám": "Beszerzett_db"})

            eladas_df = beolvas_szamlazz_hu_export(eladas_fajl)

            osszevetes = pd.merge(osszes_beszer, eladas_df, on="Kategória", how="outer").fillna(0)
            osszevetes["Beszerzett_db"] = osszevetes["Beszerzett_db"].astype(int)
            osszevetes["Eladott_db"] = osszevetes["Eladott_db"].astype(int)
            osszevetes["Eladasi_bevetel_Ft"] = osszevetes["Eladasi_bevetel_Ft"].astype(int)
            osszevetes["Szabad_keszlet_db"] = osszevetes["Beszerzett_db"] - osszevetes["Eladott_db"]

            osszevetes = osszevetes.sort_values(by="Kategória").reset_index(drop=True)

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Összes beszerzett", f"{osszevetes['Beszerzett_db'].sum():,} db".replace(",", " "))
            m2.metric("Összes eladott", f"{osszevetes['Eladott_db'].sum():,} db".replace(",", " "))
            m3.metric("Szabad készlet", f"{osszevetes['Szabad_keszlet_db'].sum():,} db".replace(",", " "))
            m4.metric("Eladási bevétel", f"{osszevetes['Eladasi_bevetel_Ft'].sum():,} Ft".replace(",", " "))

            st.subheader("📋 Kategóriánkénti Készlet és Eladás Táblázat")
            megjelenitendo = osszevetes[["Kategória", "Beszerzett_db", "Eladott_db", "Szabad_keszlet_db", "Eladasi_bevetel_Ft"]].rename(columns={
                "Beszerzett_db": "Beszerzett (db)",
                "Eladott_db": "Eladott (db)",
                "Szabad_keszlet_db": "Szabad készlet (db)",
                "Eladasi_bevetel_Ft": "Eladási bevétel (Ft)"
            })
            st.dataframe(megjelenitendo, width="stretch")

            csak_szabad = megjelenitendo[megjelenitendo["Szabad készlet (db)"] > 0]
            if not csak_szabad.empty:
                st.subheader("🟢 Még szabadon lévő készlet (ahol > 0 db maradt)")
                st.dataframe(csak_szabad[["Kategória", "Beszerzett (db)", "Eladott (db)", "Szabad készlet (db)"]], width="stretch")

            wb_keszlet = Workbook()
            ws_k = wb_keszlet.active
            ws_k.title = "Szabad_Keszlet"
            ws_k.append(["Kategória", "Beszerzett (db)", "Eladott (db)", "Szabad készlet (db)", "Eladási bevétel (Ft)"])
            for cell in ws_k[1]:
                cell.font = Font(bold=True)

            zold_keszlet = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
            piros_keszlet = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")

            for idx, r in osszevetes.iterrows():
                sor_szam = idx + 2
                ws_k.append([
                    r["Kategória"],
                    int(r["Beszerzett_db"]),
                    int(r["Eladott_db"]),
                    f"=B{sor_szam}-C{sor_szam}",
                    int(r["Eladasi_bevetel_Ft"])
                ])
                for c_i in [2, 3, 4, 5]:
                    ws_k.cell(row=sor_szam, column=c_i).number_format = "#,##0"
                if r["Szabad_keszlet_db"] > 0:
                    ws_k.cell(row=sor_szam, column=4).fill = zold_keszlet
                elif r["Szabad_keszlet_db"] < 0:
                    ws_k.cell(row=sor_szam, column=4).fill = piros_keszlet

            utolso_sor = len(osszevetes) + 2
            ws_k.append([
                "ÖSSZESEN:",
                f"=SUM(B2:B{utolso_sor-1})",
                f"=SUM(C2:C{utolso_sor-1})",
                f"=SUM(D2:D{utolso_sor-1})",
                f"=SUM(E2:E{utolso_sor-1})"
            ])
            for c_i in range(1, 6):
                ws_k.cell(row=utolso_sor, column=c_i).font = Font(bold=True)
                if c_i >= 2:
                    ws_k.cell(row=utolso_sor, column=c_i).number_format = "#,##0"

            out_keszlet = io.BytesIO()
            wb_keszlet.save(out_keszlet)
            out_keszlet.seek(0)

            st.download_button(
                label="📥 Szabad Készlet & Havi Összevetés letöltése (.xlsx)",
                data=out_keszlet,
                file_name=f"szabad_keszlet_osszevetes_{magyar_most().strftime('%Y_%m_%d')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                type="primary",
                width="stretch"
            )

        except Exception as e:
            st.error(f"Hiba történt az összevetés során: {e}")

# ==============================================================================
# 3. FŐ MÓD: BEJÖVŐ SZÁMLÁK ELLENŐRZÉSE ÉS PÉNZÜGYI MÉRLEG
# ==============================================================================
else:
    st.subheader("🧾 Bejövő Számlák Ellenőrző & Havi Pénzügyi Mérleg")
    st.info("Töltsd fel a Számlázz.hu **Bejövő számlák** exportját, és opcionálisan a **Kimenő számlák** exportot: a program kiszűri az útdíjat, telefont, üzemanyagot, kilistázza a valódi növényszámlákat pipálható formában, és összeveti a havi kiadásokat a bevételekkel!")

    col_b1, col_b2 = st.columns(2)
    with col_b1:
        bejovo_alap_fajl = st.file_uploader("1️⃣ Számlázz.hu Bejövő Számlák Lista (.csv / .xls / .xlsx)", type=["csv", "xls", "xlsx"], key="bejovo_check")
    with col_b2:
        kimeno_penzugyi_fajl = st.file_uploader("2️⃣ Számlázz.hu Kimenő Számlák Lista (opcionális pénzügyi mérleghez)", type=["csv", "xls", "xlsx"], key="kimeno_check")

    if bejovo_alap_fajl:
        try:
            bejovo_df = beolvas_bejovo_szamlalista(bejovo_alap_fajl)
            noveny_szamlak = bejovo_df[bejovo_df["Típus_kat"].str.startswith("🌿")].copy()
            egyeb_szamlak = bejovo_df[~bejovo_df["Típus_kat"].str.startswith("🌿")].copy()

            c1, c2, c3 = st.columns(3)
            c1.metric("Növényszámlák száma", f"{len(noveny_szamlak)} db")
            c2.metric("Növénybeszerzés (Bruttó)", f"{noveny_szamlak['Bruttó_Ft'].sum():,} Ft".replace(",", " "))
            c3.metric("Rezsi / Útdíj / Fuvar (Bruttó)", f"{egyeb_szamlak['Bruttó_Ft'].sum():,} Ft".replace(",", " "))

            if kimeno_penzugyi_fajl:
                kimeno_df = beolvas_szamlazz_hu_export(kimeno_penzugyi_fajl)
                osszes_bevetel_brutto = int(kimeno_df["Eladasi_bevetel_Ft"].sum())
                osszes_kiadas_brutto = int(bejovo_df["Bruttó_Ft"].sum())
                egyenleg_brutto = osszes_bevetel_brutto - osszes_kiadas_brutto

                st.subheader("💰 Havi Pénzügyi Mérleg (Kimenő bevétel vs. Bejövő számlák)")
                p1, p2, p3 = st.columns(3)
                p1.metric("Kimenő számlázott bevétel (Bruttó)", f"{osszes_bevetel_brutto:,} Ft".replace(",", " "))
                p2.metric("Összes bejövő számla (Bruttó)", f"{osszes_kiadas_brutto:,} Ft".replace(",", " "))
                p3.metric("Bruttó pénzforgalmi egyenleg", f"{egyenleg_brutto:,} Ft".replace(",", " "))

            st.subheader("🌿 Feldolgozandó Növény- és Kertészeti Számlák (Pipálható ellenőrző)")
            st.caption("Pipáld ki, amelyik számlát már beolvastad a Kategória Összesítőbe (fotóval vagy XLS-sel), így pontosan látod, melyik hiányzik még!")
            noveny_szamlak.insert(0, "Feldolgozva", False)
            st.data_editor(
                noveny_szamlak[["Feldolgozva", "Dátum", "Számlaszám", "Kiállító", "Nettó_Ft", "Bruttó_Ft"]],
                width="stretch",
                disabled=["Dátum", "Számlaszám", "Kiállító", "Nettó_Ft", "Bruttó_Ft"]
            )

            if not egyeb_szamlak.empty:
                with st.expander(f"🚛 Kiszűrt egyéb költségszámlák megtekintése ({len(egyeb_szamlak)} db)"):
                    st.dataframe(egyeb_szamlak[["Dátum", "Számlaszám", "Kiállító", "Nettó_Ft", "Bruttó_Ft"]], width="stretch")

        except Exception as e:
            st.error(f"Hiba a bejövő számlák elemzésénél: {e}")
