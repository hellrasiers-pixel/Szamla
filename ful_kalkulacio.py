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
    df_jelenlegi = pd.DataFrame(st.session_state["tetelek"]).sort_values(
        by="Terméknév", key=lambda x: x.str.lower()
    ).reset_index(drop=True)

    for idx_str, modositott_oszlopok in valtozasok.get("edited_rows", {}).items():
        idx = int(idx_str)
        if idx < len(df_jelenlegi):
            for oszlop, uj_ertek in modositott_oszlopok.items():
                df_jelenlegi.at[idx, oszlop] = uj_ertek

    torolt_indexek = valtozasok.get("deleted_rows", [])
    if torolt_indexek:
        df_jelenlegi = df_jelenlegi.drop(index=torolt_indexek).reset_index(drop=True)

    hozzaadott_sorok = valtozasok.get("added_rows", [])
    if hozzaadott_sorok:
        uj_sorok_df = pd.DataFrame(hozzaadott_sorok)
        df_jelenlegi = pd.concat([df_jelenlegi, uj_sorok_df], ignore_index=True)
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
                st.session_state["utolso_eur_arfolyam"] = eur_arfolyam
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
                                nev = tisztit_termeknev(t.get("termeknev", "Ismeretlen")) or "Ismeretlen"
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
        elozo_eur = st.session_state.get("utolso_eur_arfolyam", eur_arfolyam)
        if elozo_eur != eur_arfolyam:
            for t in st.session_state["tetelek"]:
                if float(t.get("EUR szorzó", 1.0)) > 1.0:
                    t["EUR szorzó"] = eur_arfolyam
            if st.session_state.get("transport_eur_osszeg", 0) > 0:
                st.session_state["szkt_ft"] = int(round(st.session_state["transport_eur_osszeg"] * eur_arfolyam))
        st.session_state["utolso_eur_arfolyam"] = eur_arfolyam

        st.subheader("2️⃣ Szállítási költség és banki díj")
            if st.session_state["tetelek"]:
        st.subheader("2️⃣ EUR árfolyam, szállítási költség és banki díj")
        c1, c2, c3 = st.columns(3)
        with c1:
            aktiv_eur = st.number_input(
                "Alkalmazott EUR árfolyam (Ft):",
                min_value=100.0,
                max_value=1000.0,
                value=float(eur_arfolyam),
                step=0.5,
                key="fo_eur_input"
            )
            if st.session_state.get("transport_eur_osszeg", 0) > 0:
                st.caption(f"Fájlból kiolvasott Transport: **{st.session_state['transport_eur_osszeg']:.2f} EUR**")
        with c2:
            alap_szkt = int(round(st.session_state["transport_eur_osszeg"] * aktiv_eur)) if st.session_state.get("transport_eur_osszeg", 0) > 0 else st.session_state.get("szkt_ft", 84000)
            szkt_ft = st.number_input("Szállítási költség (SZKT, Ft):", min_value=0, value=int(alap_szkt), step=1000, key="szkt_ft_uj")
        with c3:
            banki_dij_ft = st.number_input("Banki átutalási díj (Ft):", min_value=0, step=500, key="banki_dij_ft")
        teljes_szkt = szkt_ft + banki_dij_ft

        # Minden eurós tétel EUR szorzóját azonnal frissítjük az aktiv_eur-ra
        for t in st.session_state["tetelek"]:
            if float(t.get("EUR szorzó", 1.0)) > 1.0:
                t["EUR szorzó"] = aktiv_eur

        st.subheader("3️⃣ Összesített Lista & Árazás (Szerkeszthető)")
        df_tetelek = pd.DataFrame(st.session_state["tetelek"]).sort_values(
            by="Terméknév", key=lambda x: x.str.lower()
        ).reset_index(drop=True)

        szerkesztett_df = st.data_editor(
            df_tetelek,
            use_container_width=True,
            num_rows="dynamic",
            key=f"tetelek_editor_{aktiv_eur}"
        )

        # Kézi módosítások azonnali mentése a memóriába (fülváltás esetére is)
        szerkesztett_df["Összes db"] = szerkesztett_df["Egység (Box)"].fillna(1) * szerkesztett_df["Db / Egység"].fillna(1)
        st.session_state["tetelek"] = szerkesztett_df.to_dict("records")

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

        excel_bytes = general_kalkulacio_excel(szerkesztett_df, akt_kat, teljes_szkt)
        ma_str = datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y_%m_%d")
        st.download_button(
            "📥 Kész Excel Letöltése (.xlsx)",
            data=excel_bytes,
            file_name=f"virag_kalkulacio_{ma_str}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            type="primary",
            use_container_width=True
        )

        megjelenit_viber_blokk(szerkesztett_df)
    else:
        st.info("👆 Tölts fel egy külföldi Excel számlát, egy korábban kiszámolt Excel fájlt (virag_kalkulacio_...xlsx) a Viber árlista újraküldéséhez, vagy fotózz be egy számlát a kezdéshez!")
