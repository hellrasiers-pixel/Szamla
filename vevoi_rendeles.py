import json
import urllib.parse
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd
import streamlit as st
from kategoria_seged import github_adatok, github_json_betoltes, github_json_mentes


def _biztos_szam(ertek):
    if ertek is None:
        return 0.0
    if isinstance(ertek, (int, float)):
        return 0.0 if pd.isna(ertek) else float(ertek)
    s = str(ertek).replace("\xa0", "").replace(" ", "").replace("Ft", "").replace("LEI", "").replace("RON", "").replace(",", ".").strip()
    tisztitott = "".join(c for c in s if c.isdigit() or c in ".-")
    try:
        return float(tisztitott) if tisztitott else 0.0
    except Exception:
        return 0.0


def _formaz_ezres(ertek):
    return f"{int(round(float(ertek))):,}".replace(",", " ")


def _kinalat_betoltes():
    adat, _ = github_json_betoltes("aktualis_kinalat.json")
    if not isinstance(adat, dict):
        return {}, []
    nyers_tetelek = adat.get("tetelek", [])
    if not isinstance(nyers_tetelek, list):
        nyers_tetelek = []

    tiszta_tetelek = []
    for idx, t in enumerate(nyers_tetelek):
        if not isinstance(t, dict):
            continue
        nev = ""
        for k in ["Terméknév", "Termeknev", "nev", "Név", "Megnevezés", "Megnevezes", "Tétel", "Tetel"]:
            val = t.get(k)
            if val is not None and str(val).strip() and str(val).strip().lower() not in ("nan", "none", "növény"):
                nev = str(val).strip()
                break
        if not nev:
            for k, val in t.items():
                if isinstance(val, str) and len(val.strip()) > 2 and k.lower() not in ("kategoria", "kategória", "id"):
                    nev = val.strip()
                    break
        if not nev:
            continue

        ar_huf = 0.0
        for k in ["Eladási ár (Ft)", "Eladasi ar (Ft)", "ar_huf", "Eladási ár", "Egységár", "Ar", "ár"]:
            val = _biztos_szam(t.get(k))
            if val > 0:
                ar_huf = val
                break

        ar_lei = 0.0
        for k in ["ar_lei", "Eladási ár (LEI)", "LEI", "RON"]:
            val = _biztos_szam(t.get(k))
            if val > 0:
                ar_lei = val
                break

        kat = str(t.get("Kategória") or t.get("Kategoria") or t.get("kategoria") or "Egyéb").strip()
        if not kat or kat.lower() in ("nan", "none"):
            kat = "Egyéb"

        tiszta_tetelek.append({
            "id": str(t.get("id") or f"item_{idx}"),
            "nev": nev,
            "ar_huf": int(round(ar_huf)),
            "ar_lei": round(ar_lei, 2),
            "kategoria": kat
        })
    return adat, tiszta_tetelek


def megjelenit_vevoi_oldal():
    st.markdown(
        """
        <style>
        .block-container {
            padding-top: 0.7rem !important;
            padding-left: 0.35rem !important;
            padding-right: 0.35rem !important;
            max-width: 100% !important;
        }
        header[data-testid="stHeader"] { display: none !important; }
        div[data-testid="stDataFrame"], div[data-testid="stDataEditor"] {
            width: 100% !important;
        }
        </style>
        """,
        unsafe_allow_html=True
    )

    kinalat_meta, tetelek = _kinalat_betoltes()
    ron_arfolyam = _biztos_szam(kinalat_meta.get("ron_arfolyam", 78.0))
    if ron_arfolyam <= 1.0:
        ron_arfolyam = 78.0

    nyelv = st.radio(
        "Nyelv / Pénznem:",
        ["🇭🇺 Magyar (Bruttó Ft)", "🇷🇴 / 🇪🇺 EU – Román (0% VAT LEI)"],
        horizontal=True,
        label_visibility="collapsed",
        key="vevoi_nyelv_radio"
    )
    eu_mod = "EU" in nyelv

    if eu_mod:
        st.markdown("### 🌿 Flower Order / Pre-order")
        frissitve = kinalat_meta.get("frissitve", "")
        if frissitve:
            st.caption(f"Updated: {frissitve} | 0% VAT (EU) Prices in LEI")
    else:
        st.markdown("### 🌿 Virág Rendelés / Előrendelés")
        frissitve = kinalat_meta.get("frissitve", "")
        if frissitve:
            st.caption(f"Frissítve: {frissitve} | Bruttó árak (Ft)")

    if "vevoi_kosar" not in st.session_state:
        st.session_state["vevoi_kosar"] = {}
    if "vevoi_extra_tetelek" not in st.session_state:
        st.session_state["vevoi_extra_tetelek"] = []
    if "vevoi_aktiv_kat" not in st.session_state:
        st.session_state["vevoi_aktiv_kat"] = "Összes"

    # Számoljuk az aktuális kosarat
    osszes_db = 0
    osszes_ertek = 0.0
    rendelt_lista = []

    for t in tetelek:
        db = int(st.session_state["vevoi_kosar"].get(t["id"], 0))
        if db > 0:
            egysegar = t["ar_lei"] if t["ar_lei"] > 0 else round((t["ar_huf"] / 1.27) / ron_arfolyam, 2) if eu_mod else t["ar_huf"]
            osszeg = round(db * egysegar, 2) if eu_mod else int(round(db * egysegar))
            osszes_db += db
            osszes_ertek += osszeg
            rendelt_lista.append({
                "nev": t["nev"],
                "db": db,
                "egysegar": egysegar,
                "osszeg": osszeg,
                "penznem": "LEI" if eu_mod else "Ft",
                "extra": False
            })

    for ex in st.session_state["vevoi_extra_tetelek"]:
        db = int(ex.get("db", 0))
        if db > 0:
            osszes_db += db
            rendelt_lista.append({
                "nev": f"[Egyedi] {ex['nev']}",
                "db": db,
                "egysegar": 0,
                "osszeg": 0,
                "penznem": "LEI" if eu_mod else "Ft",
                "extra": True
            })

    # === FELSŐ FIX RENDELŐ ÉS ÖSSZESÍTŐ BLOKK ===
    with st.container(border=True):
        c_nev, c_megj = st.columns(2)
        with c_nev:
            vevo_nev = st.text_input(
                "Name / Company *" if eu_mod else "Név / Virágbolt *",
                placeholder="Pl. Kovács Virág",
                key="vevo_nev_inp"
            )
        with c_megj:
            vevo_megj = st.text_input(
                "Note / Pickup" if eu_mod else "Megjegyzés / Átvétel",
                placeholder="Pl. Holnap reggel",
                key="vevo_megj_inp"
            )

        ertek_str = f"{osszes_ertek:,.2f} LEI" if eu_mod else f"{_formaz_ezres(osszes_ertek)} Ft"
        m1, m2 = st.columns([1.2, 1.3])
        with m1:
            st.markdown(f"**{'Selected' if eu_mod else 'Kosár'}: {osszes_db} db | {ertek_str}**")
        with m2:
            kuldes_gomb = st.button(
                "🚀 Send Order" if eu_mod else "🚀 Rendelés leadása",
                type="primary",
                use_container_width=True
            )

    if kuldes_gomb:
        if not vevo_nev.strip():
            st.error("Please enter your name!" if eu_mod else "Kérlek add meg a neved vagy a bolt nevét!")
        elif not rendelt_lista:
            st.warning("Please enter quantity (Db > 0) for at least one item!" if eu_mod else "Kérlek írj be darabszámot legalább egy növényhez!")
        else:
            most_str = datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M")
            uj_rendeles = {
                "id": f"ord_{int(datetime.now().timestamp())}",
                "idopont": most_str,
                "vevo": vevo_nev.strip(),
                "megjegyzes": vevo_megj.strip(),
                "nyelv": "EU-LEI" if eu_mod else "HU-HUF",
                "osszes_db": osszes_db,
                "osszes_ertek": osszes_ertek,
                "penznem": "LEI" if eu_mod else "Ft",
                "tetelek": rendelt_lista,
                "kesz": False
            }
            meglevo, _ = github_json_betoltes("bejovo_rendelesek.json")
            if not isinstance(meglevo, dict):
                meglevo = {"rendelesek": []}
            lista = meglevo.get("rendelesek", [])
            if not isinstance(lista, list):
                lista = []
            lista.append(uj_rendeles)
            meglevo["rendelesek"] = lista
            siker = github_json_mentes("bejovo_rendelesek.json", meglevo, f"Uj rendeles: {vevo_nev.strip()}")
            if siker:
                st.session_state["utolso_sikeres_rendeles"] = uj_rendeles
                st.session_state["vevoi_kosar"] = {}
                st.session_state["vevoi_extra_tetelek"] = []
                st.rerun()
            else:
                st.error("Hiba történt a mentéskor, kérlek próbáld újra!")

    if "utolso_sikeres_rendeles" in st.session_state and st.session_state["utolso_sikeres_rendeles"]:
        ut = st.session_state["utolso_sikeres_rendeles"]
        st.success("✅ Order received! Thank you!" if eu_mod else "✅ Rendelésed rögzítettük! Köszönjük!")
        sorok_txt = [f"🌿 RENDELÉS – {ut['vevo']} ({ut['idopont']})"]
        if ut.get("megjegyzes"):
            sorok_txt.append(f"Megjegyzés: {ut['megjegyzes']}")
        for item in ut.get("tetelek", []):
            if item.get("extra"):
                sorok_txt.append(f"• {item['nev']}: {item['db']} db")
            else:
                ar_t = f"{item['egysegar']} {item['penznem']}" if item["penznem"] == "LEI" else f"{_formaz_ezres(item['egysegar'])} Ft"
                sorok_txt.append(f"• {item['nev']}: {item['db']} db ({ar_t}/db)")
        veg_t = f"{ut['osszes_ertek']} LEI" if ut["penznem"] == "LEI" else f"{_formaz_ezres(ut['osszes_ertek'])} Ft"
        sorok_txt.append(f"Összesen: {ut['osszes_db']} db | {veg_t}")
        visszaig_szoveg = "\n".join(sorok_txt)

        st.code(visszaig_szoveg, language=None)
        rovid_viber = urllib.parse.quote(visszaig_szoveg[:800])
        st.link_button("🟣 Küldés Viberen (mobil)", f"viber://forward?text={rovid_viber}", use_container_width=True)

    # === KATEGÓRIA GOMBOK (BILLENTYŰZET NÉLKÜL) ÉS KERESŐ ===
    if not tetelek:
        st.info("Jelenleg nincs feltöltött kínálat. Lent tudsz egyedi előrendelést leadni!")
    else:
        kategoriak = ["Összes"] + sorted(list({t["kategoria"] for t in tetelek}))
        akt_kat = st.session_state.get("vevoi_aktiv_kat", "Összes")
        if akt_kat not in kategoriak:
            akt_kat = "Összes"
            st.session_state["vevoi_aktiv_kat"] = "Összes"

        # Kompakt gomb-rács 3 oszlopban, hogy mobilon ne ugorjon fel a billentyűzet
        for i in range(0, len(kategoriak), 3):
            cols = st.columns(3)
            for j, kat_nev in enumerate(kategoriak[i:i+3]):
                with cols[j]:
                    kijelolt = (kat_nev == akt_kat)
                    if st.button(
                        f"{'✓ ' if kijelolt else ''}{kat_nev}",
                        key=f"kat_btn_{kat_nev}",
                        type="primary" if kijelolt else "secondary",
                        use_container_width=True
                    ):
                        st.session_state["vevoi_aktiv_kat"] = kat_nev
                        st.rerun()

        kereso = st.text_input(
            "🔍 Search flower..." if eu_mod else "🔍 Keresés növény nevére...",
            placeholder="Pl. Orchidea, Rózsa...",
            label_visibility="collapsed",
            key="vevoi_kereso_inp"
        ).strip().lower()

        szurt = [
            t for t in tetelek
            if (akt_kat == "Összes" or t["kategoria"] == akt_kat)
            and (not kereso or kereso in t["nev"].lower())
        ]

        if not szurt:
            st.info("Nincs találat erre a szűrésre.")
        else:
            tabla_sorok = []
            for t in szurt:
                egysegar = (
                    (t["ar_lei"] if t["ar_lei"] > 0 else round((t["ar_huf"] / 1.27) / ron_arfolyam, 2))
                    if eu_mod else t["ar_huf"]
                )
                ar_szoveg = f"{egysegar:.2f}" if eu_mod else f"{_formaz_ezres(egysegar)}"
                tabla_sorok.append({
                    "_id": t["id"],
                    "Növény": t["nev"],
                    "LEI" if eu_mod else "Ft": ar_szoveg,
                    "Db": int(st.session_state["vevoi_kosar"].get(t["id"], 0))
                })

            df_mutat = pd.DataFrame(tabla_sorok)
            szerk_df = st.data_editor(
                df_mutat,
                column_order=["Növény", "LEI" if eu_mod else "Ft", "Db"],
                column_config={
                    "Növény": st.column_config.TextColumn(
                        "Flower" if eu_mod else "Növény",
                        width="medium",
                        disabled=True
                    ),
                    "LEI" if eu_mod else "Ft": st.column_config.TextColumn(
                        "LEI" if eu_mod else "Ft",
                        width="small",
                        disabled=True
                    ),
                    "Db": st.column_config.NumberColumn(
                        "Qty" if eu_mod else "Db",
                        min_value=0,
                        max_value=9999,
                        step=1,
                        width="small"
                    )
                },
                hide_index=True,
                use_container_width=True,
                height=min(520, 48 + len(df_mutat) * 36),
                key=f"vevoi_tabla_{akt_kat}_{kereso}_{eu_mod}"
            )

            valtozott = False
            for idx, r in szerk_df.iterrows():
                item_id = df_mutat.loc[idx, "_id"]
                uj_db = int(r["Db"]) if pd.notna(r["Db"]) else 0
                if int(st.session_state["vevoi_kosar"].get(item_id, 0)) != uj_db:
                    st.session_state["vevoi_kosar"][item_id] = uj_db
                    valtozott = True
            if valtozott:
                st.rerun()

    # === EGYEDI / NEM LISTÁS ELŐRENDELÉS ===
    with st.expander("➕ Egyéb / Nem listás növény hozzáadása"):
        ec1, ec2, ec3 = st.columns([2.2, 1, 1])
        with ec1:
            ex_nev = st.text_input("Növény neve", key="ex_nev_inp", label_visibility="collapsed", placeholder="Növény neve...")
        with ec2:
            ex_db = st.number_input("Db", min_value=1, value=1, step=1, key="ex_db_inp", label_visibility="collapsed")
        with ec3:
            if st.button("Hozzáad", use_container_width=True, key="ex_add_btn"):
                if ex_nev.strip():
                    st.session_state["vevoi_extra_tetelek"].append({"nev": ex_nev.strip(), "db": int(ex_db)})
                    st.rerun()

        if st.session_state["vevoi_extra_tetelek"]:
            for i, ex in enumerate(st.session_state["vevoi_extra_tetelek"]):
                xc1, xc2 = st.columns([4, 1])
                xc1.write(f"• **{ex['nev']}** — {ex['db']} db")
                if xc2.button("🗑️", key=f"del_ex_{i}"):
                    st.session_state["vevoi_extra_tetelek"].pop(i)
                    st.rerun()


def megjelenit_beerkezett_rendelesek():
    st.subheader("🛒 Beérkezett Vevői Rendelések & Szedőlista")

    c_top1, c_top2 = st.columns([2, 1])
    with c_top1:
        st.caption("A kipipált rendelések automatikusan levonódnak az Aktív Szedőlistából.")
    with c_top2:
        if st.button("🔄 Rendelések frissítése felhőből", use_container_width=True):
            st.rerun()

    adat, _ = github_json_betoltes("bejovo_rendelesek.json")
    rendelesek = adat.get("rendelesek", []) if isinstance(adat, dict) else []
    if not isinstance(rendelesek, list):
        rendelesek = []

    if not rendelesek:
        st.info("Még nem érkezett be vevői rendelés.")
        return

    # 1. AKTÍV SZEDŐLISTA (CSAK A NEM KIPIPÁLT RENDELÉSEKBŐL!)
    nyitott_rendelesek = [r for r in rendelesek if not r.get("kesz", False)]
    st.markdown(f"#### 📦 Aktív Szedőlista (Nyitott rendelések: {len(nyitott_rendelesek)} db)")

    szedo_map = {}
    for r in nyitott_rendelesek:
        for t in r.get("tetelek", []):
            nev = str(t.get("nev", "Ismeretlen")).strip()
            db = int(t.get("db", 0))
            if db <= 0:
                continue
            if nev not in szedo_map:
                szedo_map[nev] = {"Növény": nev, "Összes db": 0, "Vevők": []}
            szedo_map[nev]["Összes db"] += db
            szedo_map[nev]["Vevők"].append(f"{r.get('vevo', '')} ({db} db)")

    if szedo_map:
        szedo_df = pd.DataFrame([
            {
                "Növény": v["Növény"],
                "Összes db": v["Összes db"],
                "Kik rendelték": ", ".join(v["Vevők"])
            }
            for v in sorted(szedo_map.values(), key=lambda x: x["Növény"])
        ])
        st.dataframe(szedo_df, use_container_width=True, hide_index=True)
    else:
        st.success("🎉 Minden beérkezett rendelés össze van készítve (kipipálva)!")

    st.divider()
    st.markdown("#### 👤 Vevőnkénti részletes bontás")

    valtozott_allapot = False
    for idx, r in enumerate(reversed(rendelesek)):
        eredeti_idx = len(rendelesek) - 1 - idx
        kesz_e = bool(r.get("kesz", False))
        penznem = r.get("penznem", "Ft")
        veg_str = f"{r.get('osszes_ertek', 0)} LEI" if penznem == "LEI" else f"{_formaz_ezres(r.get('osszes_ertek', 0))} Ft"
        fejlec = f"{'✅' if kesz_e else '🟡'} {r.get('vevo', 'Ismeretlen')} — {r.get('osszes_db', 0)} db ({veg_str}) | {r.get('idopont', '')}"

        with st.expander(fejlec, expanded=not kesz_e):
            if r.get("megjegyzes"):
                st.info(f"📝 Megjegyzés: {r['megjegyzes']}")

            tetel_sorok = []
            for t in r.get("tetelek", []):
                ar_val = t.get("egysegar", 0)
                ossz_val = t.get("osszeg", 0)
                tetel_sorok.append({
                    "Növény": t.get("nev", ""),
                    "Db": int(t.get("db", 0)),
                    "Egységár": f"{ar_val} LEI" if penznem == "LEI" else f"{_formaz_ezres(ar_val)} Ft",
                    "Összeg": f"{ossz_val} LEI" if penznem == "LEI" else f"{_formaz_ezres(ossz_val)} Ft"
                })
            if tetel_sorok:
                st.dataframe(pd.DataFrame(tetel_sorok), use_container_width=True, hide_index=True)

            bc1, bc2 = st.columns([2, 1])
            with bc1:
                uj_kesz = st.checkbox(
                    "✅ Összekészítve (levonás a szedőlistából)",
                    value=kesz_e,
                    key=f"ord_done_{r.get('id', eredeti_idx)}_{eredeti_idx}"
                )
                if uj_kesz != kesz_e:
                    rendelesek[eredeti_idx]["kesz"] = uj_kesz
                    valtozott_allapot = True
            with bc2:
                if st.button("🗑️ Rendelés törlése", key=f"ord_del_{r.get('id', eredeti_idx)}_{eredeti_idx}", use_container_width=True):
                    rendelesek.pop(eredeti_idx)
                    github_json_mentes("bejovo_rendelesek.json", {"rendelesek": rendelesek}, "Rendeles torlese")
                    st.rerun()

    if valtozott_allapot:
        github_json_mentes("bejovo_rendelesek.json", {"rendelesek": rendelesek}, "Rendeles statusz frissites")
        st.rerun()

    st.divider()
    if st.button("🧹 Összes beérkezett rendelés törlése (nap végi nullázás)", use_container_width=True):
        github_json_mentes("bejovo_rendelesek.json", {"rendelesek": []}, "Napi rendelesek nullazasa")
        st.rerun()
