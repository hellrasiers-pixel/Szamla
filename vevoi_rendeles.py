import json
import urllib.parse
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd
import streamlit as st
from kategoria_seged import github_adatok, github_json_betoltes, github_json_mentes

KINALAT_FAJL = "aktualis_kinalat.json"
RENDELESEK_FAJL = "bejovo_rendelesek.json"


def _biztos_szam(val, alap=0.0):
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return alap
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).replace("\xa0", "").replace(" ", "").replace("Ft", "").replace("LEI", "").replace("RON", "").strip()
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except Exception:
        return alap


def _kinalat_betoltese():
    adat, sha = github_json_betoltes(KINALAT_FAJL)
    if sha:
        st.session_state[f"gh_sha_{KINALAT_FAJL}"] = sha
    return adat if isinstance(adat, dict) else {}


def _rendelesek_betoltese():
    adat, sha = github_json_betoltes(RENDELESEK_FAJL)
    if sha:
        st.session_state[f"gh_sha_{RENDELESEK_FAJL}"] = sha
    if isinstance(adat, dict) and isinstance(adat.get("rendelesek"), list):
        return adat["rendelesek"]
    if isinstance(adat, list):
        return adat
    return []


def _rendelesek_mentese(lista):
    token, _ = github_adatok()
    if not token:
        return False
    csomag = {
        "frissitve": datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M"),
        "rendelesek": lista
    }
    return github_json_mentes(RENDELESEK_FAJL, csomag, "Vevoi rendelesek frissitese")


def megjelenit_vevoi_oldal():
    st.markdown(
        """
        <style>
        .block-container {
            padding-top: 1rem !important;
            padding-left: 0.6rem !important;
            padding-right: 0.6rem !important;
            max-width: 720px !important;
        }
        [data-testid="stDataFrame"] td, [data-testid="stDataFrame"] th {
            font-size: 13px !important;
            padding: 4px 6px !important;
        }
        </style>
        """,
        unsafe_allow_html=True
    )

    if "vevoi_kinalat_cache" not in st.session_state or st.button("🔄 Frissítés / Refresh", use_container_width=True):
        st.session_state["vevoi_kinalat_cache"] = _kinalat_betoltese()

    kinalat_adat = st.session_state.get("vevoi_kinalat_cache", {})
    nyers_tetelek = kinalat_adat.get("tetelek", []) if isinstance(kinalat_adat, dict) else []
    ron_arf = _biztos_szam(kinalat_adat.get("ron_arfolyam", 78.0), 78.0)
    if ron_arf <= 10:
        ron_arf = 78.0
    frissitve_str = kinalat_adat.get("frissitve", "")

    nyelv = st.radio(
        "Nyelv / Language:",
        ["🇭🇺 Magyar (Bruttó Ft)", "🇪🇺 / 🇷🇴 EU / Román (0% VAT - LEI)"],
        horizontal=True,
        label_visibility="collapsed"
    )
    eu_mod = "EU" in nyelv

    if eu_mod:
        st.subheader("🌿 Flower Order & Pre-order")
        if frissitve_str:
            st.caption(f"Updated: {frissitve_str} | 0% VAT EU prices (1 LEI ≈ {ron_arf:.2f} Ft)")
    else:
        st.subheader("🌿 Virág Rendelés & Előrendelés")
        if frissitve_str:
            st.caption(f"Kínálat frissítve: {frissitve_str} | Bruttó árak (27% ÁFÁ-val)")

    if "vevoi_mennyisegek" not in st.session_state:
        st.session_state["vevoi_mennyisegek"] = {}
    if "vevoi_extra_tetelek" not in st.session_state:
        st.session_state["vevoi_extra_tetelek"] = []
    if "vevoi_sikeres_uzenet" not in st.session_state:
        st.session_state["vevoi_sikeres_uzenet"] = None

    # Kínálat feldolgozása
    tetelek = []
    for idx, t in enumerate(nyers_tetelek):
        nev = str(
            t.get("nev")
            or t.get("Terméknév")
            or t.get("Termeknev")
            or t.get("Név")
            or f"Tétel #{idx+1}"
        ).strip()
        kat = str(t.get("kategoria") or t.get("Kategória") or t.get("Kategoria") or "Egyéb").strip()
        brutto_ft = _biztos_szam(
            t.get("brutto_ft")
            or t.get("Eladási ár (Ft)")
            or t.get("Eladasi ar (Ft)")
            or t.get("ar_ft")
            or t.get("Ár")
            or 0
        )
        netto_ft = _biztos_szam(t.get("netto_ft") or (brutto_ft / 1.27))
        netto_lei = _biztos_szam(t.get("netto_lei") or (netto_ft / ron_arf))

        if eu_mod:
            egysegar = round(netto_lei, 2)
        else:
            egysegar = int(round(brutto_ft))

        tid = f"item_{idx}"
        tetelek.append({
            "id": tid,
            "nev": nev,
            "kat": kat,
            "brutto_ft": int(round(brutto_ft)),
            "netto_lei": round(netto_lei, 2),
            "egysegar": egysegar
        })

    # Sikeres rendelés visszajelzés megjelenítése
    if st.session_state["vevoi_sikeres_uzenet"]:
        siker = st.session_state["vevoi_sikeres_uzenet"]
        st.success("✅ Rendelés rögzítve! / Order submitted!")
        st.code(siker["szoveg"], language=None)
        viber_url = f"viber://forward?text={urllib.parse.quote(siker['szoveg'][:900])}"
        st.link_button("🟣 Küldés Viberen / Send on Viber", viber_url, use_container_width=True)
        if st.button("➕ Új rendelés indítása / New order", use_container_width=True):
            st.session_state["vevoi_sikeres_uzenet"] = None
            st.rerun()
        st.divider()

    # Felső fix blokk: Vevő adatok + Beküldés
    with st.container(border=True):
        c1, c2 = st.columns(2)
        with c1:
            vevo_nev = st.text_input(
                "Name / Company *" if eu_mod else "Név / Cég *",
                placeholder="Pl. Virágbolt Szeged",
                key="vevo_nev_inp"
            )
        with c2:
            vevo_megj = st.text_input(
                "Note / Delivery time" if eu_mod else "Megjegyzés / Átvétel",
                placeholder="Pl. Holnap reggel",
                key="vevo_megj_inp"
            )

        # Összesítés számítása
        valasztott_lista = []
        osszes_db = 0
        osszes_ertek = 0.0

        for t in tetelek:
            db = int(st.session_state["vevoi_mennyisegek"].get(t["id"], 0))
            if db > 0:
                sor_ertek = round(db * t["egysegar"], 2) if eu_mod else int(db * t["egysegar"])
                osszes_db += db
                osszes_ertek += sor_ertek
                valasztott_lista.append({
                    "nev": t["nev"],
                    "db": db,
                    "egysegar": t["egysegar"],
                    "osszeg": sor_ertek,
                    "brutto_ft": t["brutto_ft"],
                    "netto_lei": t["netto_lei"],
                    "egyedi": False
                })

        for ex in st.session_state["vevoi_extra_tetelek"]:
            edb = int(ex.get("db", 0))
            if edb > 0:
                osszes_db += edb
                valasztott_lista.append({
                    "nev": f"[Egyedi] {ex['nev']}",
                    "db": edb,
                    "egysegar": 0,
                    "osszeg": 0,
                    "brutto_ft": 0,
                    "netto_lei": 0,
                    "egyedi": True
                })

        penznem_str = "LEI (0% VAT)" if eu_mod else "Ft"
        ertek_str = f"{osszes_ertek:,.2f} {penznem_str}".replace(",", " ") if eu_mod else f"{int(osszes_ertek):,} Ft".replace(",", " ")

        m1, m2 = st.columns([1, 1])
        m1.markdown(f"**{'Selected' if eu_mod else 'Kiválasztva'}:** `{osszes_db} db` | **{ertek_str}**")
        with m2:
            gomb_felirat = "🚀 Submit Order" if eu_mod else "🚀 Rendelés leadása"
            if st.button(gomb_felirat, type="primary", use_container_width=True):
                if not vevo_nev.strip():
                    st.error("Please enter your name! / Kérlek add meg a neved!")
                elif not valasztott_lista:
                    st.error("Please select at least 1 item! / Legalább 1 tételt válassz ki!")
                else:
                    most_str = datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M")
                    uj_rendeles = {
                        "id": f"ord_{int(datetime.now().timestamp())}",
                        "idopont": most_str,
                        "vevo": vevo_nev.strip(),
                        "megjegyzes": vevo_megj.strip(),
                        "mod": "EU_LEI" if eu_mod else "HU_HUF",
                        "osszes_db": osszes_db,
                        "vegosszeg": round(osszes_ertek, 2) if eu_mod else int(osszes_ertek),
                        "penznem": "LEI" if eu_mod else "Ft",
                        "osszekeszitve": False,
                        "tetelek": valasztott_lista
                    }
                    meglevo = _rendelesek_betoltese()
                    meglevo.insert(0, uj_rendeles)
                    if _rendelesek_mentese(meglevo):
                        sorok_txt = [
                            f"🌿 RENDELÉS - {vevo_nev.strip()} ({most_str})",
                            f"Megjegyzés: {vevo_megj.strip() or '-'}",
                            "--------------------"
                        ]
                        for vt in valasztott_lista:
                            if vt["egyedi"]:
                                sorok_txt.append(f"• {vt['nev']}: {vt['db']} db")
                            else:
                                ar_tag = f"{vt['osszeg']:.2f} LEI" if eu_mod else f"{int(vt['osszeg']):,} Ft".replace(",", " ")
                                sorok_txt.append(f"• {vt['nev']}: {vt['db']} db ({ar_tag})")
                        sorok_txt.append("--------------------")
                        sorok_txt.append(f"Összesen: {osszes_db} db | {ertek_str}")

                        st.session_state["vevoi_sikeres_uzenet"] = {"szoveg": "\n".join(sorok_txt)}
                        st.session_state["vevoi_mennyisegek"] = {}
                        st.session_state["vevoi_extra_tetelek"] = []
                        st.rerun()
                    else:
                        st.error("Mentési hiba! Kérlek próbáld újra.")

    # Kereső és billentyűzetmentes gombos kategória szűrő
    kereses = st.text_input(
        "🔍 Search flower..." if eu_mod else "🔍 Keresés növény nevére...",
        value="",
        key="vevoi_kereso_inp"
    ).strip().lower()

    kategoriak = ["Összes"] + sorted(list({t["kat"] for t in tetelek if t["kat"]}))
    if "vevoi_akt_kat" not in st.session_state or st.session_state["vevoi_akt_kat"] not in kategoriak:
        st.session_state["vevoi_akt_kat"] = "Összes"

    if len(kategoriak) > 1:
        kat_cols = st.columns(min(len(kategoriak), 4))
        for i, k in enumerate(kategoriak):
            with kat_cols[i % 4]:
                aktiv = st.session_state["vevoi_akt_kat"] == k
                if st.button(
                    f"✓ {k}" if aktiv else k,
                    key=f"kat_btn_{i}",
                    type="primary" if aktiv else "secondary",
                    use_container_width=True
                ):
                    st.session_state["vevoi_akt_kat"] = k
                    st.rerun()

    # Szűrt lista összeállítása kompakt táblázathoz
    szurt_sorok = []
    for t in tetelek:
        if st.session_state["vevoi_akt_kat"] != "Összes" and t["kat"] != st.session_state["vevoi_akt_kat"]:
            continue
        if kereses and kereses not in t["nev"].lower() and kereses not in t["kat"].lower():
            continue
        ar_megj = f"{t['egysegar']:.2f} LEI" if eu_mod else f"{int(t['egysegar']):,} Ft".replace(",", " ")
        szurt_sorok.append({
            "_id": t["id"],
            "Növény": t["nev"],
            "Ár": ar_megj,
            "Db": int(st.session_state["vevoi_mennyisegek"].get(t["id"], 0))
        })

    if not szurt_sorok:
        st.info("Nincs találat a szűrésre / No items found.")
    else:
        df_tabla = pd.DataFrame(szurt_sorok)
        st.caption("👇 Írd be a darabszámot közvetlenül a **Db** oszlopba (pl. 50) / Enter quantity in **Db** column:")
        szerk_df = st.data_editor(
            df_tabla[["Növény", "Ár", "Db"]],
            use_container_width=True,
            hide_index=True,
            disabled=["Növény", "Ár"],
            column_config={
                "Növény": st.column_config.TextColumn("Növény / Item", width="large"),
                "Ár": st.column_config.TextColumn("Ár / Price", width="small"),
                "Db": st.column_config.NumberColumn("Db", min_value=0, max_value=5000, step=1, format="%d", width="small")
            },
            key=f"vevoi_tabla_{st.session_state['vevoi_akt_kat']}_{kereses}_{eu_mod}"
        )

        valtozott = False
        for i, row in szerk_df.iterrows():
            tid = szurt_sorok[i]["_id"]
            uj_db = int(row["Db"]) if pd.notna(row["Db"]) else 0
            regi_db = int(st.session_state["vevoi_mennyisegek"].get(tid, 0))
            if uj_db != regi_db:
                st.session_state["vevoi_mennyisegek"][tid] = uj_db
                valtozott = True
        if valtozott:
            st.rerun()

    # Egyedi / nem listás tétel hozzáadása (előrendeléshez is)
    with st.expander("➕ Egyéb / Nem listás tétel hozzáadása (Előrendelés)"):
        ec1, ec2, ec3 = st.columns([3, 1, 1])
        with ec1:
            ex_nev = st.text_input("Növény neve / Item name", key="ex_nev_inp")
        with ec2:
            ex_db = st.number_input("Db", min_value=1, max_value=5000, value=10, step=1, key="ex_db_inp")
        with ec3:
            st.write("")
            st.write("")
            if st.button("Hozzáad", use_container_width=True):
                if ex_nev.strip():
                    st.session_state["vevoi_extra_tetelek"].append({
                        "nev": ex_nev.strip(),
                        "db": int(ex_db)
                    })
                    st.rerun()


def megjelenit_beerkezett_rendelesek():
    st.subheader("🛒 Beérkezett Vevői Rendelések & Előrendelések")

    c_top1, c_top2 = st.columns([1, 1])
    with c_top1:
        if st.button("🔄 Rendelések frissítése felhőből", use_container_width=True):
            st.session_state["admin_rendelesek_cache"] = _rendelesek_betoltese()
            st.rerun()

    if "admin_rendelesek_cache" not in st.session_state:
        st.session_state["admin_rendelesek_cache"] = _rendelesek_betoltese()

    rendelesek = st.session_state.get("admin_rendelesek_cache", [])

    if not rendelesek:
        st.info("Még nem érkezett rendelés a vevői linken keresztül.")
        return

    # 1. AKTÍV SZEDŐLISTA (csak a még NEM kipipált rendelésekből!)
    st.markdown("### 📦 Aktív Szedőlista (Nyitott / Összekészítendő rendelések)")
    szedo_map = {}
    nyitott_db = 0
    for r in rendelesek:
        if r.get("osszekeszitve", False):
            continue
        nyitott_db += 1
        for t in r.get("tetelek", []):
            nev = str(t.get("nev", "Ismeretlen")).strip()
            db = int(t.get("db", 0))
            if db <= 0:
                continue
            if nev not in szedo_map:
                szedo_map[nev] = {"Növény neve": nev, "Összesen (db)": 0, "Vevők": []}
            szedo_map[nev]["Összesen (db)"] += db
            szedo_map[nev]["Vevők"].append(f"{r.get('vevo', '')} ({db} db)")

    if not szedo_map:
        st.success("🎉 Minden beérkezett rendelés össze van készítve (kipipálva)!")
    else:
        st.caption(f"Összesen **{nyitott_db} db** nyitott rendelés alapján:")
        df_szedo = pd.DataFrame([
            {
                "Növény neve": v["Növény neve"],
                "Összesen (db)": v["Összesen (db)"],
                "Kik kérték": ", ".join(v["Vevők"])
            }
            for v in sorted(szedo_map.values(), key=lambda x: x["Növény neve"])
        ])
        st.dataframe(df_szedo, use_container_width=True, hide_index=True)

    st.divider()

    # 2. VEVŐNKÉNTI RÉSZLETES LISTA ÉS KIPIPÁLÁS
    st.markdown("### 👤 Vevőnkénti részletes rendelések")
    valtozott_allapot = False

    for idx, r in enumerate(rendelesek):
        kesz = bool(r.get("osszekeszitve", False))
        ikon = "✅" if kesz else "⏳"
        penznem = r.get("penznem", "Ft")
        veg = r.get("vegosszeg", 0)
        veg_str = f"{veg:,.2f} {penznem}".replace(",", " ") if penznem == "LEI" else f"{int(veg):,} Ft".replace(",", " ")

        with st.container(border=True):
            hc1, hc2, hc3 = st.columns([3, 2, 1])
            with hc1:
                st.markdown(f"**{ikon} {r.get('vevo', 'Ismeretlen')}** — `{r.get('idopont', '')}`")
                if r.get("megjegyzes"):
                    st.caption(f"💬 Megjegyzés: {r['megjegyzes']}")
            with hc2:
                st.markdown(f"**{r.get('osszes_db', 0)} db** | **{veg_str}**")
            with hc3:
                uj_kesz = st.checkbox("Kész", value=kesz, key=f"ord_chk_{r.get('id', idx)}_{idx}")
                if uj_kesz != kesz:
                    rendelesek[idx]["osszekeszitve"] = uj_kesz
                    valtozott_allapot = True

            t_sorok = []
            for t in r.get("tetelek", []):
                ear = t.get("egysegar", 0)
                oss = t.get("osszeg", 0)
                t_sorok.append({
                    "Növény": t.get("nev", ""),
                    "Db": int(t.get("db", 0)),
                    "Egységár": f"{ear} {penznem}" if ear else "Egyedi",
                    "Összesen": f"{oss} {penznem}" if oss else "-"
                })
            if t_sorok:
                st.dataframe(pd.DataFrame(t_sorok), use_container_width=True, hide_index=True)

    if valtozott_allapot:
        st.session_state["admin_rendelesek_cache"] = rendelesek
        _rendelesek_mentese(rendelesek)
        st.rerun()

    st.divider()
    with st.expander("🗑️ Rendelések törlése (nap végi ürítés)"):
        if st.button("Összes beérkezett rendelés végleges törlése", type="secondary"):
            st.session_state["admin_rendelesek_cache"] = []
            _rendelesek_mentese([])
            st.rerun()
