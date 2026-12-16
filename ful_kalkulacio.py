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
        xls_fajlok = st.file_uploader("Válassz ki 1 vagy több Excel fájlt:", type=["xls", "xlsx"], accept_multiple_files=True, key="xls_uploader")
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
                            ---

### 2. rész: A `ful_kalkulacio.py` folytatása (közvetlenül az 1. rész alá másold be, üres sor után)

```python
    with tab_foto:
        st.info("💡 **Tipp több képhez mobilon:** A galériában tartsd hosszan nyomva az első képet, majd pipáld ki az összes többit egyszerre!")
        kepek = st.file_uploader("Válassz ki 1 vagy több számlaképet egyszerre:", type=["jpg", "jpeg", "png", "webp", "heic", "heif"], accept_multiple_files=True, key=f"foto_uploader_{st.session_state['foto_uploader_key']}")
        if kepek:
            uj_kepek = [k for k in kepek if f"img_{k.name}_{k.size}" not in st.session_state["feldolgozott_fajlok"]]
            if uj_kepek:
                st.success(f"📸 **{len(uj_kepek)} db új számlafotó** készen áll a beolvasásra!")
                if not api_key:
                    st.warning("⚠️ Add meg a Google Gemini API kulcsodat a bal oldali ⚙️ Beállítások menüben!")
                elif st.button(f"🔍 Összes ({len(uj_kepek)} db) új fotó beolvasása most", type="primary", use_container_width=True):
                    with st.spinner(f"{len(uj_kepek)} db kép feldolgozása egyszerre..."):
                        try:
                            img_bytes_lista = []
                            for kep in uj_kepek:
                                img = ImageOps.exif_transpose(Image.open(kep))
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
                                db = int(round(szamra_konvertal(t.get("mennyiseg", 1)))) or 1
                                ar = szamra_konvertal(t.get("egysegar_ft", 0))
                                afa = szamra_konvertal(t.get("afa_szorzo", 1.27)) or 1.0
                                st.session_state["tetelek"].append({
                                    "Terméknév": nev, "Kategória": kategoria_felismeres(nev),
                                    "Egység (Box)": db, "Db / Egység": 1, "Összes db": db,
                                    "Cserép": "", "Hossz": 0, "Alapár": ar, "EUR szorzó": 1.0,
                                    "ÁFA szorzó": afa, "Súlyozás": 0.0, "Haszon szorzó": 1.30, "Fix eladási ár": 0
                                })
                            for kep in uj_kepek:
                                st.session_state["feldolgozott_fajlok"].add(f"img_{kep.name}_{kep.size}")
                            st.session_state["foto_uploader_key"] += 1
                            st.rerun()
                        except Exception as e:
                            st.error(f"Hiba a fotók feldolgozásakor: {e}")
            else:
                st.info("✅ Ezek a képek már be vannak olvasva.")

    if st.session_state["tetelek"]:
        st.subheader("2️⃣ Szállítási költség és banki díj")
        c1, c2 = st.columns(2)
        with c1:
            if st.session_state["transport_eur_osszeg"] > 0:
                st.info(f"Fájlból kiolvasott Transport: **{st.session_state['transport_eur_osszeg']:.2f} EUR**")
            szkt_ft = st.number_input("Szállítási költség (SZKT, Ft):", min_value=0, step=1000, key="szkt_ft")
        with c2:
            banki_dij_ft = st.number_input("Banki átutalási díj (Ft):", min_value=0, step=500, key="banki_dij_ft")
        teljes_szkt = szkt_ft + banki_dij_ft

        st.subheader("3️⃣ Összesített Lista & Árazás (Szerkeszthető)")
        df_tetelek = pd.DataFrame(st.session_state["tetelek"]).sort_values(by="Terméknév", key=lambda x: x.str.lower()).reset_index(drop=True)
        szerkesztett_df = st.data_editor(df_tetelek, use_container_width=True, num_rows="dynamic", key="tetelek_editor")

        suly_osszeg = (szerkesztett_df["Összes db"] * szerkesztett_df["Súlyozás"]).sum()
        beker_br_l, szall_l, vegso_l, elad_l, haszon_l = [], [], [], [], []
        for _, row in szerkesztett_df.iterrows():
            db = float(row["Összes db"] or 0)
            beker_br = round(float(row["Alapár"] or 0) * float(row["EUR szorzó"] or 1) * float(row["ÁFA szorzó"] or 1))
            suly = float(row["Súlyozás"] or 0)
            szall_egyseg = round((teljes_szkt / suly_osszeg) * suly) if (suly_osszeg > 0 and suly > 0) else 0
            vegso_beker = beker_br + szall_egyseg
            fix_ar = float(row["Fix eladási ár"] or 0)
            eladasi = round(fix_ar) if fix_ar > 0 else round(vegso_beker * float(row["Haszon szorzó"] or 1.30))
            beker_br_l.append(beker_br)
            szall_l.append(szall_egyseg)
            vegso_l.append(vegso_beker)
            elad_l.append(eladasi)
            haszon_l.append(round((eladasi - vegso_beker) * db))

        szerkesztett_df["Bruttó ár (Ft)"] = beker_br_l
        szerkesztett_df["Szállítás/db (Ft)"] = szall_l
        szerkesztett_df["Bekerülési ár (Ft)"] = vegso_l
        szerkesztett_df["Eladási ár (Ft)"] = elad_l
        szerkesztett_df["Össz. haszon (Ft)"] = haszon_l

        m1, m2, m3 = st.columns(3)
        m1.metric("Összes növény", f"{int(szerkesztett_df['Összes db'].sum()):,} db".replace(",", " "))
        m2.metric("Összes bekerülés", f"{int((szerkesztett_df['Bekerülési ár (Ft)'] * szerkesztett_df['Összes db']).sum()):,} Ft".replace(",", " "))
        m3.metric("Tervezett haszon", f"{int(szerkesztett_df['Össz. haszon (Ft)'].sum()):,} Ft".replace(",", " "))

        with st.expander("➕ Korábbi havi Kategória Összesítő hozzáfűzése (opcionális)"):
            korabbi_xlsx = st.file_uploader("Korábbi virag_kalkulacio_...xlsx fájl:", type=["xlsx"], key="korabbi_kat_up")
            if korabbi_xlsx:
                try:
                    st.session_state["korabbi_kategoria_df"] = pd.read_excel(korabbi_xlsx, sheet_name="Kategoria_Osszesito")
                    st.success("Korábbi havi összesítő sikeresen betöltve!")
                except Exception as e:
                    st.error(f"Nem található 'Kategoria_Osszesito' munkalap: {e}")

        akt_kat = szerkesztett_df.groupby("Kategória", as_index=False).agg(
            Beszerzett_db=("Összes db", "sum"),
            Bekerulesi_ertek_Ft=("Bekerülési ár (Ft)", lambda x: int((x * szerkesztett_df.loc[x.index, "Összes db"]).sum())),
            Tervezett_haszon_Ft=("Össz. haszon (Ft)", "sum")
        )
        if st.session_state["korabbi_kategoria_df"] is not None:
            k_df = st.session_state["korabbi_kategoria_df"].copy()
            if "Kategória" in k_df.columns and "Beszerzett_db" in k_df.columns:
                k_df = k_df[k_df["Kategória"] != "Összesen:"]
                akt_kat = pd.concat([k_df[["Kategória", "Beszerzett_db", "Bekerulesi_ertek_Ft", "Tervezett_haszon_Ft"]], akt_kat]).groupby("Kategória", as_index=False).sum()

        wb = Workbook()
        ws = wb.active
        ws.title = "Kalkulacio"
        headers = ["Box", "Db/Box", "Terméknév", "Összes db", "Cserép", "Súlyozás", "Hossz", "Alapár", "Bruttó ár (Ft)", "Össz. bruttó (Ft)", "Szállítás/db", "Bekerülési ár", "Eladási ár (+30%)", "Kategória", "Egyedi szállítás", "Össz. szállítás", "Haszon (Ft)"]
        ws.append(headers)
        for col_idx in range(1, len(headers) + 1):
            ws.cell(row=1, column=col_idx).font = Font(bold=True)

        sarga = PatternFill(start_color="FFFF99", end_color="FFFF99", fill_type="solid")
        zold = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
        kek = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
        n_sor = len(szerkesztett_df)
        sor_osszesen, sor_szkt = n_sor + 2, n_sor + 3

        for idx, row in szerkesztett_df.iterrows():
            r = idx + 2
            ws[f"A{r}"], ws[f"B{r}"], ws[f"C{r}"] = int(row["Egység (Box)"]), int(row["Db / Egység"]), str(row["Terméknév"])
            ws[f"D{r}"] = f"=A{r}*B{r}"
            ws[f"E{r}"], ws[f"F{r}"], ws[f"G{r}"], ws[f"H{r}"] = str(row["Cserép"]), float(row["Súlyozás"]), float(row["Hossz"]), float(row["Alapár"])
            ws[f"I{r}"] = f"=ROUND(H{r}*{float(row['EUR szorzó'])}*{float(row['ÁFA szorzó'])}, 0)"
            ws[f"J{r}"] = f"=ROUND(I{r}*D{r}, 0)"
            ws[f"K{r}"] = f'=ROUND(IF(LEN(O{r})>0,O{r},IF($O${sor_osszesen}>0,($O${sor_szkt}/$O${sor_osszesen})*F{r},0)), 0)'
            ws[f"L{r}"] = f"=ROUND(I{r}+K{r}, 0)"
            ws[f"M{r}"] = int(round(float(row["Fix eladási ár"]))) if float(row["Fix eladási ár"]) > 0 else f"=ROUND(L{r}*{float(row['Haszon szorzó'])}, 0)"
            ws[f"N{r}"], ws[f"P{r}"], ws[f"Q{r}"] = str(row["Kategória"]), f"=ROUND(K{r}*D{r}, 0)", f"=ROUND((M{r}-L{r})*D{r}, 0)"
            ws[f"I{r}"].fill, ws[f"L{r}"].fill, ws[f"M{r}"].fill = sarga, zold, kek
            for col_l in ["A", "B", "D", "I", "J", "K", "L", "M", "P", "Q"]:
                ws[f"{col_l}{r}"].number_format = "#,##0"

        ws[f"B{sor_osszesen}"] = "Összesen:"
        ws[f"D{sor_osszesen}"], ws[f"J{sor_osszesen}"] = f"=SUM(D2:D{n_sor+1})", f"=SUM(J2:J{n_sor+1})"
        ws[f"O{sor_osszesen}"] = f'=SUMPRODUCT((O2:O{n_sor+1}="")*D2:D{n_sor+1},F2:F{n_sor+1})'
        ws[f"Q{sor_osszesen}"] = f"=SUM(Q2:Q{n_sor+1})"
        ws[f"A{sor_szkt}"], ws[f"D{sor_szkt}"] = "SZKT", int(teljes_szkt)
        ws[f"O{sor_szkt}"] = f"=D{sor_szkt}-SUMPRODUCT(O2:O{n_sor+1},D2:D{n_sor+1})"
        for col_l in ["D", "J", "O", "Q"]:
