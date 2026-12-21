import re
import streamlit as st
import pandas as pd
from datetime import datetime
from zoneinfo import ZoneInfo
from kategoria_seged import github_adatok, github_json_betoltes, github_json_mentes

TELJES_SZAVAK = {"shell", "mol", "omv", "nav", "mvm", "eon", "yettel", "vodafone", "one", "digi"}
RESZ_SZOVEGEK = [
    "magyar közút", "útdíj", "telekom", "mega-truck", "könyvel", "bank",
    "biztosít", "posta", "vízmű", "csatorna", "hulladék", "gáz", "áram",
    "számlázz", "kboss", "google", "facebook", "meta"
]
ADOMENTES_KULCSOK = {"eut", "0", "0%", "am", "aam", "tam", "fad", "atk", "eu", "kbaet"}

def _adomentes_kulcs_e(ertek):
    if ertek is None or pd.isna(ertek):
        return False
    s = str(ertek).strip().lower().replace(" ", "")
    if not s:
        return False
    if s in ADOMENTES_KULCSOK:
        return True
    return any(k in s for k in ["eut", "0%", "adómentes", "fordított"])

def _rezsi_szabalyok_betoltese():
    if "sajat_rezsi_kiallitok" not in st.session_state:
        st.session_state["sajat_rezsi_kiallitok"] = {}
    if not st.session_state.get("github_rezsi_betoltve", False):
        token, _ = github_adatok()
        if token:
            adat, sha = github_json_betoltes("rezsi_kiallitok.json")
            if sha:
                st.session_state["gh_sha_rezsi_kiallitok.json"] = sha
            if isinstance(adat, dict):
                st.session_state["sajat_rezsi_kiallitok"].update(adat)
        st.session_state["github_rezsi_betoltve"] = True

def _rezsi_szabalyok_mentese():
    token, _ = github_adatok()
    if not token:
        return
    github_json_mentes(
        "rezsi_kiallitok.json",
        st.session_state.get("sajat_rezsi_kiallitok", {}),
        "Sajat rezsi kiallito szabalyok frissitese"
    )

def rezsi_szamla_e(kiallito):
    _rezsi_szabalyok_betoltese()
    nev = str(kiallito).strip().lower()
    if not nev:
        return False

    sajat = st.session_state.get("sajat_rezsi_kiallitok", {})
    if nev in sajat:
        return bool(sajat[nev])

    if any(r in nev for r in RESZ_SZOVEGEK):
        return True
    szavak = set(re.split(r"[^a-z0-9áéíóöőúüű]+", nev))
    return bool(szavak & TELJES_SZAVAK)

def _merleg_fajlnev(honap_str):
    return f"merleg_{honap_str.replace('-', '_')}.json"

def _formaz_egesz(ertek):
    szam = int(round(float(ertek or 0)))
    return f"{szam:,}".replace(",", " ")

def _formaz_tizedes(ertek):
    szam = float(ertek or 0.0)
    if szam.is_integer():
        return f"{int(szam):,}".replace(",", " ")
    egesz, tort = f"{szam:.2f}".split(".")
    return f"{int(egesz):,}".replace(",", " ") + "," + tort

def _tagolt_szam_input(cimke, alap_ertek, key, tizedes=False):
    if key not in st.session_state:
        st.session_state[key] = _formaz_tizedes(alap_ertek) if tizedes else _formaz_egesz(alap_ertek)

    def _on_change():
        nyers = str(st.session_state.get(key, "")).strip()
        if not nyers:
            st.session_state[key] = "0"
            return
        tisztitott = re.sub(r"[^\d.,-]", "", nyers.replace(",", "."))
        try:
            val = max(0.0, float(tisztitott)) if tisztitott else 0.0
        except ValueError:
            val = 0.0
        st.session_state[key] = _formaz_tizedes(val) if tizedes else _formaz_egesz(val)

    szoveg = st.text_input(cimke, key=key, on_change=_on_change)
    tisztitott = re.sub(r"[^\d.,-]", "", str(szoveg).replace(",", "."))
    try:
        val = max(0.0, float(tisztitott)) if tisztitott else 0.0
    except ValueError:
        val = 0.0
    return val if tizedes else int(round(val))

def merleg_felho_betoltes(honap_str):
    adat, sha = github_json_betoltes(_merleg_fajlnev(honap_str))
    if sha:
        st.session_state[f"gh_sha_{_merleg_fajlnev(honap_str)}"] = sha
    hetek = adat.get("hetek", [0, 0, 0, 0, 0])
    if len(hetek) < 5:
        hetek = list(hetek) + [0] * (5 - len(hetek))
    st.session_state["merleg_hetek"] = hetek
    st.session_state["merleg_kulfoldi_kezi_eur"] = float(adat.get("kulfoldi_kezi_eur", 0.0))
    st.session_state["merleg_kulfoldi_kezi_ft"] = int(adat.get("kulfoldi_kezi_ft", 0))
    st.session_state["merleg_magyar_kezi_brutto_ft"] = int(adat.get("magyar_kezi_brutto_ft", 0))
    st.session_state["merleg_betoltott_honap"] = honap_str

    st.session_state[f"kezi_kulf_eur_txt_{honap_str}"] = _formaz_tizedes(st.session_state["merleg_kulfoldi_kezi_eur"])
    st.session_state[f"kezi_magyar_brutto_txt_{honap_str}"] = _formaz_egesz(st.session_state["merleg_magyar_kezi_brutto_ft"])
    for i in range(5):
        st.session_state[f"het_bev_txt_{honap_str}_{i}"] = _formaz_egesz(hetek[i])

def merleg_felho_mentes(honap_str):
    token, _ = github_adatok()
    if not token:
        return
    adat = {
        "hetek": st.session_state.get("merleg_hetek", [0, 0, 0, 0, 0]),
        "kulfoldi_kezi_eur": float(st.session_state.get("merleg_kulfoldi_kezi_eur", 0.0)),
        "kulfoldi_kezi_ft": int(st.session_state.get("merleg_kulfoldi_kezi_ft", 0)),
        "magyar_kezi_brutto_ft": int(st.session_state.get("merleg_magyar_kezi_brutto_ft", 0)),
        "frissitve": datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M")
    }
    github_json_mentes(_merleg_fajlnev(honap_str), adat, f"Havi merleg es bolti bevetel ({honap_str})")

def torol_bejovo():
    st.session_state["ellenorzo_bejovo_df"] = None
    st.session_state["ell_bej_key"] = st.session_state.get("ell_bej_key", 0) + 1

def torol_kimeno():
    st.session_state["ellenorzo_kimeno_df"] = None
    st.session_state["ell_kim_key"] = st.session_state.get("ell_kim_key", 0) + 1

def megjelenit_ellenorzo(szamra_konvertal, tabla_beolvasas_biztosan):
    _rezsi_szabalyok_betoltese()
    st.subheader("🧾 Bejövő Számla Ellenőrző, Külföldi Költségek & Havi ÁFA Mérleg")
    st.caption("Egyesíti a Számlázz.hu számlákat, a külföldi nettó beszerzéseket, a tervezett magyar költségeket és a heti bolti bevételeket.")

    if "ell_bej_key" not in st.session_state:
        st.session_state["ell_bej_key"] = 0
    if "ell_kim_key" not in st.session_state:
        st.session_state["ell_kim_key"] = 0

    most = datetime.now(ZoneInfo("Europe/Budapest"))
    honap_opciok = []
    ev, ho = most.year, most.month
    for _ in range(12):
        honap_opciok.append(f"{ev}-{ho:02d}")
        ho -= 1
        if ho == 0:
            ho = 12
            ev -= 1

    hc1, hc2 = st.columns([2, 1])
    with hc1:
        valasztott_honap = st.selectbox("📅 Vizsgált hónap (ÁFA és mérleg időszak):", honap_opciok, key="ell_honap_sel")
    with hc2:
        st.write("")
        st.write("")
        if st.button("🔄 Havi mérleg és készlet betöltése felhőből", use_container_width=True):
            st.session_state["merleg_betoltott_honap"] = None
            st.session_state["keszlet_betoltott_honap"] = None
            st.session_state["github_rezsi_betoltve"] = False
            st.rerun()

    token, _ = github_adatok()
    if token and st.session_state.get("merleg_betoltott_honap") != valasztott_honap:
        merleg_felho_betoltes(valasztott_honap)
    if token and st.session_state.get("keszlet_betoltott_honap") != valasztott_honap:
        from ful_keszlet import keszlet_felho_betoltes
        keszlet_felho_betoltes(valasztott_honap)

    ec1, ec2 = st.columns(2)

    with ec1:
        st.markdown("#### 1️⃣ Magyar bejövő számlák (Számlázz.hu)")
        bejovo_f = st.file_uploader(
            "Számlázz.hu Bejövő számlák export:",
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
                afakulcs_col = next((c for c in df_bej.columns if "áfakulcs" in c.lower() or "afakulcs" in c.lower() or "áfa kulcs" in c.lower() or "kulcs" in c.lower()), None)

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
                        adomentes = _adomentes_kulcs_e(r[afakulcs_col]) if afakulcs_col else False
                        if netto_col and pd.notna(r[netto_col]):
                            netto = szamra_konvertal(r[netto_col])
                        else:
                            netto = brutto if adomentes else (brutto / 1.27)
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
            st.success("✅ Magyar bejövő számlák betöltve!")
            st.button("🗑️ Bejövő lista törlése", key="del_ell_bej", on_click=torol_bejovo)

    with ec2:
        st.markdown("#### 2️⃣ Kimenő számlák (Számlázz.hu)")
        kimeno_f = st.file_uploader(
            "Számlázz.hu Kimenő számlák export (számlalista vagy tételes):",
            type=["csv", "xls", "xlsx"],
            key=f"ell_kimeno_up_{st.session_state['ell_kim_key']}"
        )
        if kimeno_f:
            try:
                df_kim = tabla_beolvasas_biztosan(kimeno_f)
                brutto_col = next((c for c in df_kim.columns if "bruttó" in c.lower() or "brutto" in c.lower()), None)
                netto_col = next((c for c in df_kim.columns if "nettó" in c.lower() or "netto" in c.lower()), None)
                szamlaszam_col = next((c for c in df_kim.columns if "számlaszám" in c.lower() or "szamlaszam" in c.lower()), None)
                tetel_col = next((c for c in df_kim.columns if "tétel" in c.lower() or "tetel" in c.lower()), None)
                afakulcs_col = next((c for c in df_kim.columns if "áfakulcs" in c.lower() or "afakulcs" in c.lower() or "áfa kulcs" in c.lower() or "kulcs" in c.lower()), None)

                if not brutto_col:
                    st.error(f"Nem található 'Bruttó' oszlop. Talált oszlopok: {', '.join(df_kim.columns)}")
                else:
                    osszes_brutto = 0.0
                    osszes_netto = 0.0
                    eut_netto = 0.0
                    eut_db = 0
                    for _, r in df_kim.iterrows():
                        # Számlalista esetén a számlaszámot nézzük, tételes exportnál a Tétel oszlopot is elfogadjuk
                        van_azonosito = False
                        if szamlaszam_col and pd.notna(r[szamlaszam_col]) and str(r[szamlaszam_col]).strip():
                            van_azonosito = True
                        elif tetel_col and pd.notna(r[tetel_col]) and str(r[tetel_col]).strip():
                            van_azonosito = True
                        elif not szamlaszam_col and not tetel_col:
                            van_azonosito = True

                        if not van_azonosito:
                            continue
                        if any("összesen" in str(v).lower() for v in r.values if pd.notna(v)):
                            continue

                        b_val = szamra_konvertal(r[brutto_col])
                        n_raw = szamra_konvertal(r[netto_col]) if (netto_col and pd.notna(r[netto_col])) else 0.0

                        # Akkor is EUT / 0%-os, ha az Áfakulcs oszlopban EUT van, VAGY ha Nettó == Bruttó (> 0)
                        adomentes = _adomentes_kulcs_e(r[afakulcs_col]) if afakulcs_col else False
                        if not adomentes and n_raw > 0 and abs(b_val - n_raw) < 1.0:
                            adomentes = True

                        if adomentes:
                            n_val = n_raw if n_raw > 0 else b_val
                            b_val = n_val
                            eut_netto += n_val
                            eut_db += 1
                        elif n_raw > 0:
                            n_val = n_raw
                        else:
                            n_val = b_val / 1.27

                        osszes_brutto += b_val
                        osszes_netto += n_val

                    st.session_state["ellenorzo_kimeno_df"] = {
                        "netto": int(round(osszes_netto)),
                        "brutto": int(round(osszes_brutto)),
                        "eut_netto": int(round(eut_netto)),
                        "eut_db": eut_db
                    }
            except Exception as e:
                st.error(f"Hiba a kimenő fájl beolvasásakor: {e}")

        if st.session_state["ellenorzo_kimeno_df"] is not None:
            kim_adat = st.session_state["ellenorzo_kimeno_df"]
            if isinstance(kim_adat, dict):
                eut_info = f" | Ebből 0% EUT ({kim_adat.get('eut_db', 0)} tétel): {kim_adat.get('eut_netto', 0):,} Ft" if kim_adat.get("eut_netto", 0) > 0 else ""
                st.success(f"✅ Kimenő számlák: **{kim_adat['brutto']:,} Ft** (Nettó: {kim_adat['netto']:,} Ft{eut_info})".replace(",", " "))
            else:
                st.success(f"✅ Kimenő számlák: **{int(kim_adat):,} Ft**".replace(",", " "))
            st.button("🗑️ Kimenő törlése", key="del_ell_kim", on_click=torol_kimeno)

    st.divider()
    st.markdown("#### 3️⃣ Külföldi & Kézi Költségek, valamint Heti Bolti Bevételek")
    kc1, kc2 = st.columns(2)

    with kc1:
        st.markdown("**🌍 Külföldi nettó & Kézi magyar bruttó költségek**")
        felho_kulfoldi_ft = int(st.session_state.get("keszlet_kulfoldi_netto_ft", 0))
        st.info(f"☁️ Felhőből (Napi kalkulációból mentett) havi külföldi nettó: **{felho_kulfoldi_ft:,} Ft**".replace(",", " "))

        oldalsav_eur = float(st.session_state.get("eur_arfolyam_input", 378.0))
        if st.session_state.get("ell_utolso_oldalsav_eur") != oldalsav_eur:
            st.session_state["ell_eur_input"] = oldalsav_eur
            st.session_state["ell_utolso_oldalsav_eur"] = oldalsav_eur

        sub_c1, sub_c2 = st.columns([3, 2])
        with sub_c1:
            kezi_kulfoldi_eur = _tagolt_szam_input(
                "További / kézi külföldi nettó számla (EUR):",
                float(st.session_state.get("merleg_kulfoldi_kezi_eur", 0.0)),
                key=f"kezi_kulf_eur_txt_{valasztott_honap}",
                tizedes=True
            )
        with sub_c2:
            ell_aktiv_eur = st.number_input(
                "Alkalmazott EUR árfolyam (Ft):",
                min_value=100.0,
                max_value=1000.0,
                step=0.5,
                key="ell_eur_input"
            )

        kezi_kulfoldi_ft = int(round(kezi_kulfoldi_eur * ell_aktiv_eur))
        st.session_state["merleg_kulfoldi_kezi_eur"] = kezi_kulfoldi_eur
        st.session_state["merleg_kulfoldi_kezi_ft"] = kezi_kulfoldi_ft
        if kezi_kulfoldi_eur > 0:
            st.caption(f"Átszámítva: **{kezi_kulfoldi_ft:,} Ft** ({_formaz_tizedes(kezi_kulfoldi_eur)} EUR × {ell_aktiv_eur:.2f} Ft)".replace(",", " "))

        osszes_kulfoldi_netto = felho_kulfoldi_ft + kezi_kulfoldi_ft

        kezi_magyar_brutto = _tagolt_szam_input(
            "Kézi / még várható magyar bruttó költség (27% ÁFÁ-s, Ft):",
            int(st.session_state.get("merleg_magyar_kezi_brutto_ft", 0)),
            key=f"kezi_magyar_brutto_txt_{valasztott_honap}",
            tizedes=False
        )
        st.session_state["merleg_magyar_kezi_brutto_ft"] = kezi_magyar_brutto
        kezi_magyar_netto = int(round(kezi_magyar_brutto / 1.27))
        kezi_magyar_afa = kezi_magyar_brutto - kezi_magyar_netto

    with kc2:
        st.markdown("**🏪 Heti bolti bruttó bevételek (27% ÁFÁ-s)**")
        hetek_alap = st.session_state.get("merleg_hetek", [0, 0, 0, 0, 0])
        if len(hetek_alap) < 5:
            hetek_alap = list(hetek_alap) + [0] * (5 - len(hetek_alap))

        uj_hetek = []
        w_cols = st.columns(5)
        for i in range(5):
            with w_cols[i]:
                val = _tagolt_szam_input(
                    f"{i+1}. hét (Ft)",
                    int(hetek_alap[i]),
                    key=f"het_bev_txt_{valasztott_honap}_{i}",
                    tizedes=False
                )
                uj_hetek.append(val)
        st.session_state["merleg_hetek"] = uj_hetek

    if st.button("💾 Heti bolti bevételek és kézi költségek mentése felhőbe", use_container_width=True):
        merleg_felho_mentes(valasztott_honap)
        st.toast("✅ Havi mérleg adatok elmentve a felhőbe!")

    st.divider()
    st.subheader(f"📊 Teljes Havi Összesítő & Fizetendő ÁFA ({valasztott_honap})")

    df_b_ell = st.session_state.get("ellenorzo_bejovo_df")
    if df_b_ell is not None:
        df_b_ell["Típus"] = df_b_ell["Kiállító"].apply(
            lambda k: "Rezsi / Üzemanyag / Útdíj" if rezsi_szamla_e(k) else "Növény beszállító"
        )
        noveny_df = df_b_ell[df_b_ell["Típus"] == "Növény beszállító"].copy()
        rezsi_df = df_b_ell[df_b_ell["Típus"] != "Növény beszállító"].copy()
        magyar_noveny_netto = int(noveny_df["Nettó (Ft)"].sum())
        magyar_noveny_brutto = int(noveny_df["Bruttó (Ft)"].sum())
        magyar_rezsi_netto = int(rezsi_df["Nettó (Ft)"].sum())
        magyar_rezsi_brutto = int(rezsi_df["Bruttó (Ft)"].sum())
    else:
        noveny_df = pd.DataFrame()
        rezsi_df = pd.DataFrame()
        magyar_noveny_netto = magyar_noveny_brutto = 0
        magyar_rezsi_netto = magyar_rezsi_brutto = 0

    magyar_bejovo_afa = (magyar_noveny_brutto - magyar_noveny_netto) + (magyar_rezsi_brutto - magyar_rezsi_netto) + kezi_magyar_afa

    kim_adat = st.session_state.get("ellenorzo_kimeno_df")
    if isinstance(kim_adat, dict):
        kimeno_netto = kim_adat["netto"]
        kimeno_brutto = kim_adat["brutto"]
        eut_netto_ossz = kim_adat.get("eut_netto", 0)
    elif kim_adat is not None:
        kimeno_brutto = int(kim_adat)
        kimeno_netto = int(round(kimeno_brutto / 1.27))
        eut_netto_ossz = 0
    else:
        kimeno_netto = kimeno_brutto = eut_netto_ossz = 0

    belfoldi_kimeno_netto = kimeno_netto - eut_netto_ossz
    belfoldi_kimeno_brutto = kimeno_brutto - eut_netto_ossz

    bolti_brutto = int(sum(st.session_state.get("merleg_hetek", [0, 0, 0, 0, 0])))
    bolti_netto = int(round(bolti_brutto / 1.27))

    osszes_bevetel_netto = kimeno_netto + bolti_netto
    osszes_bevetel_brutto = kimeno_brutto + bolti_brutto
    fizetendo_kimeno_afa = osszes_bevetel_brutto - osszes_bevetel_netto

    osszes_kiadas_netto = magyar_noveny_netto + magyar_rezsi_netto + kezi_magyar_netto + osszes_kulfoldi_netto
    osszes_kiadas_brutto = magyar_noveny_brutto + magyar_rezsi_brutto + kezi_magyar_brutto + osszes_kulfoldi_netto

    egyenleg_afa = fizetendo_kimeno_afa - magyar_bejovo_afa
    netto_eredmeny = osszes_bevetel_netto - osszes_kiadas_netto

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Összes Bevétel (Bruttó)", f"{osszes_bevetel_brutto:,} Ft".replace(",", " "), f"Nettó: {osszes_bevetel_netto:,} Ft".replace(",", " "))
    m2.metric("Összes Kiadás (Nettó)", f"{osszes_kiadas_netto:,} Ft".replace(",", " "), f"Külföldi: {osszes_kulfoldi_netto:,} Ft".replace(",", " "))
    m3.metric("Fizetendő ÁFA egyenleg", f"{egyenleg_afa:,} Ft".replace(",", " "), f"Fiz. ÁFA: {fizetendo_kimeno_afa:,} | Levonh.: {magyar_bejovo_afa:,}".replace(",", " "))
    m4.metric("Nettó Havi Eredmény", f"{netto_eredmeny:,} Ft".replace(",", " "))

    sorok_lista = [
        {"Tétel megnevezése": "➕ Számlázz.hu kimenő számlák (27% ÁFA)", "Nettó (Ft)": belfoldi_kimeno_netto, "ÁFA (Ft)": belfoldi_kimeno_brutto - belfoldi_kimeno_netto, "Bruttó (Ft)": belfoldi_kimeno_brutto},
        {"Tétel megnevezése": "➕ Számlázz.hu kimenő 0% EUT (EU-s adómentes)", "Nettó (Ft)": eut_netto_ossz, "ÁFA (Ft)": 0, "Bruttó (Ft)": eut_netto_ossz},
        {"Tétel megnevezése": "➕ Bolti bruttó bevétel (1–5. hét)", "Nettó (Ft)": bolti_netto, "ÁFA (Ft)": bolti_brutto - bolti_netto, "Bruttó (Ft)": bolti_brutto},
        {"Tétel megnevezése": "➖ Magyar növény beszállítók", "Nettó (Ft)": -magyar_noveny_netto, "ÁFA (Ft)": -(magyar_noveny_brutto - magyar_noveny_netto), "Bruttó (Ft)": -magyar_noveny_brutto},
        {"Tétel megnevezése": "➖ Rezsi / Üzemanyag / Útdíj", "Nettó (Ft)": -magyar_rezsi_netto, "ÁFA (Ft)": -(magyar_rezsi_brutto - magyar_rezsi_netto), "Bruttó (Ft)": -magyar_rezsi_brutto},
        {"Tétel megnevezése": "➖ Kézi / várható magyar költség (27% ÁFA)", "Nettó (Ft)": -kezi_magyar_netto, "ÁFA (Ft)": -kezi_magyar_afa, "Bruttó (Ft)": -kezi_magyar_brutto},
        {"Tétel megnevezése": "➖ Külföldi nettó számlák (0% ÁFA)", "Nettó (Ft)": -osszes_kulfoldi_netto, "ÁFA (Ft)": 0, "Bruttó (Ft)": -osszes_kulfoldi_netto},
    ]

    ossz_tabla = pd.DataFrame(sorok_lista)
    st.dataframe(
        ossz_tabla.style.format({
            "Nettó (Ft)": _formaz_egesz,
            "ÁFA (Ft)": _formaz_egesz,
            "Bruttó (Ft)": _formaz_egesz,
        }),
        use_container_width=True,
        hide_index=True
    )

    if df_b_ell is not None and not df_b_ell.empty:
        st.divider()
        st.markdown("#### 🌿 Pipálható Magyar Növényszámla Ellenőrzőlista")

        with st.expander("⚙️ Kiállító átsorolása (Növény beszállító ⇄ Rezsi / Üzemanyag / Útdíj)"):
            osszes_kiallito = sorted(df_b_ell["Kiállító"].dropna().unique().tolist())
            rc1, rc2, rc3 = st.columns([2, 2, 1])
            with rc1:
                val_kiall = st.selectbox("Válassz kiállítót:", osszes_kiallito, key="rezsi_atsorol_kiall")
            with rc2:
                akt_rezsi_e = rezsi_szamla_e(val_kiall)
                alap_idx = 1 if akt_rezsi_e else 0
                uj_kat = st.radio(
                    "Besorolás:",
                    ["Növény beszállító", "Rezsi / Üzemanyag / Útdíj"],
                    index=alap_idx,
                    horizontal=True,
                    key=f"rezsi_radio_{val_kiall}"
                )
            with rc3:
                st.write("")
                st.write("")
                if st.button("💾 Megjegyzés", use_container_width=True, key="rezsi_ment_btn"):
                    st.session_state["sajat_rezsi_kiallitok"][val_kiall.strip().lower()] = (uj_kat == "Rezsi / Üzemanyag / Útdíj")
                    _rezsi_szabalyok_mentese()
                    st.toast(f"✅ Megjegyezve: {val_kiall} ➔ {uj_kat}")
                    st.rerun()

        if not noveny_df.empty:
            noveny_df["Feldolgozva"] = noveny_df["Számlaszám"].map(lambda s: st.session_state["pipalt_szamlak"].get(s, False))

            szerk_ell = st.data_editor(
                noveny_df,
                use_container_width=True,
                hide_index=True,
                disabled=["Dátum", "Számlaszám", "Kiállító", "Típus", "Nettó (Ft)", "Bruttó (Ft)"],
                column_config={
                    "Nettó (Ft)": st.column_config.NumberColumn("Nettó (Ft)", format="localized"),
                    "Bruttó (Ft)": st.column_config.NumberColumn("Bruttó (Ft)", format="localized"),
                },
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
                st.dataframe(
                    rezsi_df.drop(columns=["Feldolgozva"]).style.format({
                        "Nettó (Ft)": _formaz_egesz,
                        "Bruttó (Ft)": _formaz_egesz,
                    }),
                    use_container_width=True,
                    hide_index=True
                )
