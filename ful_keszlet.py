import streamlit as st
import pandas as pd
import io
from datetime import datetime
from zoneinfo import ZoneInfo
from openpyxl import Workbook
from openpyxl.styles import Font
from kategoria_seged import manualis_parosito_ui, github_adatok, github_json_betoltes, github_json_mentes

def havi_fajlnev(honap_str):
    return f"keszlet_{honap_str.replace('-', '_')}.json"

def keszlet_felho_mentes(honap_str):
    token, _ = github_adatok()
    if not token:
        return
    df_b = st.session_state.get("keszlet_beszerzes_df")
    df_e = st.session_state.get("keszlet_eladas_df")
    adat = {
        "beszerzes": df_b.to_dict("records") if df_b is not None else list(),
        "eladas": df_e.to_dict("records") if df_e is not None else list(),
        "kulfoldi_netto_ft": int(st.session_state.get("keszlet_kulfoldi_netto_ft", 0)),
        "frissitve": datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M")
    }
    github_json_mentes(havi_fajlnev(honap_str), adat, f"Havi keszlet frissitese ({honap_str})")

def keszlet_felho_betoltes(honap_str):
    fajlnev = havi_fajlnev(honap_str)
    adat, sha = github_json_betoltes(fajlnev)
    if sha:
        st.session_state[f"gh_sha_{fajlnev}"] = sha
    besz_rec = adat.get("beszerzes", list())
    elad_rec = adat.get("eladas", list())
    st.session_state["keszlet_beszerzes_df"] = pd.DataFrame(besz_rec) if besz_rec else None
    st.session_state["keszlet_eladas_df"] = pd.DataFrame(elad_rec) if elad_rec else None
    st.session_state["keszlet_kulfoldi_netto_ft"] = int(adat.get("kulfoldi_netto_ft", 0))
    st.session_state["keszlet_betoltott_honap"] = honap_str

def torol_keszlet_besz():
    st.session_state["keszlet_beszerzes_df"] = None
    st.session_state["keszlet_kulfoldi_netto_ft"] = 0
    st.session_state["keszlet_besz_hash"] = None
    st.session_state["keszlet_besz_key"] = st.session_state.get("keszlet_besz_key", 0) + 1
    honap = st.session_state.get("keszlet_honap_sel")
    if honap:
        keszlet_felho_mentes(honap)

def torol_keszlet_elad():
    st.session_state["keszlet_eladas_df"] = None
    st.session_state["keszlet_elad_hash"] = None
    st.session_state["keszlet_elad_key"] = st.session_state.get("keszlet_elad_key", 0) + 1
    honap = st.session_state.get("keszlet_honap_sel")
    if honap:
        keszlet_felho_mentes(honap)

def megjelenit_keszlet(KATEGORIA_SZOTAR, kategoria_felismeres, szamra_konvertal, tabla_beolvasas_biztosan):
    st.subheader("📊 Havi Készlet & Számlázz.hu Eladások Összevetése")

    if "keszlet_besz_key" not in st.session_state:
        st.session_state["keszlet_besz_key"] = 0
    if "keszlet_elad_key" not in st.session_state:
        st.session_state["keszlet_elad_key"] = 0

    most = datetime.now(ZoneInfo("Europe/Budapest"))
    honap_opciok = list()
    ev, ho = most.year, most.month
    for _ in range(12):
        honap_opciok.append(f"{ev}-{ho:02d}")
        ho -= 1
        if ho == 0:
            ho = 12
            ev -= 1

    hc1, hc2 = st.columns(2)
    with hc1:
        valasztott_honap = st.selectbox("📅 Vizsgált hónap kiválasztása:", honap_opciok, key="keszlet_honap_sel")
    with hc2:
        st.write("")
        st.write("")
        if st.button("🔄 Havi adatok frissítése felhőből", use_container_width=True):
            st.session_state["keszlet_betoltott_honap"] = None
            st.rerun()

    token, _ = github_adatok()
    if token and st.session_state.get("keszlet_betoltott_honap") != valasztott_honap:
        keszlet_felho_betoltes(valasztott_honap)

    col_b, col_e = st.columns(2)

    with col_b:
        st.markdown("#### 1️⃣ Beszerzés hozzáadása a hónaphoz")
        besz_fajlok = st.file_uploader(
            "Töltsd fel az új kalkulációs Excel(eke)t (hozzáadódik a meglévőhöz):",
            type=["xlsx", "xls", "csv"],
            accept_multiple_files=True,
            key=f"keszlet_besz_up_{st.session_state['keszlet_besz_key']}"
        )
        if besz_fajlok:
            uj_besz_hash = tuple((f.name, f.size) for f in besz_fajlok)
            if st.session_state.get("keszlet_besz_hash") != uj_besz_hash:
                besz_lista = list()
                uj_kulfoldi_osszeg = 0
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
                                if "Kalkulacio" in xl.sheet_names:
                                    df_kalk_lap = xl.parse("Kalkulacio")
                                    if "Számlaszám" in df_kalk_lap.columns:
                                        talalt_szamok = {str(s).strip() for s in df_kalk_lap["Számlaszám"].dropna() if str(s).strip()}
                                        if talalt_szamok:
                                            from kategoria_seged import github_pipalt_mentes
                                            for sz in talalt_szamok:
                                                st.session_state["pipalt_szamlak"][sz] = True
                                            github_pipalt_mentes(st.session_state["pipalt_szamlak"])
                                            st.toast(f"☑️ {len(talalt_szamok)} db számla kipipálva az Ellenőrzőben!")
                                    # Külföldi nettó érték kiolvasása (ahol EUR szorzó > 1)
                                    if "EUR szorzó" in df_kalk_lap.columns and "Alapár" in df_kalk_lap.columns:
                                        for _, rk in df_kalk_lap.iterrows():
                                            if str(rk.get("Box", "")).strip() == "SZKT":
                                                continue
                                            eur_sz = szamra_konvertal(rk.get("EUR szorzó", 1))
                                            if eur_sz > 1.0:
                                                db_k = szamra_konvertal(rk.get("Box", 1)) * szamra_konvertal(rk.get("Db/Box", 1))
                                                uj_kulfoldi_osszeg += int(round(db_k * szamra_konvertal(rk.get("Alapár", 0)) * eur_sz))
                                continue

                        df_t = tabla_beolvasas_biztosan(bf)
                        if "Tétel" not in df_t.columns or "Mennyiség" not in df_t.columns:
                            st.error(f"⚠️ A(z) **{bf.name}** fájl nem tételes lista (hiányzik a 'Tétel' vagy 'Mennyiség' oszlop)!")
                        else:
                            szamlaszam_col = next((c for c in df_t.columns if "számlaszám" in c.lower() or "szamlaszam" in c.lower()), None)
                            uj_pipalt_szamlak = set()
                            kihagyott_szamlak = set()
                            df_t = df_t[df_t["Tétel"].notna()]

                            for _, r in df_t.iterrows():
                                tetel_nev = str(r["Tétel"]).strip()
                                if "összesen" in tetel_nev.lower() or not tetel_nev:
                                    continue

                                if szamlaszam_col and pd.notna(r[szamlaszam_col]):
                                    szam = str(r[szamlaszam_col]).strip()
                                    if szam:
                                        if st.session_state["pipalt_szamlak"].get(szam, False) and szam not in uj_pipalt_szamlak:
                                            kihagyott_szamlak.add(szam)
                                            continue
                                        uj_pipalt_szamlak.add(szam)

                                db = int(round(szamra_konvertal(r["Mennyiség"])))
                                besz_lista.append({
                                    "Kategória": kategoria_felismeres(tetel_nev),
                                    "Beszerzett_db": db
                                })

                            if uj_pipalt_szamlak:
                                from kategoria_seged import github_pipalt_mentes
                                for sz in uj_pipalt_szamlak:
                                    st.session_state["pipalt_szamlak"][sz] = True
                                github_pipalt_mentes(st.session_state["pipalt_szamlak"])
                                st.toast(f"☑️ {len(uj_pipalt_szamlak)} db számla kipipálva és elmentve a felhőbe!")

                            if kihagyott_szamlak:
                                st.info(f"ℹ️ {len(kihagyott_szamlak)} db már korábban feldolgozott (kipipált) számlát átugrottam a duplázás elkerülése miatt.")
                    except Exception as e:
                        st.error(f"Hiba a(z) {bf.name} beolvasásakor: {e}")

                if besz_lista:
                    df_uj = pd.DataFrame(besz_lista)
                    if st.session_state["keszlet_beszerzes_df"] is not None:
                        df_uj = pd.concat([st.session_state["keszlet_beszerzes_df"], df_uj])
                    df_b_ossz = df_uj.groupby("Kategória", as_index=False)["Beszerzett_db"].sum()
                    st.session_state["keszlet_beszerzes_df"] = df_b_ossz
                    st.session_state["keszlet_kulfoldi_netto_ft"] = st.session_state.get("keszlet_kulfoldi_netto_ft", 0) + uj_kulfoldi_osszeg
                    st.session_state["keszlet_besz_hash"] = uj_besz_hash
                    keszlet_felho_mentes(valasztott_honap)
                    st.toast("✅ Beszerzés hozzáadva és elmentve a felhőbe!")

        if st.session_state["keszlet_beszerzes_df"] is not None:
            st.success(f"✅ Havi beszerzés: **{int(st.session_state['keszlet_beszerzes_df']['Beszerzett_db'].sum())} db**")
            st.button("🗑️ Havi beszerzés nullázása", key="del_besz", on_click=torol_keszlet_besz)

    with col_e:
        st.markdown("#### 2️⃣ Számlázz.hu Havi Eladás Frissítése")
        elad_fajl = st.file_uploader(
            "Töltsd fel a Számlázz.hu tételes eladási CSV / Excel fájlt (felülírja a havi eladást):",
            type=["csv", "xls", "xlsx"],
            key=f"keszlet_elad_up_{st.session_state['keszlet_elad_key']}"
        )
        if elad_fajl:
            uj_elad_hash = (elad_fajl.name, elad_fajl.size)
            if st.session_state.get("keszlet_elad_hash") != uj_elad_hash:
                try:
                    df_el = tabla_beolvasas_biztosan(elad_fajl)
                    if "Tétel" not in df_el.columns or "Mennyiség" not in df_el.columns:
                        st.error("⚠️ Ez a fájl nem tételes eladási lista (hiányzik a 'Tétel' vagy 'Mennyiség' oszlop)!")
                    else:
                        elad_lista = list()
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
                            st.session_state["keszlet_elad_hash"] = uj_elad_hash
                            keszlet_felho_mentes(valasztott_honap)
                            st.toast("✅ Eladások frissítve és elmentve a felhőbe!")
                except Exception as e:
                    st.error(f"Hiba az eladási fájl beolvasásakor: {e}")

        if st.session_state["keszlet_eladas_df"] is not None:
            st.success(f"✅ Havi eladás: **{int(st.session_state['keszlet_eladas_df']['Eladott_db'].sum())} db**")
            st.button("🗑️ Havi eladás nullázása", key="del_elad", on_click=torol_keszlet_elad)

        df_b = st.session_state["keszlet_beszerzes_df"]
        df_e = st.session_state["keszlet_eladas_df"]

    if df_b is not None or df_e is not None:
        st.divider()
        manualis_parosito_ui(KATEGORIA_SZOTAR, df_b, df_e, mentes_callback=lambda: keszlet_felho_mentes(valasztott_honap))
        st.subheader(f"📋 Kategóriánkénti Készletmérleg ({valasztott_honap})")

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
            file_name=f"szabad_keszlet_{valasztott_honap.replace('-', '_')}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            type="primary",
            use_container_width=True
        )
    else:
        st.info(f"ℹ️ A(z) **{valasztott_honap}** hónaphoz még nincs mentett készletadat a felhőben. Tölts fel egy beszerzési vagy eladási fájlt a kezdéshez!")
