import re
import streamlit as st
import pandas as pd

TELJES_SZAVAK = {"shell", "mol", "omv", "nav"}
RESZ_SZOVEGEK = ["magyar közút", "útdíj", "telekom", "mega-truck", "könyvel", "bank", "biztosít", "posta"]

def rezsi_szamla_e(kiallito):
    nev = kiallito.lower()
    if any(r in nev for r in RESZ_SZOVEGEK):
        return True
    szavak = set(re.split(r"[^a-z0-9áéíóöőúüű]+", nev))
    return bool(szavak & TELJES_SZAVAK)

def torol_bejovo():
    st.session_state["ellenorzo_bejovo_df"] = None
    st.session_state["ell_bej_key"] = st.session_state.get("ell_bej_key", 0) + 1

def torol_kimeno():
    st.session_state["ellenorzo_kimeno_df"] = None
    st.session_state["ell_kim_key"] = st.session_state.get("ell_kim_key", 0) + 1

def megjelenit_ellenorzo(szamra_konvertal, tabla_beolvasas_biztosan):
    st.subheader("🧾 Számlázz.hu Bejövő Számlák Ellenőrzője & Havi Mérleg")
    st.caption("Szűri az útdíjat, telefont és üzemanyagot, és megjegyzi a pipáidat fülváltáskor is.")

    if "ell_bej_key" not in st.session_state:
        st.session_state["ell_bej_key"] = 0
    if "ell_kim_key" not in st.session_state:
        st.session_state["ell_kim_key"] = 0

    ec1, ec2 = st.columns(2)

    with ec1:
        st.markdown("#### 1️⃣ Bejövő számlák listája")
        bejovo_f = st.file_uploader(
            "Töltsd fel a Számlázz.hu Bejövő számlák exportját:",
            type=["csv", "xls", "xlsx"],
            key=f"ell_bejovo_up_{st.session_state['ell_bej_key']}"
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

                        tisztitott_sorok.append({
                            "Feldolgozva": st.session_state["pipalt_szamlak"].get(szam, False),
                            "Dátum": datum,
                            "Számlaszám": szam,
                            "Kiállító": kiall,
                            "Típus": "Rezsi / Üzemanyag / Útdíj" if rezsi_szamla_e(kiall) else "Növény beszállító",
                            "Nettó (Ft)": int(round(netto)),
                            "Bruttó (Ft)": int(round(brutto))
                        })
                    st.session_state["ellenorzo_bejovo_df"] = pd.DataFrame(tisztitott_sorok)
            except Exception as e:
                st.error(f"Hiba a bejövő számlák beolvasásakor: {e}")

        if st.session_state["ellenorzo_bejovo_df"] is not None:
            st.success("✅ Bejövő számlák betöltve!")
            st.button("🗑️ Bejövő lista törlése", key="del_ell_bej", on_click=torol_bejovo)

    with ec2:
        st.markdown("#### 2️⃣ Kimenő számlák (opcionális, a mérleghez)")
        kimeno_f = st.file_uploader(
            "Töltsd fel a Számlázz.hu Kimenő számlák exportját:",
            type=["csv", "xls", "xlsx"],
            key=f"ell_kimeno_up_{st.session_state['ell_kim_key']}"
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
            st.button("🗑️ Kimenő törlése", key="del_ell_kim", on_click=torol_kimeno)

    if st.session_state["ellenorzo_bejovo_df"] is not None:
        st.divider()
        df_b_ell = st.session_state["ellenorzo_bejovo_df"]
        noveny_df = df_b_ell[df_b_ell["Típus"] == "Növény beszállító"].copy()
        noveny_df["Feldolgozva"] = noveny_df["Számlaszám"].map(lambda s: st.session_state["pipalt_szamlak"].get(s, False))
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
        noveny_df["Feldolgozva"] = noveny_df["Számlaszám"].map(lambda s: st.session_state["pipalt_szamlak"].get(s, False))

        szerk_ell = st.data_editor(
            noveny_df,
            use_container_width=True,
            hide_index=True,
            disabled=["Dátum", "Számlaszám", "Kiállító", "Típus", "Nettó (Ft)", "Bruttó (Ft)"],
            key="ell_editor"
        )
        valtozott_pipa = False
        for _, r in szerk_ell.iterrows():
            szam = r["Számlaszám"]
            uj_allapot = bool(r["Feldolgozva"])
            if st.session_state["pipalt_szamlak"].get(szam, False) != uj_allapot:
                st.session_state["pipalt_szamlak"][szam] = uj_allapot
                valtozott_pipa = True

        if valtozott_pipa:
            from kategoria_seged import github_pipalt_mentes
            github_pipalt_mentes(st.session_state["pipalt_szamlak"])

        st.session_state["ellenorzo_bejovo_df"].loc[noveny_df.index, "Feldolgozva"] = szerk_ell["Feldolgozva"]

        if len(rezsi_df) > 0:
            with st.expander(f"⛽ Kiszűrt rezsi / üzemanyag / útdíj számlák megtekintése ({len(rezsi_df)} db)"):
                st.dataframe(rezsi_df.drop(columns=["Feldolgozva"]), use_container_width=True, hide_index=True)
