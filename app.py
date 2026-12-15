import io
import os
import re
import json
import urllib.parse
from datetime import datetime, timedelta
import urllib.request
import xml.etree.ElementTree as ET

import streamlit as st
import streamlit.components.v1 as components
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

# === KATEGÓRIA SZÓTÁR (AUTOMATIKUS CSOPORTOSÍTÁS) ===
KATEGORIA_SZOTAR = {
    "phalaenopsis": "Orchidea",
    "orchi": "Orchidea",
    "cymbidium": "Orchidea",
    "dendrobium": "Orchidea",
    "angel": "Orchidea",
    "schlumbergera": "Schlumbergera (Karácsonyi kaktusz)",
    "karácsonyi": "Schlumbergera (Karácsonyi kaktusz)",
    "hyacint": "Hyacint (Jácint)",
    "jácint": "Hyacint (Jácint)",
    "kalanchoe": "Korallvirág",
    "kalandiva": "Korallvirág",
    "korall": "Korallvirág",
    "rosa": "Rózsa",
    "rózsa": "Rózsa",
    "cyclamen": "Ciklámen",
    "ciklámen": "Ciklámen",
    "ciki": "Ciklámen",
    "anthurium": "Anthurium (Flamingóvirág)",
    "flamingo": "Anthurium (Flamingóvirág)",
    "ant ": "Anthurium (Flamingóvirág)",
    "spathiphyllum": "Spathiphyllum (Vitorlavirág)",
    "spathy": "Spathiphyllum (Vitorlavirág)",
    "picea": "Fenyő / Örökzöld",
    "chamaecyparis": "Fenyő / Örökzöld",
    "araucaria": "Fenyő / Örökzöld",
    "sansevieria": "Zöldnövény",
    "sansaveria": "Zöldnövény",
    "zamioculcas": "Zöldnövény",
    "tálas": "Összeültetés / Dekor",
    "glitter": "Összeültetés / Dekor",
    "fali": "Összeültetés / Dekor",
}

def meghataroz_kategoria(nev):
    nev_kis = str(nev).lower()
    for kulcsszo, kat in KATEGORIA_SZOTAR.items():
        if kulcsszo in nev_kis:
            return kat
    return "Egyéb növény"

def leker_cib_tipus_eladasi(tipus):
    try:
        ma = datetime.now()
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
    szoveg = str(ertek).strip().replace(",", ".")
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
        "Megjegyzés": "pl. beszállító neve vagy 15% kedvezmény már levonva"
      }
    ]
    Szabályok:
    - Ha kedvezmény van a számlán, már a kedvezménnyel csökkentett egységárat írd be!
    - Ha nettó az egységár a számlán, az ÁFA_szorzó legyen 1.27 (vagy a számlán szereplő ÁFA kulcs szerint). Ha már bruttó az ár (pl. kézzel írott jegyzet), az ÁFA_szorzó legyen 1.0!
    - Ha fuvardíj / Transport szerepel, azt is vedd fel tételként "Transport" néven!
    """
    tartalom = [prompt]
    for img in kepek_lista:
        tartalom.append(img)

    modellek = ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-2.0-flash"]
    utolso_hiba = None
    valasz = None
    for m_nev in modellek:
        try:
            model = genai.GenerativeModel(m_nev)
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
    return json.loads(szoveg)

def general_viber_szoveg(adat_sorok, eur_arfolyam, szallitasi_keret, banki_dij, mutassa_db=True):
    teljes_szkt = szallitasi_keret + banki_dij
    osszes_sulyozott_db = 0.0
    for s in adat_sorok:
        db = round(s['num'] * s['pieces'])
        suly = s.get('suly', s['price'] if s.get('penznem', 'EUR') == 'EUR' else 0.0)
        osszes_sulyozott_db += db * suly

    ma_str = datetime.now().strftime("%Y.%m.%d.")
    sorok = [f"🌷 *Friss árlista ({ma_str})* 🌷", ""]

    rendezett = sorted(adat_sorok, key=lambda x: str(x['name']).lower())
    for s in rendezett:
        db = round(s['num'] * s['pieces'])
        arfolyam_szorzo = eur_arfolyam if s.get('penznem', 'EUR') == 'EUR' else 1.0
        afa_szorzo = s.get('afa', 1.27)
        suly = s.get('suly', s['price'] if s.get('penznem', 'EUR') == 'EUR' else 0.0)

        beszer_brutto = round(s['price'] * arfolyam_szorzo * afa_szorzo)
        szall_egyseg = round((teljes_szkt / osszes_sulyozott_db) * suly) if osszes_sulyozott_db > 0 else 0
        szall_ar = beszer_brutto + szall_egyseg
        elad_ar = round(szall_ar * 1.3)

        ar_formazva = f"{elad_ar:,}".replace(",", " ")
        if mutassa_db:
            sorok.append(f"• *{s['name']}* ({db} db) – *{ar_formazva} Ft/db*")
        else:
            sorok.append(f"• *{s['name']}* – *{ar_formazva} Ft/db*")

    sorok.append("")
    sorok.append("📩 Rendelésedet írd meg itt üzenetben!")
    return "\n".join(sorok)

def general_excel(adat_sorok, eur_arfolyam, szallitasi_keret, banki_dij, sablon_file=None):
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

    # 2. MUNKALAP: HAVI KATEGÓRIA ÖSSZESÍTŐ
    ws_kat = wb.create_sheet(title="Kategoria_Osszesito")
    ws_kat.append(["Hónap", "Kategória", "Összes darabszám", "Bekerülési összérték (Ft)", "Tervezett haszon (Ft)"])
    for cell in ws_kat[1]:
        cell.font = Font(bold=True)

    aktualis_honap = datetime.now().strftime("%Y.%m")
    kat_osszesites = {}
    for sor in adat_sorok:
        kat = meghataroz_kategoria(sor['name'])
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

# 1. LÉPÉS: CIB ÁRFOLYAM
st.subheader("1. Napi CIB EUR Árfolyam")
if "cib_fx" not in st.session_state:
    with st.spinner("CIB Lakossági deviza eladási árfolyam lekérése..."):
        fx = leker_cib_tipus_eladasi("FX")
        st.session_state["cib_fx"] = fx if fx else 378.0

eur_arfolyam = st.number_input("CIB EUR Eladási árfolyam (Ft)", value=float(st.session_state["cib_fx"]), step=0.1, format="%.2f")

# 2. LÉPÉS: SZÁMLÁK ÉS LISTÁK HOZZÁADÁSA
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
                            nev = t.get("Terméknév", "Ismeretlen")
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

# 3. LÉPÉS: SZÁLLÍTÁSI KÖLTSÉG ÉS BANKI DÍJ MEGADÁSA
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

    # 4. LÉPÉS: SZERKESZTHETŐ LISTA, HAVI KATEGÓRIA ÖSSZESÍTÉS ÉS LETÖLTÉS
    st.subheader("4. Összesített Lista & Kategória Ellenőrzés")
    df_lista = pd.DataFrame(st.session_state["osszes_tetel"])
    szerkesztett_df = st.data_editor(
        df_lista[["name", "kategoria", "num", "pieces", "price", "penznem", "afa", "suly"]],
        num_rows="dynamic",
        width="stretch"
    )

    vegleges_sorok = szerkesztett_df.to_dict(orient="records")

    # 5. LÉPÉS: VIBER ÁRLISTA MEGOSZTÁSA (NAGY GOMBBAL + NATÍV MEGOSZTÁSSAL)
    st.subheader("📲 Viber Árlista Küldése a Csoportba")
    mutassa_db = st.checkbox("Darabszámok (készlet) is látszódjanak a Viber üzenetben", value=True)
    alap_viber_szoveg = general_viber_szoveg(vegleges_sorok, eur_arfolyam, alap_szkt, banki_dij, mutassa_db=mutassa_db)

    if "viber_egyedi_szoveg" not in st.session_state or st.session_state.get("utolso_alap_viber") != alap_viber_szoveg:
        st.session_state["viber_egyedi_szoveg"] = alap_viber_szoveg
        st.session_state["utolso_alap_viber"] = alap_viber_szoveg

    col_v_text, col_v_btn = st.columns([3, 1])
    with col_v_text:
        vegso_viber_szoveg = st.text_area(
            "Előnézet (itt még bele is írhatsz küldés előtt):",
            value=st.session_state["viber_egyedi_szoveg"],
            height=220,
            key="viber_editor"
        )
    with col_v_btn:
        st.write("")
        st.write("")
        if st.button("✅ Szerkesztés frissítése", type="secondary", use_container_width=True):
            st.session_state["viber_egyedi_szoveg"] = vegso_viber_szoveg
            st.success("Frissítve!")

    # Két külön nagy, mobilbarát gomb: 1. Natív megosztás / másolás, 2. Közvetlen Viber nyitás
    szoveg_json = json.dumps(vegso_viber_szoveg)
    html_gombok = f"""
    <div style="display: flex; flex-direction: column; gap: 10px; font-family: sans-serif;">
        <button onclick="megosztasVagyMasolas()" style="
            width: 100%;
            background-color: #7360f2;
            color: white;
            border: none;
            padding: 16px 20px;
            font-size: 16px;
            font-weight: bold;
            border-radius: 10px;
            cursor: pointer;
        ">🟣 Küldés / Másolás Viberbe (Teljes lista)</button>
        <p id="statusz" style="color: #2e7d32; font-size: 14px; margin: 0; text-align: center; font-weight: bold;"></p>
    </div>
    <script>
    async function megosztasVagyMasolas() {{
        const szoveg = {szoveg_json};
        const statuszEl = document.getElementById("statusz");
        
        // Először mindig bemásoljuk a vágólapra, hogy biztosan meglegyen a teljes szöveg
        try {{
            await navigator.clipboard.writeText(szoveg);
            statuszEl.innerText = "✅ Teljes árlista a vágólapon!";
        }} catch (err) {{
            // Tartalék másolás régebbi böngészőkhöz
            const ta = document.createElement("textarea");
            ta.value = szoveg;
            document.body.appendChild(ta);
            ta.select();
            document.execCommand("copy");
            document.body.removeChild(ta);
            statuszEl.innerText = "✅ Teljes árlista a vágólapon!";
        }}

        // Mobilon a natív megosztó ablakot hívjuk meg (ott a Viber ikonra nyomva a teljes szöveget átadja!)
        if (navigator.share) {{
            try {{
                await navigator.share({{
                    title: "Friss virág árlista",
                    text: szoveg
                }});
                return;
            }} catch (e) {{
                // Ha a felhasználó bezárta a megosztót, megyünk tovább a Viber linkre
            }}
        }}

        // Ha nincs natív megosztó, megnyitjuk a Vibert (a vágólapról csak be kell illeszteni)
        window.open("viber://forward?text=" + encodeURIComponent(szoveg.substring(0, 150)), "_blank");
    }}
    </script>
    """
    components.html(html_gombok, height=90)
    st.caption("💡 Mobilon a lila gomb megnyitja a telefon saját megosztó ablakát (válaszd ki a **Viber** ikont, és a teljes listát átadja!), és egyúttal a vágólapra is másolja.")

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
        excel_bytes = general_excel(vegleges_sorok, eur_arfolyam, alap_szkt, banki_dij, sablon_feltoltve)
        st.download_button(
            label="📥 Kész Excel letöltése (Kalkuláció + Kategória összesítő)",
            data=excel_bytes,
            file_name=f"virag_kalkulacio_{datetime.now().strftime('%Y_%m_%d')}.xlsx",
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
