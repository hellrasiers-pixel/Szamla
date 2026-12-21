import streamlit as st
import pandas as pd
import io
import urllib.parse
from datetime import datetime
from zoneinfo import ZoneInfo
from kategoria_seged import github_adatok, github_json_betoltes, github_json_mentes

KINALAT_FAJL = "aktualis_kinalat.json"
RENDELESEK_FAJL = "bejovo_rendelesek.json"


def _ertek_keres(sor_dict, kulcs_reszletek, alap=None):
    for k, v in sor_dict.items():
        kl = str(k).lower().strip()
        for resz in kulcs_reszletek:
            if resz in kl and v is not None and str(v).strip() != "" and str(v).strip().lower() != "nan":
                return v
    return alap


def _szam(ertek, alap=0.0):
    if ertek is None:
        return alap
    try:
        s = str(ertek).replace("Ft", "").replace("LEI", "").replace("RON", "").replace(" ", "").replace("\xa0", "").replace(",", ".").strip()
        return float(s) if s else alap
    except Exception:
        return alap


def _kinalat_normalizalas(nyers_lista):
    tiszta = []
    for i, sor in enumerate(nyers_lista or []):
        if not isinstance(sor, dict):
            continue
        nev = _ertek_keres(sor, ["terméknév", "termeknev", "nev", "név", "megnevez", "item", "product"], "")
        nev = str(nev).strip()
        if not nev:
            for k, v in sor.items():
                if isinstance(v, str) and len(v.strip()) > 1 and "kateg" not in str(k).lower():
                    nev = v.strip()
                    break
        if not nev:
            nev = f"Tétel #{i+1}"

        kat = str(_ertek_keres(sor, ["kategória", "kategoria", "cat"], "Egyéb")).strip()

        brutto_huf = _szam(_ertek_keres(sor, ["eladási ár", "eladasi_ar", "brutto_huf", "ar_huf", "brutto", "ár", "ar", "price"], 0))
        netto_huf = _szam(_ertek_keres(sor, ["netto_huf", "netto_ar", "netto"], 0))
        netto_ron = _szam(_ertek_keres(sor, ["netto_ron", "ar_ron", "lei", "ron"], 0))

        if brutto_huf <= 0 and netto_huf > 0:
            brutto_huf = round(netto_huf * 1.27)
        if netto_huf <= 0 and brutto_huf > 0:
            netto_huf = round(brutto_huf / 1.27)

        tiszta.append({
            "id": str(sor.get("id", f"tetel_{i}")),
            "nev": nev,
            "kategoria": kat if kat else "Egyéb",
            "brutto_huf": int(round(brutto_huf)),
            "netto_huf": int(round(netto_huf)),
            "netto_ron": round(netto_ron, 2)
        })
    return tiszta


def megjelenit_vevoi_oldal():
    st.markdown("""
        <style>
        [data-testid="stSidebar"] {display: none;}
        .block-container {padding-top: 1.2rem; max-width: 900px;}
        </style>
    """, unsafe_allow_html=True)

    nyelv = st.radio(
        "🌐 Nyelv / Language & Currency:",
        ["🇭🇺 Magyar (Bruttó HUF)", "🇪🇺 / 🇷🇴 EU / Román (0% VAT – LEI & HUF)"],
        horizontal=True,
        key="vevo_nyelv_valaszto"
    )
    eu_mod = "EU" in nyelv

    if eu_mod:
        st.title("🌿 Plant Order Form (0% VAT)")
        st.caption("Fill in your name, enter quantities in the table below, and click Submit Order at the top.")
    else:
        st.title("🌿 Növény Rendelés & Előrendelés")
        st.caption("Add meg a neved, írd be a kívánt darabszámokat a táblázatba, majd nyomj a Rendelés leadása gombra.")

    kinalat_adat, _ = github_json_betoltes(KINALAT_FAJL)
    nyers_tetelek = kinalat_adat.get("tetelek", []) if isinstance(kinalat_adat, dict) else []
    ron_arf = _szam(kinalat_adat.get("ron_arfolyam", 78.0), 78.0) if isinstance(kinalat_adat, dict) else 78.0
    if ron_arf <= 0:
        ron_arf = 78.0
    frissitve = kinalat_adat.get("frissitve", "") if isinstance(kinalat_adat, dict) else ""

    tetelek = _kinalat_normalizalas(nyers_tetelek)
    for t in tetelek:
        if t["netto_ron"] <= 0 and t["netto_huf"] > 0:
            t["netto_ron"] = round(t["netto_huf"] / ron_arf, 2)

    if frissitve:
        st.caption(f"🕒 Kínálat frissítve / Updated: {frissitve}")

    if "vevo_mennyisegek" not in st.session_state:
        st.session_state["vevo_mennyisegek"] = {}
    if "vevo_egyedi_lista" not in st.session_state:
        st.session_state["vevo_egyedi_lista"] = []

    # === 1. FIX FELSŐ VEZÉRLŐBLOKK (NÉV + ÖSSZESÍTŐ + KÜLDÉS LEGÖRGETÉS NÉLKÜL) ===
    with st.container(border=True):
        c1, c2 = st.columns(2)
        with c1:
            vevo_nev = st.text_input(
                "👤 Cég / Vevő neve *" if not eu_mod else "👤 Company / Customer Name *",
                placeholder="Pl. Virágbolt Szeged" if not eu_mod else "e.g. Flower Shop Arad",
                key="vevo_nev_inp"
            )
        with c2:
            vevo_megj = st.text_input(
                "📝 Telefonszám / Megjegyzés" if not eu_mod else "📝 Phone / Note",
                placeholder="Pl. Kedd reggeli átvétel" if not eu_mod else "e.g. Pickup Tuesday morning",
                key="vevo_megj_inp"
            )

        # Aktuális kosár számítása
        menny_map = st.session_state["vevo_mennyisegek"]
        egyedi_lista = st.session_state["vevo_egyedi_lista"]

        kivalasztott_tetelek = []
        ossz_db = 0
        ossz_huf = 0
        ossz_ron = 0.0

        for t in tetelek:
            db = int(menny_map.get(t["id"], 0))
            if db > 0:
                ar_huf = t["netto_huf"] if eu_mod else t["brutto_huf"]
                ar_ron = t["netto_ron"]
                sor_huf = db * ar_huf
                sor_ron = round(db * ar_ron, 2)
                ossz_db += db
                ossz_huf += sor_huf
                ossz_ron += sor_ron
                kivalasztott_tetelek.append({
                    "nev": t["nev"],
                    "kategoria": t["kategoria"],
                    "db": db,
                    "egysegar_huf": ar_huf,
                    "egysegar_ron": ar_ron,
                    "osszeg_huf": sor_huf,
                    "osszeg_ron": sor_ron,
                    "egyedi": False
                })

        for e in egyedi_lista:
            db = int(e.get("db", 0))
            if db > 0:
                ossz_db += db
                kivalasztott_tetelek.append({
                    "nev": f"[Egyedi/Pre-order] {e['nev']}",
                    "kategoria": "Egyedi igény",
                    "db": db,
                    "egysegar_huf": 0,
                    "egysegar_ron": 0.0,
                    "osszeg_huf": 0,
                    "osszeg_ron": 0.0,
                    "egyedi": True
                })

        sc1, sc2 = st.columns([2, 1])
        with sc1:
            if eu_mod:
                st.markdown(f"**🛒 Selected:** `{ossz_db} pcs` | **Total (0% VAT):** `{ossz_ron:,.2f} LEI` (`{ossz_huf:,} Ft`)".replace(",", " "))
            else:
                st.markdown(f"**🛒 Kiválasztva:** `{ossz_db} db` | **Végösszeg (Bruttó):** `{ossz_huf:,} Ft`".replace(",", " "))
        with sc2:
            kuldes_gomb = st.button(
                "🚀 Rendelés leadása" if not eu_mod else "🚀 Submit Order",
                type="primary",
                use_container_width=True
            )

        if kuldes_gomb:
            if not vevo_nev.strip():
                st.error("⚠️ Kérlek add meg a neved / céged nevét!" if not eu_mod else "⚠️ Please enter your name / company name!")
            elif not kivalasztott_tetelek:
                st.error("⚠️ Nem választottál ki egyetlen növényt sem!" if not eu_mod else "⚠️ Please select at least one plant!")
            else:
                most_str = datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M")
                uj_rendeles = {
                    "id": f"ord_{int(datetime.now().timestamp())}",
                    "idopont": most_str,
                    "vevo": vevo_nev.strip(),
                    "megjegyzes": vevo_megj.strip(),
                    "tipus": "EU / 0% VAT (LEI)" if eu_mod else "Magyar (Bruttó HUF)",
                    "ossz_db": ossz_db,
                    "ossz_huf": int(ossz_huf),
                    "ossz_ron": round(ossz_ron, 2),
                    "kesz": False,
                    "tetelek": kivalasztott_tetelek
                }
                meglevo, _ = github_json_betoltes(RENDELESEK_FAJL)
                lista = meglevo.get("rendelesek", []) if isinstance(meglevo, dict) else []
                lista.insert(0, uj_rendeles)
                siker = github_json_mentes(RENDELESEK_FAJL, {"rendelesek": lista}, f"Uj rendeles: {vevo_nev.strip()}")
                if siker:
                    st.session_state["utolso_sikeres_rendeles"] = uj_rendeles
                    st.session_state["vevo_mennyisegek"] = {}
                    st.session_state["vevo_egyedi_lista"] = []
                    st.rerun()
                else:
                    st.error("❌ Mentési hiba történt, kérlek próbáld újra!" if not eu_mod else "❌ Error saving order, please try again!")

    if "utolso_sikeres_rendeles" in st.session_state:
        r_ok = st.session_state["utolso_sikeres_rendeles"]
        st.success(
            f"✅ **Rendelésed sikeresen rögzítve ({r_ok['idopont']})!** Köszönjük, {r_ok['vevo']}!"
            if not eu_mod else
            f"✅ **Your order has been submitted ({r_ok['idopont']})!** Thank you, {r_ok['vevo']}!"
        )
        sorok_txt = [f"🌿 RENDELÉS - {r_ok['vevo']} ({r_ok['idopont']})"]
        for it in r_ok["tetelek"]:
            sorok_txt.append(f"- {it['db']} db x {it['nev']}")
        if r_ok.get("megjegyzes"):
            sorok_txt.append(f"Megjegyzés: {r_ok['megjegyzes']}")
        viber_txt = "\n".join(sorok_txt)
        viber_url = "viber://forward?text=" + urllib.parse.quote(viber_txt)
        st.link_button("🟣 Visszaigazolás küldése Viberen / Send via Viber", viber_url)

    # === 2. KERESŐ ÉS KATEGÓRIA SZŰRŐ ===
    st.divider()
    fc1, fc2 = st.columns([2, 1])
    with fc1:
        kereso = st.text_input(
            "🔍 Növény keresése név alapján:" if not eu_mod else "🔍 Search plant by name:",
            placeholder="Írd be a növény nevét..." if not eu_mod else "Type plant name...",
            key="vevo_kereso_inp"
        ).strip().lower()
    with fc2:
        osszes_kat = sorted(list({t["kategoria"] for t in tetelek}))
        val_kat = st.selectbox(
            "📂 Kategória:" if not eu_mod else "📂 Category:",
            ["Összes / All"] + osszes_kat,
            key="vevo_kat_sel"
        )

    # === 3. KOMPAKT TÁBLÁZATOS KÍNÁLAT (NINCS HOSSZÚ GÖRGETÉS) ===
    if not tetelek:
        st.info("Jelenleg nincs feltöltött napi kínálat, de alább egyedi előrendelést bármikor leadhatsz." if not eu_mod else "No daily list uploaded yet, you can still add custom pre-order items below.")
    else:
        szurt = [
            t for t in tetelek
            if (not kereso or kereso in t["nev"].lower())
            and (val_kat == "Összes / All" or t["kategoria"] == val_kat)
        ]

        if not szurt:
            st.warning("Nincs a keresésnek megfelelő növény." if not eu_mod else "No matching plants found.")
        else:
            tabla_sorok = []
            for t in szurt:
                db_akt = int(st.session_state["vevo_mennyisegek"].get(t["id"], 0))
                if eu_mod:
                    tabla_sorok.append({
                        "_id": t["id"],
                        "Plant Name": t["nev"],
                        "Category": t["kategoria"],
                        "Price (LEI, 0% VAT)": f"{t['netto_ron']:.2f} LEI",
                        "Price (HUF, 0% VAT)": f"{t['netto_huf']:,} Ft".replace(",", " "),
                        "Order Qty (pcs)": db_akt
                    })
                else:
                    tabla_sorok.append({
                        "_id": t["id"],
                        "Növény neve": t["nev"],
                        "Kategória": t["kategoria"],
                        "Egységár (Bruttó)": f"{t['brutto_huf']:,} Ft".replace(",", " "),
                        "Rendelt db": db_akt
                    })

            df_v = pd.DataFrame(tabla_sorok)
            qty_col = "Order Qty (pcs)" if eu_mod else "Rendelt db"
            disabled_cols = [c for c in df_v.columns if c not in ["_id", qty_col]]

            szerk_v = st.data_editor(
                df_v,
                use_container_width=True,
                hide_index=True,
                height=440,
                column_config={
                    "_id": None,
                    qty_col: st.column_config.NumberColumn(qty_col, min_value=0, max_value=9999, step=1)
                },
                disabled=disabled_cols,
                key=f"vevo_tabla_ed_{eu_mod}_{kereso}_{val_kat}"
            )

            valtozott = False
            for _, r in szerk_v.iterrows():
                tid = r["_id"]
                uj_db = int(r[qty_col]) if pd.notna(r[qty_col]) else 0
                if int(st.session_state["vevo_mennyisegek"].get(tid, 0)) != uj_db:
                    st.session_state["vevo_mennyisegek"][tid] = uj_db
                    valtozott = True
            if valtozott:
                st.rerun()

    # === 4. EGYEDI / NEM LISTÁS NÖVÉNY HOZZÁADÁSA ===
    with st.expander("➕ Egyéb / Nem listás növény hozzáadása (Előrendelés)" if not eu_mod else "➕ Add Custom / Unlisted Plant (Pre-order)"):
        ec1, ec2, ec3 = st.columns([3, 1, 1])
        with ec1:
            uj_egyedi_nev = st.text_input("Növény neve / Plant name:", key="egyedi_nev_inp")
        with ec2:
            uj_egyedi_db = st.number_input("Db / Pcs:", min_value=1, value=1, step=1, key="egyedi_db_inp")
        with ec3:
            st.write("")
            st.write("")
            if st.button("➕ Hozzáad / Add", use_container_width=True):
                if uj_egyedi_nev.strip():
                    st.session_state["vevo_egyedi_lista"].append({
                        "nev": uj_egyedi_nev.strip(),
                        "db": int(uj_egyedi_db)
                    })
                    st.rerun()

        if st.session_state["vevo_egyedi_lista"]:
            for idx, item in enumerate(st.session_state["vevo_egyedi_lista"]):
                rc1, rc2 = st.columns([4, 1])
                rc1.write(f"• **{item['db']} db** – {item['nev']}")
                if rc2.button("🗑️", key=f"del_egyedi_{idx}"):
                    st.session_state["vevo_egyedi_lista"].pop(idx)
                    st.rerun()


def megjelenit_beerkezett_rendelesek():
    st.subheader("🛒 Beérkezett Vevői Rendelések & Előrendelések")

    c_top1, c_top2 = st.columns([1, 1])
    with c_top1:
        if st.button("🔄 Rendelések frissítése felhőből", use_container_width=True):
            st.rerun()

    adat, _ = github_json_betoltes(RENDELESEK_FAJL)
    rendelesek = adat.get("rendelesek", []) if isinstance(adat, dict) else []

    if not rendelesek:
        st.info("Még nem érkezett vevői rendelés a felhőbe.")
        return

    with c_top2:
        if st.button("🗑️ Összes beérkezett rendelés törlése (Új nap)", use_container_width=True):
            github_json_mentes(RENDELESEK_FAJL, {"rendelesek": []}, "Rendelesek torlese")
            st.toast("🗑️ Rendelések törölve!")
            st.rerun()

    # === 1. ÖSSZESÍTÉS FAJTÁNKÉNT (SZEDŐLISTA) ===
    st.markdown("### 📦 Összesítés fajtánként (Szedőlista)")
    osszesito_map = {}
    for r in rendelesek:
        for t in r.get("tetelek", []):
            nev = t.get("nev", "Ismeretlen növény")
            db = int(t.get("db", 0))
            osszeg_huf = int(t.get("osszeg_huf", 0))
            osszeg_ron = float(t.get("osszeg_ron", 0.0))
            if nev not in osszesito_map:
                osszesito_map[nev] = {"Növény neve": nev, "Összes db": 0, "Összes HUF": 0, "Összes LEI": 0.0}
            osszesito_map[nev]["Összes db"] += db
            osszesito_map[nev]["Összes HUF"] += osszeg_huf
            osszesito_map[nev]["Összes LEI"] += osszeg_ron

    df_szedo = pd.DataFrame(list(osszesito_map.values()))
    if not df_szedo.empty:
        df_szedo = df_szedo.sort_values("Összes db", ascending=False)
        df_szedo_megj = df_szedo.copy()
        df_szedo_megj["Összes HUF"] = df_szedo_megj["Összes HUF"].map(lambda x: f"{x:,} Ft".replace(",", " "))
        df_szedo_megj["Összes LEI"] = df_szedo_megj["Összes LEI"].map(lambda x: f"{x:,.2f} LEI".replace(",", " "))
        st.dataframe(df_szedo_megj, use_container_width=True, hide_index=True)

        # Excel export
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            df_szedo.to_excel(writer, sheet_name="Szedolista", index=False)
            reszletes_sorok = []
            for r in rendelesek:
                for t in r.get("tetelek", []):
                    reszletes_sorok.append({
                        "Időpont": r.get("idopont", ""),
                        "Vevő": r.get("vevo", ""),
                        "Típus": r.get("tipus", ""),
                        "Növény": t.get("nev", ""),
                        "Db": t.get("db", 0),
                        "Egységár (Ft)": t.get("egysegar_huf", 0),
                        "Összeg (Ft)": t.get("osszeg_huf", 0),
                        "Összeg (LEI)": t.get("osszeg_ron", 0.0),
                        "Megjegyzés": r.get("megjegyzes", "")
                    })
            pd.DataFrame(reszletes_sorok).to_excel(writer, sheet_name="Vevonkenti_bontas", index=False)
        st.download_button(
            "📥 Rendelések letöltése Excelben",
            data=buf.getvalue(),
            file_name=f"vevoi_rendelesek_{datetime.now(ZoneInfo('Europe/Budapest')).strftime('%Y_%m_%d')}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )

    # === 2. VEVŐNKÉNTI RÉSZLETES BONTÁS ===
    st.divider()
    st.markdown("### 👤 Vevőnkénti részletes bontás")
    valtozott_allapot = False

    for idx, r in enumerate(rendelesek):
        kesz = bool(r.get("kesz", False))
        ikon = "✅" if kesz else "⏳"
        cim = (
            f"{ikon} **{r.get('vevo', 'Névtelen')}** – {r.get('ossz_db', 0)} db | "
            f"{int(r.get('ossz_huf', 0)):,} Ft ({float(r.get('ossz_ron', 0)):.2f} LEI) | "
            f"🕒 {r.get('idopont', '')}"
        ).replace(",", " ")

        with st.expander(cim, expanded=not kesz):
            if r.get("megjegyzes"):
                st.info(f"📝 Megjegyzés: **{r['megjegyzes']}**")
            st.caption(f"Pénznem / Mód: {r.get('tipus', '')}")

            t_lista = r.get("tetelek", [])
            if t_lista:
                df_r = pd.DataFrame([
                    {
                        "Növény neve": t.get("nev", ""),
                        "Kategória": t.get("kategoria", ""),
                        "Db": int(t.get("db", 0)),
                        "Egységár (Ft)": f"{int(t.get('egysegar_huf', 0)):,} Ft".replace(",", " "),
                        "Összeg (Ft)": f"{int(t.get('osszeg_huf', 0)):,} Ft".replace(",", " "),
                        "Összeg (LEI)": f"{float(t.get('osszeg_ron', 0)):.2f} LEI"
                    }
                    for t in t_lista
                ])
                st.dataframe(df_r, use_container_width=True, hide_index=True)

            uj_kesz = st.checkbox("✅ Összekészítve / Kipipálva", value=kesz, key=f"ord_chk_{r.get('id', idx)}")
            if uj_kesz != kesz:
                rendelesek[idx]["kesz"] = uj_kesz
                valtozott_allapot = True

    if valtozott_allapot:
        github_json_mentes(RENDELESEK_FAJL, {"rendelesek": rendelesek}, "Rendeles allapot frissitve")
        st.rerun()
