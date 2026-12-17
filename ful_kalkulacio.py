import streamlit as st
import pandas as pd
import io
import re
import json
from datetime import datetime
from zoneinfo import ZoneInfo
from PIL import Image, ImageOps
from kalk_ai import ai_szamla_beolvasas
from kalk_excel import general_kalkulacio_excel
from kalk_viber import megjelenit_viber_blokk

def tisztit_termeknev(nev):
    if not nev:
        return ""
    s = str(nev).strip()
    s = re.sub(r"06[,\.]?0[1-4](?:[,\.\s]?\d{2,6})*[\s\-:;/,]*", "", s)
    return " ".join(s.split()).strip(" -:/;,")

def megjelenit_kalkulacio(api_key, eur_arfolyam, kategoria_felismeres, szamra_konvertal):
    c_h1, c_h2 = st.columns([3, 1])
    with c_h1:
        st.subheader("1️⃣ Számlák és fájlok betöltése")
    with c_h2:
        if st.button("🗑️ Új lista indítása", use_container_width=True):
            st.session_state["tetelek"] = []
            st.session_state["feldolgozott_fajlok"] = set()
            st.session_state["transport_eur_osszeg"] = 0.0
            st.session_state["szkt_ft"] = 84000
            st.session_state["banki_dij_ft"] = 0
            st.session_state["foto_uploader_key"] += 1
            st.rerun()

    tab_xls, tab_foto = st.tabs(["📁 Excel beolvasás (Külföldi / Mentett)", "📸 Számlafotó / Jegyzet (AI)"])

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
                        df_m = xl_check.parse("Kalkulacio")
                        for _, row in df_m.iterrows():
                            nev = tisztit_termeknev(row.get("Terméknév", ""))
                            if not nev or nev.lower() == "nan":
                                continue
                            box = int(round(szamra_konvertal(row.get("Box", 1)))) or 1
                            db_b = int(round(szamra_konvertal(row.get("Db/Box", 1)))) or 1
                            alap = szamra_konvertal(row.get("Alapár", 0))
                            kat = str(row.get("Kategória", "")).strip() if pd.notna(row.get("Kategória")) and str(row.get("Kategória")).strip() else kategoria_felismeres(nev)
                            st.session_state["tetelek"].append({
                                "Terméknév": nev, "Kategória": kat, "Egység (Box)": box, "Db / Egység": db_b,
                                "Összes db": box * db_b, "Cserép": str(row.get("Cserép", "")).strip() if pd.notna(row.get("Cserép")) else "",
                                "Hossz": szamra_konvertal(row.get("Hossz", 0)), "Alapár": alap,
                                "EUR szorzó": eur_arfolyam if 0 < alap < 100 else 1.0, "ÁFA szorzó": 1.27,
                                "Súlyozás": szamra_konvertal(row.get("Súlyozás", 0)), "Haszon szorzó": 1.30,
                                "Fix eladási ár": int(round(szamra_konvertal(row.get("Eladási ár (+30%)", 0))))
                            })
                        szkt_s = df_m[df_m["Box"].astype(str).str.strip() == "SZKT"]
                        if not szkt_s.empty and szamra_konvertal(szkt_s.iloc[0].get("Összes db", 0)) > 0:
                            st.session_state["szkt_ft"] = int(round(szamra_konvertal(szkt_s.iloc[0].get("Összes db", 0))))
                        st.session_state["feldolgozott_fajlok"].add(fajl_id)
                        uj_beolvasva = True
                        continue

                    df_raw = pd.read_excel(f, sheet_name=0, header=None)
                    fejlec, fejlec_idx = [], 0
                    for r_idx in range(min(5, len(df_raw))):
                        sor_sz = [str(c).strip() for c in df_raw.iloc[r_idx]]
                        if any(k in sor_sz for k in ["Product Name", "Price Value", "length"]):
                            fejlec, fejlec_idx = sor_sz, r_idx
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
                        nev = tisztit_termeknev(df_raw.iloc[i, idx_name])
                        if not nev or nev.lower() == "nan":
                            continue
                        num = (szamra_konvertal(df_raw.iloc[i, idx_num]) if idx_num is not None else 1) or 1
                        pieces = (szamra_konvertal(df_raw.iloc[i, idx_pieces]) if idx_pieces is not None else 1) or 1
                        osszes_db = int(round(num * pieces))
                        price = szamra_konvertal(df_raw.iloc[i, idx_price]) if idx_price is not None else 0.0
                        if "transport" in nev.lower():
                            st.session_state["transport_eur_osszeg"] += osszes_db * price
                            continue
                        st.session_state["tetelek"].append({
                            "Terméknév": nev, "Kategória": kategoria_felismeres(nev),
                            "Egység (Box)": int(num), "Db / Egység": int(pieces), "Összes db": osszes_db,
                            "Cserép": str(df_raw.iloc[i, idx_pot]).strip() if idx_pot is not None and pd.notna(df_raw.iloc[i, idx_pot]) else "",
                            "Hossz": szamra_konvertal(df_raw.iloc[i, idx_len]) if idx_len is not None else 0,
                            "Alapár": price, "EUR szorzó": eur_arfolyam, "ÁFA szorzó": 1.27,
                            "Súlyozás": price, "Haszon szorzó": 1.30, "Fix eladási ár": 0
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
        kepek = st.file_uploader("Válassz ki 1 vagy több számlaképet:", type=["jpg", "jpeg", "png", "webp", "heic", "heif"], accept_multiple_files=True, key=f"foto_uploader_{st.session_state['foto_uploader_key']}")
        if kepek:
            uj_kepek = [k for k in kepek if f"img_{k.name}_{k.size}" not in st.session_state["feldolgozott_fajlok"]]
            if uj_kepek:
                if not api_key:
                    st.warning("⚠️ Add meg a Google Gemini API kulcsodat az oldalsávban!")
                elif st.button(f"🔍 Összes ({len(uj_kepek)} db) új fotó beolvasása", type="primary", use_container_width=True):
                    with st.spinner("Feldolgozás..."):
                        try:
                            img_bytes = []
                            for kep in uj_kepek:
                                img = ImageOps.exif_transpose(Image.open(kep)).convert("RGB")
                                img.thumbnail((1400, 1400))
                                buf = io.BytesIO()
                                img.save(buf, format="JPEG", quality=82)
                                img_bytes.append(buf.getvalue())
                            adatok = json.loads(re.sub(r"^```json\s*|\s*```$", "", ai_szamla_beolvasas(img_bytes, api_key).strip()), strict=False)
                            if isinstance(adatok, dict):
                                adatok = [adatok]
                            for t in adatok:
                                nev = tisztit_termeknev(t.get("termeknev", "Ismeretlen")) or "Ismeretlen"
                                db = int(round(szamra_konvertal(t.get("mennyiseg", 1)))) or 1
                                st.session_state["tetelek"].append({
                                    "Terméknév": nev, "Kategória": kategoria_felismeres(nev),
                                    "Egység (Box)": db, "Db / Egység": 1, "Összes db": db, "Cserép": "", "Hossz": 0,
                                    "Alapár": szamra_konvertal(t.get("egysegar_ft", 0)), "EUR szorzó": 1.0,
                                    "ÁFA szorzó": szamra_konvertal(t.get("afa_szorzo", 1.27)) or 1.0,
                                    "Súlyozás": 0.0, "Haszon szorzó": 1.30, "Fix eladási ár": 0
                                })
                            for kep in uj_kepek:
                                st.session_state["feldolgozott_fajlok"].add(f"img_{kep.name}_{kep.size}")
                            st.session_state["foto_uploader_key"] += 1
                            st.rerun()
                        except Exception as e:
                            st.error(f"Hiba: {e}")

    if st.session_state["tetelek"]:
        st.subheader("2️⃣ EUR árfolyam, szállítási költség és banki díj")
        c1, c2, c3 = st.columns(3)
        with c1:
            aktiv_eur = st.number_input("Alkalmazott EUR árfolyam (Ft):", min_value=100.0, max_value=1000.0, value=float(eur_arfolyam), step=0.5, key="fo_eur_input")
