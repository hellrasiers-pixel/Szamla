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

def szinkronizal_szerkeszteseket():
    if "tetelek_editor" not in st.session_state or not st.session_state["tetelek"]:
        return
    valtozasok = st.session_state["tetelek_editor"]
    
    # Az aktuálisan megjelenített (ABC sorrendbe rendezett) lista lekérése
    df_jelenlegi = pd.DataFrame(st.session_state["tetelek"]).sort_values(
        by="Terméknév", key=lambda x: x.str.lower()
    ).reset_index(drop=True)

    # 1. Meglévő sorok módosításainak átvezetése
    for idx_str, modositott_oszlopok in valtozasok.get("edited_rows", {}).items():
        idx = int(idx_str)
        if idx < len(df_jelenlegi):
            for oszlop, uj_ertek in modositott_oszlopok.items():
                df_jelenlegi.at[idx, oszlop] = uj_ertek

    # 2. Törölt sorok eltávolítása
    torolt_indexek = valtozasok.get("deleted_rows", [])
    if torolt_indexek:
        df_jelenlegi = df_jelenlegi.drop(index=torolt_indexek).reset_index(drop=True)

    # 3. Újonnan hozzáadott sorok felvétele
    hozzaadott_sorok = valtozasok.get("added_rows", [])
    if hozzaadott_sorok:
        uj_sorok_df = pd.DataFrame(hozzaadott_sorok)
        df_jelenlegi = pd.concat([df_jelenlegi, uj_sorok_df], ignore_index=True)
        # Alapértelmezett értékek pótlása üres celláknál
        alap_ertekek = {
            "Terméknév": "Új termék", "Kategória": "Ismeretlen",
            "Egység (Box)": 1, "Db / Egység": 1, "Összes db": 1,
            "Cserép": "", "Hossz": 0, "Alapár": 0.0, "EUR szorzó": 1.0,
            "ÁFA szorzó": 1.27, "Súlyozás": 0.0, "Haszon szorzó": 1.30, "Fix eladási ár": 0
        }
        df_jelenlegi.fillna(value=alap_ertekek, inplace=True)

    st.session_state["tetelek"] = df_jelenlegi.to_dict("records")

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

    tab_xls, tab_foto = st.tabs([
        "📁 Excel beolvasás (Külföldi / Mentett)", 
        "📸 Számlafotó / Jegyzet beolvasása (AI)"
    ])

    with tab_xls:
        xls_fajlok = st.file_uploader(
            "Válassz ki 1 vagy több Excel fájlt (külföldi számlát vagy kiszámolt virag_kalkulacio_...xlsx fájlt):", 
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
                    xl_check = pd.ExcelFile(f)
                    if "Kalkulacio" in xl_check.sheet_names:
                        df_mentett = xl_check.parse("Kalkulacio")
                        for _, row in df_mentett.iterrows():
                            nev = tisztit_termeknev(row.get("Terméknév", ""))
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
                        nev = tisztit_termeknev(df_raw.iloc[i, idx_name])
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
                            continue

                        st.session_state["tetelek"].append({
                            "Terméknév": nev, "Kategória": kategoria_felismeres(nev),
                            "Egység (Box)": int(num), "Db / Egység": int(pieces), "Összes db": osszes_db,
                            "Cserép": pot, "Hossz": length, "Alapár": price, "EUR szorzó": eur_arfolyam,
                            "ÁFA szorzó": 1.27, "Súlyozás": price, "Haszon szorzó": 1.30, "Fix eladási ár": 0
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
        st.info("💡 **Tipp több képhez mobilon:** A galériában tartsd hosszan nyomva az első képet, majd pipáld ki az összes többit egyszerre!")
        kepek = st.file_uploader("Válassz ki 1 vagy több számlaképet egyszerre:", type=["jpg", "jpeg", "png", "webp", "heic", "heif"], accept_multiple_files=True, key=f"foto_uploader_{st.session_state['foto_uploader_key']}")
        if kepek:
            uj_kepek = [k for k in kepek if f"img_{k.name}_{k.size}" not in st.session_state["feldolgozott_fajlok"]]
            if uj_kepek:
                st.success(f"📸 **{len(uj_kepek)} db új számlafotó** készen áll a beolvasásra!")
