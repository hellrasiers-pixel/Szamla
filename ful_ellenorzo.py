import re
import streamlit as st
import pandas as pd
from datetime import datetime
from zoneinfo import ZoneInfo
from kategoria_seged import github_adatok, github_json_betoltes, github_json_mentes

ALAP_TELJES_SZAVAK = {"shell", "mol", "omv", "nav", "mvm", "eon"}
ALAP_RESZ_SZOVEGEK = [
    "magyar közút", "útdíj", "telekom", "mega-truck", "könyvel",
    "bank", "biztosít", "posta", "yettel", "vodafone", "one magyarország",
    "digi", "vízmű", "csatornázási", "hulladék", "mohu", "generali", "allianz", "groupama"
]

def _rezsi_szotar_betoltes():
    if "egyeni_rezsi_kiallitok" not in st.session_state:
        adat, sha = github_json_betoltes("rezsi_kiallitok.json")
        if sha:
            st.session_state["gh_sha_rezsi_kiallitok.json"] = sha
        st.session_state["egyeni_rezsi_kiallitok"] = adat if isinstance(adat, dict) else {}

def _rezsi_szotar_mentes():
    github_json_mentes(
        "rezsi_kiallitok.json",
        st.session_state.get("egyeni_rezsi_kiallitok", {}),
        "Rezsi kiallitok listajanak frissitese"
    )

def rezsi_szamla_e(kiallito):
    _rezsi_szotar_betoltes()
    nev = str(kiallito).strip().lower()
    egyeni = st.session_state.get("egyeni_rezsi_kiallitok", {})
    if nev in egyeni:
        return bool(egyeni[nev])
    if any(r in nev for r in ALAP_RESZ_SZOVEGEK):
        return True
    szavak = set(re.split(r"[^a-z0-9áéíóöőúüű]+", nev))
    return bool(szavak & ALAP_TELJES_SZAVAK)

def _formaz_ezres(ertek, tizedes=False):
    if tizedes:
        val = float(ertek)
        egesz, tort = f"{val:.2f}".split(".")
        egesz_str = f"{int(egesz):,}".replace(",", " ")
        return f"{egesz_str}.{tort}"
    val = int(round(float(ertek)))
    return f"{val:,}".replace(",", " ")

def _tagolt_szam_input(cimke, alap_ertek, key, tizedes=False):
    if key not in st.session_state:
        st.session_state[key] = _formaz_ezres(alap_ertek, tizedes=tizedes)

    def _on_change_formaz():
        nyers = str(st.session_state.get(key, "")).strip().replace(" ", "").replace(",", ".")
        if tizedes:
            tisztitott = re.sub(r"[^\d.]", "", nyers)
            try:
                szam = float(tisztitott) if tisztitott else 0.0
            except ValueError:
                szam = 0.0
            st.session_state[key] = _formaz_ezres(szam, tizedes=True)
        else:
            tisztitott = re.sub(r"[^\d]", "", nyers)
            szam = int(tisztitott) if tisztitott else 0
            st.session_state[key] = _formaz_ezres(szam, tizedes=False)

    szoveg = st.text_input(cimke, key=key, on_change=_on_change_formaz)
    nyers = str(szoveg).strip().replace(" ", "").replace(",", ".")
    if tizedes:
        tisztitott = re.sub(r"[^\d.]", "", nyers)
        try:
            return float(tisztitott) if tisztitott else 0.0
        except ValueError:
            return 0.0
    tisztitott = re.sub(r"[^\d]", "", nyers)
    return int(tisztitott) if tisztitott else 0

def _datum_tartomany_szoveg(datum_lista):
    tiszta = []
    for d in datum_lista:
        s = str(d).strip()
        if not s or s.lower() == "nan":
            continue
        m = re.search(r"(\d{4}[.\-/]\d{1,2}[.\-/]\d{1,2})", s)
        if m:
            norm = m.group(1).replace("-", ".").replace("/", ".")
            reszek = norm.split(".")
            if len(reszek) == 3:
                tiszta.append(f"{int(reszek[0]):04d}.{int(reszek[1]):02d}.{int(reszek[2]):02d}.")
    if not tiszta:
        return ""
    tiszta.sort()
    if tiszta[0] == tiszta[-1]:
        return tiszta[0]
    return f"{tiszta[0]} – {tiszta[-1]}"

def _merleg_fajlnev(honap_str):
    return f"merleg_{honap_str.replace('-', '_')}.json"

def merleg_felho_betoltes(honap_str):
    adat, sha = github_json_betoltes(_merleg_fajlnev(honap_str))
    if sha:
        st.session_state[f"gh_sha_{_merleg_fajlnev(honap_str)}"] = sha

    st.session_state["merleg_hetek"] = adat.get("hetek", [0, 0, 0, 0, 0])
    st.session_state["merleg_kulfoldi_kezi_eur"] = float(adat.get("kulfoldi_kezi_eur", 0.0))
    st.session_state["merleg_magyar_kezi_brutto_ft"] = int(adat.get("magyar_kezi_brutto_ft", 0))
    st.session_state["merleg_frissitve"] = adat.get("frissitve", "")

    # Számlázz.hu összesített adatok és dátumtartományok visszatöltése a felhőből
    st.session_state["merleg_mentett_bejovo"] = adat.get("bejovo_ossz", None)
    st.session_state["merleg_mentett_kimeno"] = adat.get("kimeno_ossz", None)
    st.session_state["merleg_bejovo_idoszak"] = adat.get("bejovo_idoszak", "")
    st.session_state["merleg_kimeno_idoszak"] = adat.get("kimeno_idoszak", "")

    # Szöveges beviteli mezők frissítése a betöltött értékekre
    hetek = st.session_state["merleg_hetek"]
    for i in range(5):
        val = int(hetek[i]) if i < len(hetek) else 0
        st.session_state[f"het_bev_txt_{honap_str}_{i}"] = _formaz_ezres(val, tizedes=False)
    st.session_state[f"kezi_kulf_eur_txt_{honap_str}"] = _formaz_ezres(st.session_state["merleg_kulfoldi_kezi_eur"], tizedes=True)
    st.session_state[f"kezi_magyar_txt_{honap_str}"] = _formaz_ezres(st.session_state["merleg_magyar_kezi_brutto_ft"], tizedes=False)
    st.session_state["merleg_betoltott_honap"] = honap_str

def merleg_felho_mentes(honap_str, bejovo_ossz=None, kimeno_ossz=None):
    token, _ = github_adatok()
    if not token:
        return False
    most_str = datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M")
    st.session_state["merleg_frissitve"] = most_str

    if bejovo_ossz is not None:
        st.session_state["merleg_mentett_bejovo"] = bejovo_ossz
    if kimeno_ossz is not None:
        st.session_state["merleg_mentett_kimeno"] = kimeno_ossz

    adat = {
        "hetek": st.session_state.get("merleg_hetek", [0, 0, 0, 0, 0]),
        "kulfoldi_kezi_eur": float(st.session_state.get("merleg_kulfoldi_kezi_eur", 0.0)),
        "magyar_kezi_brutto_ft": int(st.session_state.get("merleg_magyar_kezi_brutto_ft", 0)),
        "bejovo_ossz": st.session_state.get("merleg_mentett_bejovo"),
        "kimeno_ossz": st.session_state.get("merleg_mentett_kimeno"),
        "bejovo_idoszak": st.session_state.get("merleg_bejovo_idoszak", ""),
        "kimeno_idoszak": st.session_state.get("merleg_kimeno_idoszak", ""),
        "frissitve": most_str
    }
    return github_json_mentes(_merleg_fajlnev(honap_str), adat, f"Havi merleg es Afa adatok mentese ({honap_str})")

def torol_bejovo():
    st.session_state["ellenorzo_bejovo_df"] = None
    st.session_state["merleg_mentett_bejovo"] = None
    st.session_state["merleg_bejovo_idoszak"] = ""
    st.session_state["ell_bej_key"] = st.session_state.get("ell_bej_key", 0) + 1
    honap = st.session_state.get("ell_honap_sel")
    if honap:
        merleg_felho_mentes(honap)

def torol_kimeno():
    st.session_state["ellenorzo_kimeno_df"] = None
    st.session_state["merleg_mentett_kimeno"] = None
    st.session_state["merleg_kimeno_idoszak"] = ""
    st.session_state["ell_kim_key"] = st.session_state.get("ell_kim_key", 0) + 1
    honap = st.session_state.get("ell_honap_sel")
    if honap:
        merleg_felho_mentes(honap)

def megjelenit_ellenorzo(szamra_konvertal, tabla_beolvasas_biztosan):
    st.subheader("🧾 Bejövő Számla Ellenőrző, Külföldi Költségek & Havi ÁFA Mérleg")
    st.caption("Minden havi adatot, dátumtartományt és ÁFA-egyenleget elment a GitHub felhőbe.")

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
        if st.button("🔄 Havi adatok újratöltése felhőből", use_container_width=True):
            st.session_state["merleg_betoltott_honap"] = None
            st.session_state["keszlet_betoltott_honap"] = None
            st.rerun()

    token, _ = github_adatok()
    if token and st.session_state.get("merleg_betoltott_honap") != valasztott_honap:
        merleg_felho_betoltes(valasztott_honap)
    if token and st.session_state.get("keszlet_betoltott_honap") != valasztott_honap:
        from ful_keszlet import keszlet_felho_betoltes
        keszlet_felho_betoltes(valasztott_honap)

    if st.session_state.get("merleg_frissitve"):
        st.caption(f"☁️ Felhőben tárolt mérleg utolsó mentése: **{st.session_state['merleg_frissitve']}**")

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
                kelt_col = next((c for c in df_bej.columns if "kelt" in c.lower() or "teljesítés" in c.lower() or "dátum" in c.lower() or "datum" in c.lower()), None)
                afakulcs_col = next((c for c in df_bej.columns if "áfakulcs" in c.lower() or "afakulcs" in c.lower() or "áfa kulcs" in c.lower()), None)

                if not kiallito_col or not szamlaszam_col:
                    st.error("Nem található 'Kiállító' vagy 'Számlaszám' oszlop ebben a fájlban.")
                else:
                    tisztitott_sorok = []
                    datumok = []
                    for _, r in df_bej.iterrows():
                        szam = str(r[szamlaszam_col]).strip() if pd.notna(r[szamlaszam_col]) else ""
                        kiall = str(r[kiallito_col]).strip() if pd.notna(r[kiallito_col]) else ""
                        if not szam or not kiall or "összesen" in szam.lower() or "összesen" in kiall.lower():
                            continue
                        brutto = szamra_konvertal(r[brutto_col]) if brutto_col else 0.0
                        kulcs_str = str(r[afakulcs_col]).strip().upper() if afakulcs_col and pd.notna(r[afakulcs_col]) else ""
                        if netto_col and pd.notna(r[netto_col]):
                            netto = szamra_konvertal(r[netto_col])
                        elif any(k in kulcs_str for k in ["0", "EUT", "AM", "FAD", "TAM", "AAM"]):
                            netto = brutto
                        else:
                            netto = brutto / 1.27

                        datum = str(r[kelt_col]).strip() if kelt_col and pd.notna(r[kelt_col]) else ""
                        if datum:
                            datumok.append(datum)

                        tisztitott_sorok.append({
                            "Feldolgozva": st.session_state["pipalt_szamlak"].get(szam, False),
                            "Dátum": datum,
                            "Számlaszám": szam,
                            "Kiállító": kiall,
                            "Típus": "Rezsi / Üzemanyag / Útdíj" if rezsi_szamla_e(kiall) else "Növény beszállító",
                            "Nettó (Ft)": int(round(netto)),
                            "Bruttó (Ft)": int(round(brutto))
                        })
                    df_tiszt = pd.DataFrame(tisztitott_sorok)
                    st.session_state["ellenorzo_bejovo_df"] = df_tiszt
                    idoszak_b = _datum_tartomany_szoveg(datumok)
                    st.session_state["merleg_bejovo_idoszak"] = idoszak_b

                    # Összesítők mentése a felhőbe is
                    nov_b = df_tiszt[df_tiszt["Típus"] == "Növény beszállító"]
                    rez_b = df_tiszt[df_tiszt["Típus"] != "Növény beszállító"]
                    bej_ossz = {
                        "noveny_netto": int(nov_b["Nettó (Ft)"].sum()),
                        "noveny_brutto": int(nov_b["Bruttó (Ft)"].sum()),
                        "noveny_db": int(len(nov_b)),
                        "rezsi_netto": int(rez_b["Nettó (Ft)"].sum()),
                        "rezsi_brutto": int(rez_b["Bruttó (Ft)"].sum()),
                        "rezsi_db": int(len(rez_b))
                    }
                    merleg_felho_mentes(valasztott_honap, bejovo_ossz=bej_ossz)
            except Exception as e:
                st.error(f"Hiba a bejövő számlák beolvasásakor: {e}")

        if st.session_state.get("ellenorzo_bejovo_df") is not None or st.session_state.get("merleg_mentett_bejovo") is not None:
            idoszak_sz = st.session_state.get("merleg_bejovo_idoszak", "")
            ido_jelzes = f" | 📅 Időszak: **{idoszak_sz}**" if idoszak_sz else ""
            forras_jelzes = " (aktív táblázat)" if st.session_state.get("ellenorzo_bejovo_df") is not None else " (felhőből betöltve)"
            st.success(f"✅ Bejövő számlák betöltve{forras_jelzes}{ido_jelzes}")
            st.button("🗑️ Bejövő adatok törlése", key="del_ell_bej", on_click=torol_bejovo)

    with ec2:
        st.markdown("#### 2️⃣ Kimenő számlák (Számlázz.hu)")
        kimeno_f = st.file_uploader(
            "Számlázz.hu Kimenő számlák export:",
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
                afakulcs_col = next((c for c in df_kim.columns if "áfakulcs" in c.lower() or "afakulcs" in c.lower() or "áfa kulcs" in c.lower()), None)
                kelt_col = next((c for c in df_kim.columns if "kelt" in c.lower() or "teljesítés" in c.lower() or "dátum" in c.lower() or "datum" in c.lower()), None)

                if not brutto_col:
                    st.error("Nem található 'Bruttó' oszlop a kimenő számlák fájlban.")
                else:
                    afa_netto = 0.0
                    afa_brutto = 0.0
                    eut_netto = 0.0
                    datumok_k = []

                    for _, r in df_kim.iterrows():
                        if szamlaszam_col and (pd.isna(r[szamlaszam_col]) or not str(r[szamlaszam_col]).strip()):
                            continue
                        if not szamlaszam_col and tetel_col and (pd.isna(r[tetel_col]) or not str(r[tetel_col]).strip()):
                            continue
                        if any("összesen" in str(v).lower() for v in r.values if pd.notna(v)):
                            continue

                        if kelt_col and pd.notna(r[kelt_col]):
                            datumok_k.append(str(r[kelt_col]).strip())

                        b_val = szamra_konvertal(r[brutto_col])
                        kulcs_str = str(r[afakulcs_col]).strip().upper() if afakulcs_col and pd.notna(r[afakulcs_col]) else ""
                        n_val_nyers = szamra_konvertal(r[netto_col]) if (netto_col and pd.notna(r[netto_col])) else None

                        eut_e = any(k in kulcs_str for k in ["EUT", "0%", "AM", "FAD", "TAM", "AAM"]) or (kulcs_str == "0")
                        if not eut_e and n_val_nyers is not None and abs(b_val) > 0 and abs(b_val - n_val_nyers) < 1.0:
                            eut_e = True

                        if eut_e:
                            eut_netto += b_val
                        else:
                            n_val = n_val_nyers if n_val_nyers is not None else (b_val / 1.27)
                            afa_netto += n_val
                            afa_brutto += b_val

                    kim_ossz = {
                        "afa_netto": int(round(afa_netto)),
                        "afa_brutto": int(round(afa_brutto)),
                        "eut_netto": int(round(eut_netto))
                    }
                    st.session_state["ellenorzo_kimeno_df"] = kim_ossz
                    idoszak_k = _datum_tartomany_szoveg(datumok_k)
                    st.session_state["merleg_kimeno_idoszak"] = idoszak_k
                    merleg_felho_mentes(valasztott_honap, kimeno_ossz=kim_ossz)
            except Exception as e:
                st.error(f"Hiba a kimenő fájl beolvasásakor: {e}")

        kim_adat = st.session_state.get("ellenorzo_kimeno_df") or st.session_state.get("merleg_mentett_kimeno")
        if kim_adat is not None:
            idoszak_k_sz = st.session_state.get("merleg_kimeno_idoszak", "")
            ido_k_jelzes = f" | 📅 Időszak: **{idoszak_k_sz}**" if idoszak_k_sz else ""
            if isinstance(kim_adat, dict):
                eut_resz = f" | 0% EUT: **{_formaz_ezres(kim_adat.get('eut_netto', 0))} Ft**" if kim_adat.get("eut_netto", 0) > 0 else ""
                st.success(f"✅ Kimenő számlák: **{_formaz_ezres(kim_adat['afa_brutto'])} Ft** (Nettó: {_formaz_ezres(kim_adat['afa_netto'])} Ft){eut_resz}{ido_k_jelzes}")
            else:
                st.success(f"✅ Kimenő számlák: **{_formaz_ezres(kim_adat)} Ft**{ido_k_jelzes}")
            st.button("🗑️ Kimenő adatok törlése", key="del_ell_kim", on_click=torol_kimeno)

    st.divider()
    st.markdown("#### 3️⃣ Külföldi & Kézi Költségek, valamint Heti Bolti Bevételek")
    kc1, kc2 = st.columns(2)

    with kc1:
        st.markdown("**🌍 Külföldi nettó & Kézi magyar költségek**")
        felho_kulfoldi_ft = int(st.session_state.get("keszlet_kulfoldi_netto_ft", 0))
        st.info(f"☁️ Felhőből (Napi kalkulációból mentett) havi külföldi nettó: **{_formaz_ezres(felho_kulfoldi_ft)} Ft**")

        oldalsav_eur = float(st.session_state.get("eur_arfolyam_input", 378.0))
        sub_c1, sub_c2 = st.columns(2)
        with sub_c1:
            kezi_kulf_eur = _tagolt_szam_input(
                "További külföldi nettó (EUR):",
                float(st.session_state.get("merleg_kulfoldi_kezi_eur", 0.0)),
                key=f"kezi_kulf_eur_txt_{valasztott_honap}",
                tizedes=True
            )
        with sub_c2:
            ell_aktiv_eur = _tagolt_szam_input(
                "Alkalmazott EUR árfolyam (Ft):",
                oldalsav_eur,
                key=f"ell_eur_txt_{valasztott_honap}",
                tizedes=True
            )

        st.session_state["merleg_kulfoldi_kezi_eur"] = kezi_kulf_eur
        kezi_kulf_ft = int(round(kezi_kulf_eur * ell_aktiv_eur))
        if kezi_kulf_eur > 0:
            st.caption(f"Átszámítva: **{_formaz_ezres(kezi_kulf_ft)} Ft** ({_formaz_ezres(kezi_kulf_eur, True)} EUR × {_formaz_ezres(ell_aktiv_eur, True)} Ft)")

        osszes_kulfoldi_netto = felho_kulfoldi_ft + kezi_kulf_ft

        kezi_magyar_brutto = _tagolt_szam_input(
            "Várható / kézi magyar bruttó költség (27% ÁFÁ-s, Ft):",
            int(st.session_state.get("merleg_magyar_kezi_brutto_ft", 0)),
            key=f"kezi_magyar_txt_{valasztott_honap}",
            tizedes=False
        )
        st.session_state["merleg_magyar_kezi_brutto_ft"] = kezi_magyar_brutto
        kezi_magyar_netto = int(round(kezi_magyar_brutto / 1.27))
        kezi_magyar_afa = kezi_magyar_brutto - kezi_magyar_netto
        if kezi_magyar_brutto > 0:
            st.caption(f"Ebből nettó költség: **{_formaz_ezres(kezi_magyar_netto)} Ft** | Levonható ÁFA: **{_formaz_ezres(kezi_magyar_afa)} Ft**")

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

    if st.button("💾 Minden havi adat mentése a GitHub felhőbe", type="primary", use_container_width=True):
        if merleg_felho_mentes(valasztott_honap):
            st.toast("✅ Minden havi mérleg, bolti bevétel és ÁFA adat elmentve a felhőbe!")
            st.rerun()

    # === TELJES HAVI ÁFA ÉS EREDMÉNY SZÁMÍTÁS ===
    st.divider()
    st.subheader(f"📊 Teljes Havi Összesítő & Fizetendő ÁFA ({valasztott_honap})")

    idoszak_infok = []
    if st.session_state.get("merleg_bejovo_idoszak"):
        idoszak_infok.append(f"📥 Bejövő számlák időszaka: **{st.session_state['merleg_bejovo_idoszak']}**")
    if st.session_state.get("merleg_kimeno_idoszak"):
        idoszak_infok.append(f"📤 Kimenő számlák időszaka: **{st.session_state['merleg_kimeno_idoszak']}**")
    if idoszak_infok:
        st.info("  |  ".join(idoszak_infok))

    df_b_ell = st.session_state.get("ellenorzo_bejovo_df")
    mentett_bej = st.session_state.get("merleg_mentett_bejovo")

    if df_b_ell is not None:
        noveny_df = df_b_ell[df_b_ell["Típus"] == "Növény beszállító"].copy()
        rezsi_df = df_b_ell[df_b_ell["Típus"] != "Növény beszállító"].copy()
        magyar_noveny_netto = int(noveny_df["Nettó (Ft)"].sum())
        magyar_noveny_brutto = int(noveny_df["Bruttó (Ft)"].sum())
        magyar_rezsi_netto = int(rezsi_df["Nettó (Ft)"].sum())
        magyar_rezsi_brutto = int(rezsi_df["Bruttó (Ft)"].sum())
    elif isinstance(mentett_bej, dict):
        noveny_df = pd.DataFrame()
        rezsi_df = pd.DataFrame()
        magyar_noveny_netto = int(mentett_bej.get("noveny_netto", 0))
        magyar_noveny_brutto = int(mentett_bej.get("noveny_brutto", 0))
        magyar_rezsi_netto = int(mentett_bej.get("rezsi_netto", 0))
        magyar_rezsi_brutto = int(mentett_bej.get("rezsi_brutto", 0))
    else:
        noveny_df = pd.DataFrame()
        rezsi_df = pd.DataFrame()
        magyar_noveny_netto = magyar_noveny_brutto = 0
        magyar_rezsi_netto = magyar_rezsi_brutto = 0

    magyar_bejovo_afa = (magyar_noveny_brutto - magyar_noveny_netto) + (magyar_rezsi_brutto - magyar_rezsi_netto) + kezi_magyar_afa

    kim_adat = st.session_state.get("ellenorzo_kimeno_df") or st.session_state.get("merleg_mentett_kimeno")
    if isinstance(kim_adat, dict):
        kimeno_afa_netto = int(kim_adat.get("afa_netto", kim_adat.get("netto", 0)))
        kimeno_afa_brutto = int(kim_adat.get("afa_brutto", kim_adat.get("brutto", 0)))
        kimeno_eut_netto = int(kim_adat.get("eut_netto", 0))
    elif kim_adat is not None:
        kimeno_afa_brutto = int(kim_adat)
        kimeno_afa_netto = int(round(kimeno_afa_brutto / 1.27))
        kimeno_eut_netto = 0
    else:
        kimeno_afa_netto = kimeno_afa_brutto = kimeno_eut_netto = 0

    bolti_brutto = int(sum(st.session_state.get("merleg_hetek", [0, 0, 0, 0, 0])))
    bolti_netto = int(round(bolti_brutto / 1.27))

    osszes_bevetel_netto = kimeno_afa_netto + kimeno_eut_netto + bolti_netto
    osszes_bevetel_brutto = kimeno_afa_brutto + kimeno_eut_netto + bolti_brutto
    fizetendo_kimeno_afa = (kimeno_afa_brutto - kimeno_afa_netto) + (bolti_brutto - bolti_netto)

    osszes_kiadas_netto = magyar_noveny_netto + magyar_rezsi_netto + kezi_magyar_netto + osszes_kulfoldi_netto
    osszes_kiadas_brutto = magyar_noveny_brutto + magyar_rezsi_brutto + kezi_magyar_brutto + osszes_kulfoldi_netto

    egyenleg_afa = fizetendo_kimeno_afa - magyar_bejovo_afa
    netto_eredmeny = osszes_bevetel_netto - osszes_kiadas_netto

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Összes Bevétel (Bruttó)", f"{_formaz_ezres(osszes_bevetel_brutto)} Ft", f"Nettó: {_formaz_ezres(osszes_bevetel_netto)} Ft")
    m2.metric("Összes Kiadás (Nettó)", f"{_formaz_ezres(osszes_kiadas_netto)} Ft", f"Külföldi: {_formaz_ezres(osszes_kulfoldi_netto)} Ft")
    m3.metric("Fizetendő ÁFA egyenleg", f"{_formaz_ezres(egyenleg_afa)} Ft", f"Fiz.: {_formaz_ezres(fizetendo_kimeno_afa)} | Lev.: {_formaz_ezres(magyar_bejovo_afa)}")
    m4.metric("Nettó Havi Eredmény", f"{_formaz_ezres(netto_eredmeny)} Ft")

    sorok_lista = [
        {"Tétel megnevezése": "➕ Számlázz.hu kimenő számlák (27% ÁFÁ-s)", "Nettó (Ft)": _formaz_ezres(kimeno_afa_netto), "ÁFA (Ft)": _formaz_ezres(kimeno_afa_brutto - kimeno_afa_netto), "Bruttó (Ft)": _formaz_ezres(kimeno_afa_brutto)},
        {"Tétel megnevezése": "➕ Számlázz.hu kimenő 0% EUT (EU-s adómentes)", "Nettó (Ft)": _formaz_ezres(kimeno_eut_netto), "ÁFA (Ft)": "0", "Bruttó (Ft)": _formaz_ezres(kimeno_eut_netto)},
        {"Tétel megnevezése": "➕ Bolti bruttó bevétel (1–5. hét, 27% ÁFÁ-s)", "Nettó (Ft)": _formaz_ezres(bolti_netto), "ÁFA (Ft)": _formaz_ezres(bolti_brutto - bolti_netto), "Bruttó (Ft)": _formaz_ezres(bolti_brutto)},
        {"Tétel megnevezése": "➖ Magyar növény beszállítók", "Nettó (Ft)": _formaz_ezres(-magyar_noveny_netto), "ÁFA (Ft)": _formaz_ezres(-(magyar_noveny_brutto - magyar_noveny_netto)), "Bruttó (Ft)": _formaz_ezres(-magyar_noveny_brutto)},
        {"Tétel megnevezése": "➖ Rezsi / Üzemanyag / Útdíj", "Nettó (Ft)": _formaz_ezres(-magyar_rezsi_netto), "ÁFA (Ft)": _formaz_ezres(-(magyar_rezsi_brutto - magyar_rezsi_netto)), "Bruttó (Ft)": _formaz_ezres(-magyar_rezsi_brutto)},
        {"Tétel megnevezése": "➖ Várható / kézi magyar költség (27% ÁFÁ-s)", "Nettó (Ft)": _formaz_ezres(-kezi_magyar_netto), "ÁFA (Ft)": _formaz_ezres(-kezi_magyar_afa), "Bruttó (Ft)": _formaz_ezres(-kezi_magyar_brutto)},
        {"Tétel megnevezése": "➖ Külföldi nettó számlák (0% ÁFA)", "Nettó (Ft)": _formaz_ezres(-osszes_kulfoldi_netto), "ÁFA (Ft)": "0", "Bruttó (Ft)": _formaz_ezres(-osszes_kulfoldi_netto)},
    ]

    ossz_tabla = pd.DataFrame(sorok_lista)
    st.dataframe(ossz_tabla, use_container_width=True, hide_index=True)

    if df_b_ell is not None and not df_b_ell.empty:
        st.divider()
        with st.expander("⚙️ Kiállító átsorolása (Növény beszállító ⇄ Rezsi / Üzemanyag, felhőbe mentve)"):
            osszes_kiall = sorted(df_b_ell["Kiállító"].unique())
            ac1, ac2, ac3 = st.columns([2, 2, 1])
            with ac1:
                sel_kiall = st.selectbox("Kiállító neve:", osszes_kiall, key="rezsi_atsorol_kiall")
            with ac2:
                cel_tipus = st.radio(
                    "Besorolás:",
                    ["Rezsi / Üzemanyag / Útdíj", "Növény beszállító"],
                    horizontal=True,
                    key="rezsi_atsorol_tipus"
                )
            with ac3:
                st.write("")
                st.write("")
                if st.button("💾 Megjegyzés", use_container_width=True, key="rezsi_atsorol_ment"):
                    _rezsi_szotar_betoltes()
                    rezsi_e = (cel_tipus == "Rezsi / Üzemanyag / Útdíj")
                    st.session_state["egyeni_rezsi_kiallitok"][sel_kiall.strip().lower()] = rezsi_e
                    _rezsi_szotar_mentes()
                    st.session_state["ellenorzo_bejovo_df"]["Típus"] = st.session_state["ellenorzo_bejovo_df"]["Kiállító"].apply(
                        lambda k: "Rezsi / Üzemanyag / Útdíj" if rezsi_szamla_e(k) else "Növény beszállító"
                    )
                    # Frissítjük a felhőben lévő összesítőt is az új besorolás szerint
                    uj_df_b = st.session_state["ellenorzo_bejovo_df"]
                    nov_b = uj_df_b[uj_df_b["Típus"] == "Növény beszállító"]
                    rez_b = uj_df_b[uj_df_b["Típus"] != "Növény beszállító"]
                    bej_ossz = {
                        "noveny_netto": int(nov_b["Nettó (Ft)"].sum()),
                        "noveny_brutto": int(nov_b["Bruttó (Ft)"].sum()),
                        "noveny_db": int(len(nov_b)),
                        "rezsi_netto": int(rez_b["Nettó (Ft)"].sum()),
                        "rezsi_brutto": int(rez_b["Bruttó (Ft)"].sum()),
                        "rezsi_db": int(len(rez_b))
                    }
                    merleg_felho_mentes(valasztott_honap, bejovo_ossz=bej_ossz)
                    st.toast(f"✅ {sel_kiall} ➔ {cel_tipus} (elmentve a felhőbe!)")
                    st.rerun()

    if not noveny_df.empty:
        st.markdown("#### 🌿 Pipálható Magyar Növényszámla Ellenőrzőlista")
        noveny_df["Feldolgozva"] = noveny_df["Számlaszám"].map(lambda s: st.session_state["pipalt_szamlak"].get(s, False))

        megjelenitendo_noveny = noveny_df.copy()
        megjelenitendo_noveny["Nettó (Ft)"] = megjelenitendo_noveny["Nettó (Ft)"].apply(_formaz_ezres)
        megjelenitendo_noveny["Bruttó (Ft)"] = megjelenitendo_noveny["Bruttó (Ft)"].apply(_formaz_ezres)

        szerk_ell = st.data_editor(
            megjelenitendo_noveny,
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
                megjelenitendo_rezsi = rezsi_df.drop(columns=["Feldolgozva"]).copy()
                megjelenitendo_rezsi["Nettó (Ft)"] = megjelenitendo_rezsi["Nettó (Ft)"].apply(_formaz_ezres)
                megjelenitendo_rezsi["Bruttó (Ft)"] = megjelenitendo_rezsi["Bruttó (Ft)"].apply(_formaz_ezres)
                st.dataframe(megjelenitendo_rezsi, use_container_width=True, hide_index=True)
