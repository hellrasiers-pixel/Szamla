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
from arazas_seged import (
    biztosit_arazas_memoria, mentes_arazas_memoria, ajanlott_szorzo,
    kerekit_ar, tanul_tablazatbol, tanul_korabbi_excelbol
)

def tisztit_termeknev(nev):
    if not nev:
        return ""
    s = str(nev).strip()
    s = re.sub(r"06[,.]?0[1-4](?:[,.\s]?\d{2,6})*[\s\-:;/,]*", "", s)
    return " ".join(s.split()).strip(" -:/;,")

def uj_lista_inditasa():
    st.session_state["tetelek"] = list()
    st.session_state["feldolgozott_fajlok"] = set()
    st.session_state["transport_eur_osszeg"] = 0.0
    st.session_state["szkt_ft"] = 0
    st.session_state["mentett_szkt_betoltve"] = False
    st.session_state["hianyzik_transport"] = False
    st.session_state["banki_dij_ft"] = 0
    st.session_state["xls_uploader_key"] = st.session_state.get("xls_uploader_key", 0) + 1
    st.session_state["foto_uploader_key"] = st.session_state.get("foto_uploader_key", 0) + 1
    for k in ["szkt_ft_uj", "korabbi_kategoria_df", "extra_tr_eur", "editor_alap_df", "editor_alap_kulcs"]:
        st.session_state.pop(k, None)

def megjelenit_kalkulacio(api_key, eur_arfolyam, kategoria_felismeres, szamra_konvertal, banki_dij_szazalek=0.60, havi_fix_szazalek=1.50):
    biztosit_arazas_memoria()

    c_h1, c_h2 = st.columns([3, 1])
    with c_h1:
        st.subheader("1️⃣ Számlák és fájlok betöltése")
    with c_h2:
        st.button("🗑️ Új lista indítása", use_container_width=True, on_click=uj_lista_inditasa)

    tab_xls, tab_foto = st.tabs(["📁 Excel beolvasás (Külföldi / Mentett)", "📸 Számlafotó / Jegyzet (AI)"])

    with tab_xls:
        xls_fajlok = st.file_uploader(
            "Válassz ki 1 vagy több Excel fájlt:",
            type=["xls", "xlsx"],
            accept_multiple_files=True,
            key=f"xls_uploader_{st.session_state.get('xls_uploader_key', 0)}"
        )
        if xls_fajlok:
            uj_beolvasva = False
            hozzaadott_db = 0
            for f in xls_fajlok:
                fajl_id = f"xls_{f.name}_{f.size}"
                if fajl_id in st.session_state["feldolgozott_fajlok"]:
                    continue
                try:
                    xl_check = pd.ExcelFile(f)
                    elso_lap = xl_check.parse(xl_check.sheet_names[0])
                    mentett_e = ("Kalkulacio" in xl_check.sheet_names) or (
                        "Terméknév" in elso_lap.columns and "Alapár" in elso_lap.columns
                    )

                    if mentett_e:
                        df_m = xl_check.parse("Kalkulacio") if "Kalkulacio" in xl_check.sheet_names else elso_lap
                        van_mentett_eur = "EUR szorzó" in df_m.columns
                        van_mentett_afa = "ÁFA szorzó" in df_m.columns

                        for _, row in df_m.iterrows():
                            nev = tisztit_termeknev(row.get("Terméknév", ""))
                            if not nev or nev.lower() == "nan":
                                continue
                            box = int(round(szamra_konvertal(row.get("Box", 1)))) or 1
                            db_b = int(round(szamra_konvertal(row.get("Db/Box", 1)))) or 1
                            alap = szamra_konvertal(row.get("Alapár", 0))
                            kat = str(row.get("Kategória", "")).strip() if pd.notna(row.get("Kategória")) and str(row.get("Kategória")).strip() else kategoria_felismeres(nev)

                            if van_mentett_eur and pd.notna(row.get("EUR szorzó")):
                                mentett_eur = szamra_konvertal(row.get("EUR szorzó"))
                                alk_eur = eur_arfolyam if mentett_eur > 1.0 else 1.0
                            else:
                                alk_eur = eur_arfolyam if 0 < alap < 100 else 1.0

                            alk_afa = szamra_konvertal(row.get("ÁFA szorzó")) if (van_mentett_afa and pd.notna(row.get("ÁFA szorzó"))) else 1.27
                            eladasi_mentett = int(round(szamra_konvertal(row.get("Eladási ár (+30%)", row.get("Eladási ár (Ft)", 0)))))

                            st.session_state["tetelek"].append({
                                "Terméknév": nev, "Kategória": kat, "Egység (Box)": box, "Db / Egység": db_b,
                                "Összes db": box * db_b, "Cserép": str(row.get("Cserép", "")).strip() if pd.notna(row.get("Cserép")) else "",
                                "Hossz": szamra_konvertal(row.get("Hossz", 0)), "Alapár": alap,
                                "EUR szorzó": alk_eur, "ÁFA szorzó": alk_afa or 1.0,
                                "Súlyozás": szamra_konvertal(row.get("Súlyozás", 0)), "Haszon szorzó": 1.30,
                                "Fix eladási ár": eladasi_mentett,
                                "Mar_kiszamolt": True,
                                "Számlaszám": str(row.get("Számlaszám", "")).strip() if pd.notna(row.get("Számlaszám")) else ""
                            })
                            hozzaadott_db += 1

                        if "Box" in df_m.columns:
                            szkt_s = df_m[df_m["Box"].astype(str).str.strip() == "SZKT"]
                            if not szkt_s.empty and szamra_konvertal(szkt_s.iloc[0].get("Összes db", 0)) > 0:
                                uj_szkt = int(round(szamra_konvertal(szkt_s.iloc[0].get("Összes db", 0))))
                                st.session_state["szkt_ft"] = st.session_state.get("szkt_ft", 0) + uj_szkt
                                st.session_state["mentett_szkt_betoltve"] = True

                        st.session_state["feldolgozott_fajlok"].add(fajl_id)
                        uj_beolvasva = True
                        continue

                    df_raw = pd.read_excel(f, sheet_name=0, header=None)
                    fejlec = list()
                    fejlec_idx = 0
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
                        kat = kategoria_felismeres(nev)
                        okos_szorzo = ajanlott_szorzo(nev, kat, 1.30)
                        st.session_state["tetelek"].append({
                            "Terméknév": nev, "Kategória": kat,
                            "Egység (Box)": int(num), "Db / Egység": int(pieces), "Összes db": osszes_db,
                            "Cserép": str(df_raw.iloc[i, idx_pot]).strip() if idx_pot is not None and pd.notna(df_raw.iloc[i, idx_pot]) else "",
                            "Hossz": szamra_konvertal(df_raw.iloc[i, idx_len]) if idx_len is not None else 0,
                            "Alapár": price, "EUR szorzó": eur_arfolyam, "ÁFA szorzó": 1.27,
                            "Súlyozás": price, "Haszon szorzó": okos_szorzo, "Fix eladási ár": 0,
                            "Mar_kiszamolt": False,
                            "Számlaszám": ""
                        })
                        hozzaadott_db += 1
                    st.session_state["feldolgozott_fajlok"].add(fajl_id)
                    uj_beolvasva = True
                except Exception as e:
                    st.error(f"Hiba a(z) {f.name} fájl beolvasásakor: {e}")

            if uj_beolvasva:
                st.session_state.pop("editor_alap_df", None)
                st.session_state.pop("editor_alap_kulcs", None)
                st.session_state["xls_uploader_key"] = st.session_state.get("xls_uploader_key", 0) + 1
                if st.session_state["transport_eur_osszeg"] > 0:
                    st.session_state["szkt_ft"] = int(round(st.session_state["transport_eur_osszeg"] * eur_arfolyam))
                    st.session_state["hianyzik_transport"] = False
                elif st.session_state.get("szkt_ft", 0) == 0:
                    st.session_state["hianyzik_transport"] = True
                st.toast(f"✅ {hozzaadott_db} tétel sikeresen hozzáadva a listához!")
                st.rerun()

    with tab_foto:
        kepek = st.file_uploader(
            "Válassz ki 1 vagy több számlaképet:",
            type=["jpg", "jpeg", "png", "webp", "heic", "heif"],
            accept_multiple_files=True,
            key=f"foto_uploader_{st.session_state['foto_uploader_key']}"
        )
        if kepek:
            uj_kepek = [k for k in kepek if f"img_{k.name}_{k.size}" not in st.session_state["feldolgozott_fajlok"]]
            if uj_kepek:
                if not api_key:
                    st.warning("⚠️ Add meg a Google Gemini API kulcsodat az oldalsávban!")
                elif st.button(f"🔍 Összes ({len(uj_kepek)} db) új fotó beolvasása", type="primary", use_container_width=True):
                    with st.spinner("Feldolgozás..."):
                        try:
                            img_bytes = list()
                            for kep in uj_kepek:
                                img = ImageOps.exif_transpose(Image.open(kep)).convert("RGB")
                                img.thumbnail((1150, 1150))
                                buf = io.BytesIO()
                                img.save(buf, format="JPEG", quality=75)
                                img_bytes.append(buf.getvalue())
                            adatok = json.loads(re.sub(r"^```json\s*|\s*```$", "", ai_szamla_beolvasas(img_bytes, api_key).strip()), strict=False)
                            if isinstance(adatok, dict):
                                adatok = [adatok]
                            for t in adatok:
                                nev = tisztit_termeknev(t.get("termeknev", "Ismeretlen")) or "Ismeretlen"
                                kat = kategoria_felismeres(nev)
                                okos_szorzo = ajanlott_szorzo(nev, kat, 1.30)
                                db = int(round(szamra_konvertal(t.get("mennyiseg", 1)))) or 1
                                nyers_ar = szamra_konvertal(t.get("egysegar", t.get("egysegar_ft", 0)))
                                penznem = str(t.get("penznem", "HUF")).strip().upper()
                                eur_e = (penznem == "EUR")
                                st.session_state["tetelek"].append({
                                    "Terméknév": nev,
                                    "Kategória": kat,
                                    "Egység (Box)": db,
                                    "Db / Egység": 1,
                                    "Összes db": db,
                                    "Cserép": "",
                                    "Hossz": 0,
                                    "Alapár": nyers_ar,
                                    "EUR szorzó": eur_arfolyam if eur_e else 1.0,
                                    "ÁFA szorzó": szamra_konvertal(t.get("afa_szorzo", 1.27)) or 1.0,
                                    "Súlyozás": nyers_ar if eur_e else 0.0,
                                    "Haszon szorzó": okos_szorzo,
                                    "Fix eladási ár": 0,
                                    "Mar_kiszamolt": False,
                                    "Számlaszám": str(t.get("szamlaszam", "")).strip()
                                })
                            for kep in uj_kepek:
                                st.session_state["feldolgozott_fajlok"].add(f"img_{kep.name}_{kep.size}")
                            st.session_state.pop("editor_alap_df", None)
                            st.session_state.pop("editor_alap_kulcs", None)
                            st.session_state["foto_uploader_key"] += 1
                            st.rerun()
                        except Exception as e:
                            st.error(f"Hiba: {e}")

    # === OKOS ÁRAZÁSI MEMÓRIA & BETANÍTÁS PANEL ===
    mem = st.session_state.get("arazas_memoria", {"termekek": {}, "kategoriak": {}})
    term_db = len(mem.get("termekek", {}))
    kat_db = len(mem.get("kategoriak", {}))
    with st.expander(f"🧠 Okos Árazási Memória & Betanítás ({term_db} tanult növény, {kat_db} kategória)"):
        mc1, mc2 = st.columns(2)
        with mc1:
            st.markdown("**📚 Tanítás korábbi Excel fájlokból**")
            tanito_fajlok = st.file_uploader(
                "Tölts fel korábbi virag_kalkulacio_...xlsx fájlokat:",
                type=["xlsx", "xls"],
                accept_multiple_files=True,
                key="arazas_tanito_up"
            )
            if tanito_fajlok and st.button("🚀 Megtanulás a feltöltött fájlokból", use_container_width=True):
                osszes_tanult = 0
                for tf in tanito_fajlok:
                    try:
                        osszes_tanult += tanul_korabbi_excelbol(tf, kategoria_felismeres, szamra_konvertal)
                    except Exception as e:
                        st.error(f"Hiba ({tf.name}): {e}")
                st.success(f"✅ Kész! {osszes_tanult} tételből frissült az okos árazási memória a felhőben.")

        with mc2:
            st.markdown("**🎯 Kategória alapértelmezett szorzók szerkesztése**")
            if mem.get("kategoriak"):
                kat_lista = sorted(mem["kategoriak"].keys())
                sel_kat = st.selectbox("Kategória:", kat_lista, key="mem_kat_sel")
                uj_sz = st.number_input(
                    "Szorzó (pl. 1.35 = +35%):",
                    min_value=1.01, max_value=5.0,
                    value=float(mem["kategoriak"][sel_kat]),
                    step=0.05,
                    key=f"mem_kat_val_{sel_kat}"
                )
                bc_m1, bc_m2 = st.columns(2)
                with bc_m1:
                    if st.button("💾 Szorzó mentése", use_container_width=True):
                        st.session_state["arazas_memoria"]["kategoriak"][sel_kat] = round(float(uj_sz), 3)
                        mentes_arazas_memoria()
                        st.toast(f"✅ {sel_kat} szorzója mentve: {uj_sz:.2f}")
                        st.rerun()
                with bc_m2:
                    if st.button("🗑️ Kategória törlése", use_container_width=True):
                        st.session_state["arazas_memoria"]["kategoriak"].pop(sel_kat, None)
                        mentes_arazas_memoria()
                        st.rerun()
            else:
                st.info("Még nincs mentett kategória-szorzó. Amint letöltesz egy Excelt vagy tanítasz régi fájlokból, itt megjelennek!")

    if st.session_state["tetelek"]:
        st.subheader("2️⃣ EUR árfolyam, szállítási költség és banki díj")
        c1, c2, c3 = st.columns(3)
        with c1:
            aktiv_eur = float(eur_arfolyam)
            st.info(f"💱 Alkalmazott EUR árfolyam: **{aktiv_eur:.2f} Ft** *(módosítható a bal oldalsávon)*")

            extra_transport_eur = st.number_input("Kézi szállítás hozzáadása (EUR):", min_value=0.0, value=0.0, step=10.0, key="extra_tr_eur")
            osszes_tr_eur = st.session_state.get("transport_eur_osszeg", 0.0) + extra_transport_eur
            if osszes_tr_eur > 0:
                st.caption(f"Összes Transport: **{osszes_tr_eur:.2f} EUR**")

        for t in st.session_state["tetelek"]:
            if float(t.get("EUR szorzó", 1.0)) > 1.0:
                t["EUR szorzó"] = aktiv_eur

        uj_tetelek = [t for t in st.session_state["tetelek"] if not t.get("Mar_kiszamolt", False)]

        utalt_osszeg_ft = sum(
            float(t.get("Egység (Box)", 1)) * float(t.get("Db / Egység", 1)) * float(t.get("Alapár", 0)) * float(t.get("EUR szorzó", 1))
            for t in uj_tetelek
        ) + (osszes_tr_eur * aktiv_eur)

        brutto_aru_ertek_ft = sum(
            float(t.get("Egység (Box)", 1)) * float(t.get("Db / Egység", 1)) * float(t.get("Alapár", 0)) * float(t.get("EUR szorzó", 1)) * float(t.get("ÁFA szorzó", 1))
            for t in uj_tetelek
        )

        with c2:
            alap_szkt = int(round(osszes_tr_eur * aktiv_eur)) if osszes_tr_eur > 0 else st.session_state.get("szkt_ft", 0)
            szkt_ft = st.number_input("Szállítási költség (SZKT, Ft):", min_value=0, value=int(alap_szkt), step=100, key=f"szkt_ft_uj_{osszes_tr_eur}_{aktiv_eur}")
            if st.session_state.get("hianyzik_transport", False) and szkt_ft == 0:
                st.warning("⚠️ Nem volt 'Transport' sor! Írd be balra euróban (pl. 100), és átszámolom.")

        with c3:
            auto_banki = int(round(utalt_osszeg_ft * (banki_dij_szazalek / 100.0)))
            banki_dij_ft = st.number_input(
                f"Banki átutalási díj ({banki_dij_szazalek:.2f}%, Ft):",
                min_value=0,
                value=auto_banki,
                step=100,
                key=f"banki_dij_ft_{auto_banki}"
            )
            auto_havi_fix = int(round(brutto_aru_ertek_ft * (havi_fix_szazalek / 100.0)))
            havi_fix_ft = st.number_input(
                f"Havi fix költség átalány ({havi_fix_szazalek:.2f}%, Ft):",
                min_value=0,
                value=auto_havi_fix,
                step=100,
                key=f"havi_fix_ft_{auto_havi_fix}"
            )

        teljes_szkt = szkt_ft + banki_dij_ft + havi_fix_ft

        st.subheader("3️⃣ Összesített Lista & Árazás (Szerkeszthető)")

        kc_ker1, kc_ker2 = st.columns([2, 1])
        with kc_ker1:
            kerekit_mod = st.radio(
                "Eladási ár automatikus kerekítése (legközelebbi végződésre):",
                ["50 Ft-ra", "100 Ft-ra", "Nincs kerekítés (1 Ft)"],
                horizontal=True,
                key="ar_kerekites_mod"
            )
        kerekit_lepes = 50 if kerekit_mod == "50 Ft-ra" else (100 if kerekit_mod == "100 Ft-ra" else 1)

        with kc_ker2:
            if st.button("🧠 Tanult szorzók alkalmazása a listára", use_container_width=True):
                for t in st.session_state["tetelek"]:
                    if not t.get("Mar_kiszamolt", False):
                        t["Haszon szorzó"] = ajanlott_szorzo(t.get("Terméknév", ""), t.get("Kategória", ""), 1.30)
                        t["Fix eladási ár"] = 0
                st.session_state.pop("editor_alap_df", None)
                st.session_state.pop("editor_alap_kulcs", None)
                st.toast("✅ Tanult árrések alkalmazva az új tételekre!")
                st.rerun()

        editor_kulcs = f"tetelek_editor_{len(st.session_state['tetelek'])}_{aktiv_eur}_{teljes_szkt}_{kerekit_lepes}"
        if "editor_alap_df" not in st.session_state or st.session_state.get("editor_alap_kulcs") != editor_kulcs:
            df_uj = pd.DataFrame(st.session_state["tetelek"]).sort_values(by="Terméknév", key=lambda x: x.str.lower()).reset_index(drop=True)
            df_uj["Összes db"] = df_uj["Egység (Box)"].fillna(1) * df_uj["Db / Egység"].fillna(1)
            suly_osszeg = (df_uj["Összes db"] * df_uj["Súlyozás"]).sum()
            beker_br_l, szall_l, vegso_l, elad_l, haszon_l = list(), list(), list(), list(), list()
            for _, row in df_uj.iterrows():
                db = float(row["Összes db"] or 0)
                beker_br = round(float(row["Alapár"] or 0) * float(row["EUR szorzó"] or 1) * float(row["ÁFA szorzó"] or 1))
                suly = float(row["Súlyozás"] or 0)
                szall_egyseg = round((teljes_szkt / suly_osszeg) * suly) if (suly_osszeg > 0 and suly > 0) else 0
                vegso_beker = beker_br + szall_egyseg
                fix_ar = float(row["Fix eladási ár"] or 0)
                if fix_ar > 0:
                    eladasi = round(fix_ar)
                else:
                    eladasi = kerekit_ar(vegso_beker * float(row["Haszon szorzó"] or 1.30), kerekit_lepes)
                beker_br_l.append(beker_br)
                szall_l.append(szall_egyseg)
                vegso_l.append(vegso_beker)
                elad_l.append(eladasi)
                haszon_l.append(round((eladasi - vegso_beker) * db))

            df_uj["Bruttó ár (Ft)"] = beker_br_l
            df_uj["Szállítás/db (Ft)"] = szall_l
            df_uj["Bekerülési ár (Ft)"] = vegso_l
            df_uj["Eladási ár (Ft)"] = elad_l
            df_uj["Össz. haszon (Ft)"] = haszon_l
            st.session_state["editor_alap_df"] = df_uj
            st.session_state["editor_alap_kulcs"] = editor_kulcs

        lathato_oszlopok = [
            "Terméknév", "Kategória", "Egység (Box)", "Db / Egység", "Összes db",
            "Bekerülési ár (Ft)", "Haszon szorzó", "Fix eladási ár", "Eladási ár (Ft)", "Össz. haszon (Ft)"
        ]
        csak_olvashato = ["Összes db", "Bekerülési ár (Ft)", "Eladási ár (Ft)", "Össz. haszon (Ft)"]

        szerkesztett_df = st.data_editor(
            st.session_state["editor_alap_df"],
            column_order=lathato_oszlopok,
            disabled=csak_olvashato,
            use_container_width=True,
            num_rows="dynamic",
            key=editor_kulcs
        )

        szerkesztett_df = szerkesztett_df[
            szerkesztett_df["Terméknév"].notna() & (szerkesztett_df["Terméknév"].astype(str).str.strip() != "")
        ].reset_index(drop=True)

        szerkesztett_df["Egység (Box)"] = szerkesztett_df["Egység (Box)"].apply(lambda x: int(round(szamra_konvertal(x))) or 1)
        szerkesztett_df["Db / Egység"] = szerkesztett_df["Db / Egység"].apply(lambda x: int(round(szamra_konvertal(x))) or 1)
        szerkesztett_df["Összes db"] = szerkesztett_df["Egység (Box)"] * szerkesztett_df["Db / Egység"]
        szerkesztett_df["Súlyozás"] = szerkesztett_df["Súlyozás"].apply(szamra_konvertal)

        suly_osszeg = (szerkesztett_df["Összes db"] * szerkesztett_df["Súlyozás"]).sum()
        beker_br_l, szall_l, vegso_l, elad_l, haszon_l = list(), list(), list(), list(), list()
        for _, row in szerkesztett_df.iterrows():
            db = szamra_konvertal(row.get("Összes db", 0))
            alapar = szamra_konvertal(row.get("Alapár", 0))
            eur_sz = szamra_konvertal(row.get("EUR szorzó", 1)) or 1.0
            afa_sz = szamra_konvertal(row.get("ÁFA szorzó", 1)) or 1.0
            beker_br = round(alapar * eur_sz * afa_sz)
            suly = szamra_konvertal(row.get("Súlyozás", 0))
            szall_egyseg = round((teljes_szkt / suly_osszeg) * suly) if (suly_osszeg > 0 and suly > 0) else 0
            vegso_beker = beker_br + szall_egyseg
            fix_ar = szamra_konvertal(row.get("Fix eladási ár", 0))
            haszon_sz = szamra_konvertal(row.get("Haszon szorzó", 1.30)) or 1.30
            if fix_ar > 0:
                eladasi = round(fix_ar)
            else:
                eladasi = kerekit_ar(vegso_beker * haszon_sz, kerekit_lepes)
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
        szerkesztett_df["Mar_kiszamolt"] = szerkesztett_df.get("Mar_kiszamolt", pd.Series(False, index=szerkesztett_df.index)).fillna(False)
        szerkesztett_df["Számlaszám"] = szerkesztett_df.get("Számlaszám", pd.Series("", index=szerkesztett_df.index)).fillna("")

        mentendo_oszlopok = [
            "Terméknév", "Kategória", "Egység (Box)", "Db / Egység", "Összes db",
            "Cserép", "Hossz", "Alapár", "EUR szorzó", "ÁFA szorzó",
            "Súlyozás", "Haszon szorzó", "Fix eladási ár", "Mar_kiszamolt", "Számlaszám"
        ]
        st.session_state["tetelek"] = szerkesztett_df[mentendo_oszlopok].to_dict("records")

        if st.button("🔄 Táblázat oszlopainak frissítése (újraszámolás)", use_container_width=True):
            st.session_state.pop("editor_alap_df", None)
            st.session_state.pop("editor_alap_kulcs", None)
            st.rerun()

        m1, m2, m3 = st.columns(3)
        m1.metric("Összes növény", f"{int(szerkesztett_df['Összes db'].sum()):,} db".replace(",", " "))
        m2.metric("Összes bekerülés", f"{int((szerkesztett_df['Bekerülési ár (Ft)'] * szerkesztett_df['Összes db']).sum()):,} Ft".replace(",", " "))
        m3.metric("Tervezett haszon", f"{int(szerkesztett_df['Össz. haszon (Ft)'].sum()):,} Ft".replace(",", " "))

        with st.expander("➕ Korábbi kiszámolt Excel hozzáfűzése (táblázathoz és összesítőhöz)"):
            korabbi_xlsx = st.file_uploader("Korábbi virag_kalkulacio_...xlsx fájl:", type=["xlsx"], key=f"korabbi_kat_up_{st.session_state.get('korabbi_up_key', 0)}")
            if korabbi_xlsx and st.button("📥 Korábbi Excel sorainak hozzáadása a listához", use_container_width=True):
                try:
                    xl_k = pd.ExcelFile(korabbi_xlsx)
                    lap_nev = "Kalkulacio" if "Kalkulacio" in xl_k.sheet_names else xl_k.sheet_names[0]
                    df_m = xl_k.parse(lap_nev)
                    hozzaadva = 0
                    for _, row in df_m.iterrows():
                        nev = tisztit_termeknev(row.get("Terméknév", ""))
                        if not nev or nev.lower() == "nan":
                            continue
                        box = int(round(szamra_konvertal(row.get("Box", row.get("Egység (Box)", 1))))) or 1
                        db_b = int(round(szamra_konvertal(row.get("Db/Box", row.get("Db / Egység", 1))))) or 1
                        alap = szamra_konvertal(row.get("Alapár", 0))
                        kat = str(row.get("Kategória", "")).strip() if pd.notna(row.get("Kategória")) and str(row.get("Kategória")).strip() else kategoria_felismeres(nev)
                        mentett_eur = szamra_konvertal(row.get("EUR szorzó", 0))
                        alk_eur = aktiv_eur if (mentett_eur > 1.0 or (mentett_eur == 0 and 0 < alap < 100)) else 1.0
                        alk_afa = szamra_konvertal(row.get("ÁFA szorzó", 1.27)) or 1.0
                        eladasi_mentett = int(round(szamra_konvertal(row.get("Eladási ár (+30%)", row.get("Eladási ár (Ft)", 0)))))

                        st.session_state["tetelek"].append({
                            "Terméknév": nev, "Kategória": kat, "Egység (Box)": box, "Db / Egység": db_b,
                            "Összes db": box * db_b, "Cserép": str(row.get("Cserép", "")).strip() if pd.notna(row.get("Cserép")) else "",
                            "Hossz": szamra_konvertal(row.get("Hossz", 0)), "Alapár": alap,
                            "EUR szorzó": alk_eur, "ÁFA szorzó": alk_afa,
                            "Súlyozás": szamra_konvertal(row.get("Súlyozás", 0)), "Haszon szorzó": 1.30,
                            "Fix eladási ár": eladasi_mentett,
                            "Mar_kiszamolt": True,
                            "Számlaszám": str(row.get("Számlaszám", "")).strip() if pd.notna(row.get("Számlaszám")) else ""
                        })
                        hozzaadva += 1

                    if "Box" in df_m.columns:
                        szkt_s = df_m[df_m["Box"].astype(str).str.strip() == "SZKT"]
                        if not szkt_s.empty and szamra_konvertal(szkt_s.iloc[0].get("Összes db", 0)) > 0:
                            uj_szkt = int(round(szamra_konvertal(szkt_s.iloc[0].get("Összes db", 0))))
                            st.session_state["szkt_ft"] = st.session_state.get("szkt_ft", 0) + uj_szkt

                    if hozzaadva > 0:
                        st.session_state.pop("editor_alap_df", None)
                        st.session_state.pop("editor_alap_kulcs", None)
                        st.session_state["korabbi_up_key"] = st.session_state.get("korabbi_up_key", 0) + 1
                        st.rerun()
                    else:
                        st.warning("Nem találtam beolvasható terméksort ebben az Excel fájlban.")
                except Exception as e:
                    st.error(f"Hiba a hozzáfűzéskor: {e}")

        akt_kat = szerkesztett_df.groupby("Kategória", as_index=False).agg(
            Beszerzett_db=("Összes db", "sum"),
            Bekerulesi_ertek_Ft=("Bekerülési ár (Ft)", lambda x: int((x * szerkesztett_df.loc[x.index, "Összes db"]).sum())),
            Tervezett_haszon_Ft=("Össz. haszon (Ft)", "sum")
        )
        if st.session_state["korabbi_kategoria_df"] is not None:
            k_df = st.session_state["korabbi_kategoria_df"].copy()
            if "Kategória" in k_df.columns and "Beszerzett_db" in k_df.columns:
                k_df = k_df[k_df["Kategória"] != "Összesen:"]
                akt_kat = (
                    pd.concat([k_df[["Kategória", "Beszerzett_db", "Bekerulesi_ertek_Ft", "Tervezett_haszon_Ft"]], akt_kat])
                    .groupby("Kategória", as_index=False)
                    .sum()
                )

        excel_bytes = general_kalkulacio_excel(szerkesztett_df, akt_kat, teljes_szkt)
        ma_budapest = datetime.now(ZoneInfo("Europe/Budapest"))
        ma_str = ma_budapest.strftime("%Y_%m_%d")
        akt_honap = ma_budapest.strftime("%Y-%m")

        bc1, bc2, bc3 = st.columns(3)
        with bc1:
            st.download_button(
                "📥 Kész Excel Letöltése (.xlsx)",
                data=excel_bytes,
                file_name=f"virag_kalkulacio_{ma_str}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                type="primary",
                use_container_width=True
            )
        with bc2:
            if st.button("🧠 Aktuális árak megtanulása", use_container_width=True):
                tanult = tanul_tablazatbol(szerkesztett_df, csak_ujak=False)
                st.toast(f"🧠 {tanult} tétel árrése elmentve az okos árazási memóriába!")
        with bc3:
            if st.button(f"☁️ Hozzáadás a havi készlethez ({akt_honap})", use_container_width=True):
                from ful_keszlet import keszlet_felho_betoltes, keszlet_felho_mentes
                keszlet_felho_betoltes(akt_honap)

                # Automatikusan megtanulja az új tételek árazását is
                tanul_tablazatbol(szerkesztett_df, csak_ujak=True)

                uj_kulfoldi_ft = int(round(sum(
                    float(t.get("Egység (Box)", 1)) * float(t.get("Db / Egység", 1)) * float(t.get("Alapár", 0)) * float(t.get("EUR szorzó", 1))
                    for t in uj_tetelek if float(t.get("EUR szorzó", 1)) > 1.0
                ) + (osszes_tr_eur * aktiv_eur)))
                st.session_state["keszlet_kulfoldi_netto_ft"] = st.session_state.get("keszlet_kulfoldi_netto_ft", 0) + uj_kulfoldi_ft

                uj_besz = szerkesztett_df.groupby("Kategória", as_index=False)["Összes db"].sum().rename(columns={"Összes db": "Beszerzett_db"})
                if st.session_state["keszlet_beszerzes_df"] is not None:
                    uj_besz = pd.concat([st.session_state["keszlet_beszerzes_df"], uj_besz])
                st.session_state["keszlet_beszerzes_df"] = uj_besz.groupby("Kategória", as_index=False)["Beszerzett_db"].sum()
                keszlet_felho_mentes(akt_honap)

                szamlaszamok = {str(s).strip() for s in szerkesztett_df.get("Számlaszám", []) if pd.notna(s) and str(s).strip()}
                if szamlaszamok:
                    from kategoria_seged import github_pipalt_mentes
                    for sz in szamlaszamok:
                        st.session_state["pipalt_szamlak"][sz] = True
                    github_pipalt_mentes(st.session_state["pipalt_szamlak"])
                    st.toast(f"☑️ {len(szamlaszamok)} db számla automatikusan kipipálva az Ellenőrzőben!")

                st.success(f"✅ Sikeresen hozzáadva a(z) {akt_honap} havi készlethez (külföldi nettó: +{uj_kulfoldi_ft:,} Ft)!".replace(",", " "))

        megjelenit_viber_blokk(szerkesztett_df)
    else:
        st.info("👆 Tölts fel egy külföldi Excel számlát, egy korábban kiszámolt Excel fájlt (virag_kalkulacio_...xlsx) a Viber árlista újraküldéséhez, vagy fotózz be egy számlát a kezdéshez!")
