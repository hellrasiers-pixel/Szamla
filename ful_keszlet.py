import streamlit as st
import pandas as pd
import io
from datetime import datetime
from zoneinfo import ZoneInfo
from openpyxl import Workbook
from openpyxl.styles import Font
from kategoria_seged import manualis_parosito_ui

def torol_keszlet_besz():
    st.session_state["keszlet_beszerzes_df"] = None
    st.session_state["keszlet_besz_key"] = st.session_state.get("keszlet_besz_key", 0) + 1

def torol_keszlet_elad():
    st.session_state["keszlet_eladas_df"] = None
    st.session_state["keszlet_elad_key"] = st.session_state.get("keszlet_elad_key", 0) + 1

def megjelenit_keszlet(KATEGORIA_SZOTAR, kategoria_felismeres, szamra_konvertal, tabla_beolvasas_biztosan):
    st.subheader("📊 Havi Készlet & Számlázz.hu Eladások Összevetése")
    st.caption("A feltöltött fájlok megmaradnak a memóriában akkor is, ha átlépsz egy másik fülre!")

    if "keszlet_besz_key" not in st.session_state:
        st.session_state["keszlet_besz_key"] = 0
    if "keszlet_elad_key" not in st.session_state:
        st.session_state["keszlet_elad_key"] = 0

    col_b, col_e = st.columns(2)

    with col_b:
        st.markdown("#### 1️⃣ Beszerzési Kategória Összesítő")
        besz_fajlok = st.file_uploader(
            "Töltsd fel a kalkulációból letöltött Excel(eke)t vagy a Számlázz.hu tételes bejövő exportot:",
            type=["xlsx", "xls", "csv"],
            accept_multiple_files=True,
            key=f"keszlet_besz_up_{st.session_state['keszlet_besz_key']}"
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
                                    "Kategória": kategoria_felismeres(str(r["Kategória"]).strip()),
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
            st.button("🗑️ Beszerzés törlése", key="del_besz", on_click=torol_keszlet_besz)

    with col_e:
        st.markdown("#### 2️⃣ Számlázz.hu Havi Eladási Export")
        elad_fajl = st.file_uploader(
            "Töltsd fel a Számlázz.hu tételes eladási CSV / Excel fájlt:",
            type=["csv", "xls", "xlsx"],
            key=f"keszlet_elad_up_{st.session_state['keszlet_elad_key']}"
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
            st.button("🗑️ Eladás törlése", key="del_elad", on_click=torol_keszlet_elad)

    df_b = st.session_state["keszlet_beszerzes_df"]
    df_e = st.session_state["keszlet_eladas_df"]

    if df_b is not None or df_e is not None:
        st.divider()
        manualis_parosito_ui(KATEGORIA_SZOTAR, df_b, df_e)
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
