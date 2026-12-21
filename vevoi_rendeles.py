import streamlit as st
import pandas as pd
import io
import urllib.parse
from datetime import datetime
from zoneinfo import ZoneInfo
from kategoria_seged import github_adatok, github_json_betoltes, github_json_mentes

KINALAT_FAJL = "aktualis_kinalat.json"
RENDELESEK_FAJL = "bejovo_rendelesek.json"


def _nyers_ar_szam(val):
    if val is None:
        return 0
    if isinstance(val, (int, float)):
        return int(round(val))
    s = str(val).replace("Ft", "").replace("LEI", "").replace("RON", "").replace(" ", "").replace("\xa0", "").strip()
    if "," in s and "." not in s:
        s = s.split(",")[0]
    elif "." in s and len(s.split(".")[-1]) <= 2:
        s = s.split(".")[0]
    s_tiszta = "".join(ch for ch in s if ch.isdigit() or ch == "-")
    try:
        return int(s_tiszta) if s_tiszta else 0
    except Exception:
        return 0


def _tetelek_normalizalasa(nyers_lista):
    tisztitott = []
    for idx, item in enumerate(nyers_lista):
        if not isinstance(item, dict):
            continue
        nev = ""
        for k in ["termeknev", "Terméknév", "Termeknev", "nev", "Név", "name", "item", "Tétel"]:
            if k in item and str(item[k]).strip() and str(item[k]).strip().lower() != "nan":
                nev = str(item[k]).strip()
                break
        if not nev:
            for k, v in item.items():
                if isinstance(v, str) and v.strip() and k.lower() not in ["kategoria", "kategória", "szamlaszam", "penznem"]:
                    nev = v.strip()
                    break
        if not nev:
            nev = f"Tétel #{idx + 1}"

        brutto_huf = 0
        for k in ["eladasi_ar_huf", "Eladási ár (Ft)", "Eladasi ar (Ft)", "ar_huf", "brutto_huf", "ar", "Ár", "price"]:
            if k in item:
                brutto_huf = _nyers_ar_szam(item[k])
                if brutto_huf > 0:
                    break

        kat = ""
        for k in ["kategoria", "Kategória", "Kategoria", "category"]:
            if k in item and str(item[k]).strip():
                kat = str(item[k]).strip()
                break
        if not kat:
            kat = "Egyéb"

        tisztitott.append({
            "id": idx,
            "termeknev": nev,
            "kategoria": kat,
            "eladasi_ar_huf": brutto_huf
        })
    return tisztitott


def megjelenit_vevoi_oldal():
    st.markdown(
        """
        <style>
            [data-testid="stSidebar"] {display: none;}
            [data-testid="collapsedControl"] {display: none;}
            .block-container {padding-top: 1.2rem; padding-bottom: 2rem; max-width: 900px;}
        </style>
        """,
        unsafe_allow_html=True,
    )

    kinalat_adat, _ = github_json_betoltes(KINALAT_FAJL)
    nyers_lista = kinalat_adat.get("tetelek", []) if isinstance(kinalat_adat, dict) else []
    tetelek = _tetelek_normalizalasa(nyers_lista)
    ron_arfolyam = float(kinalat_adat.get("ron_arfolyam", 78.0)) if isinstance(kinalat_adat, dict) else 78.0
    if ron_arfolyam <= 10:
        ron_arfolyam = 78.0
    frissitve = kinalat_adat.get("frissitve", "") if isinstance(kinalat_adat, dict) else ""

    c_head1, c_head2 = st.columns([2, 1])
    with c_head1:
        st.title("🌸 Rendelés / Pre-order")
        if frissitve:
            st.caption(f"Frissítve / Updated: {frissitve}")
    with c_head2:
        nyelv = st.radio(
            "Nyelv / Language:",
            ["🇭🇺 Magyar (Bruttó HUF)", "🇪🇺 EU / RO (0% VAT - LEI)"],
            key="vevo_nyelv_valaszto"
        )

    eu_mod = "EU" in nyelv

    if not tetelek:
        st.warning(
            "Jelenleg nincs feltöltött napi kínálat. / No active offer list available right now."
        )
        return

    # === 1. FIX FELSŐ VEZÉRLŐBLOKK (NÉV + KÜLDÉS GOMB GÖRGETÉS NÉLKÜL) ===
    with st.container(border=True):
        vc1, vc2 = st.columns([1.2, 1])
        with vc1:
            vevo_nev = st.text_input(
                "👤 Vevő neve / Cégnév *" if not eu_mod else "👤 Customer / Company Name *",
                placeholder="Pl. Virágbolt Szeged / Kovács Anna" if not eu_mod else "e.g. Flower Shop Bucharest",
                key="vevo_nev_input"
            )
        with vc2:
            vevo_megj = st.text_input(
                "📝 Megjegyzés / Átvétel ideje" if not eu_mod else "📝 Note / Delivery time",
                placeholder="Pl. Holnap reggel 7-re" if not eu_mod else "e.g. Tomorrow morning",
                key="vevo_megj_input"
            )

        if "vevo_kosar" not in st.session_state:
            st.session_state["vevo_kosar"] = {}
        if "vevo_egyedi_tetelek" not in st.session_state:
            st.session_state["vevo_egyedi_tetelek"] = []

        # Élő összesítés számolása
        valasztott_lista = []
        osszes_db = 0
        vegosszeg = 0

        for t in tetelek:
            db = int(st.session_state["vevo_kosar"].get(t["id"], 0))
            if db > 0:
                if eu_mod:
                    netto_huf = round(t["eladasi_ar_huf"] / 1.27)
                    egysegar = round(netto_huf / ron_arfolyam, 2)
                    sor_osszeg = round(egysegar * db, 2)
                    penznem_jel = "LEI"
                else:
                    egysegar = int(t["eladasi_ar_huf"])
                    sor_osszeg = egysegar * db
                    penznem_jel = "Ft"

                valasztott_lista.append({
                    "termeknev": t["termeknev"],
                    "db": db,
                    "egysegar": egysegar,
                    "osszeg": sor_osszeg,
                    "penznem": penznem_jel,
                    "egyedi": False
                })
                osszes_db += db
                vegosszeg += sor_osszeg

        for et in st.session_state["vevo_egyedi_tetelek"]:
            edb = int(et.get("db", 0))
            if edb > 0:
                valasztott_lista.append({
                    "termeknev": f"[Egyedi] {et['termeknev']}",
                    "db": edb,
                    "egysegar": 0,
                    "osszeg": 0,
                    "penznem": "LEI" if eu_mod else "Ft",
                    "egyedi": True
                })
                osszes_db += edb

        m1, m2, m3 = st.columns([1, 1.2, 1.3])
        m1.metric("Kiválasztva" if not eu_mod else "Selected", f"{osszes_db} db")
        if eu_mod:
            m2.metric("Becsült végösszeg (0% VAT)", f"{vegosszeg:,.2f} LEI".replace(",", " "))
        else:
            m2.metric("Becsült végösszeg (Bruttó)", f"{int(round(vegosszeg)):,} Ft".replace(",", " "))

        with m3:
            st.write("")
            kuldes_gomb = st.button(
                "🚀 Rendelés leadása" if not eu_mod else "🚀 Submit Order",
                type="primary",
                use_container_width=True
            )

    if kuldes_gomb:
        if not vevo_nev.strip():
            st.error("❌ Kérlek add meg a nevedet! / Please enter your name!")
        elif not valasztott_lista:
            st.error("❌ Legalább 1 tételt válassz ki! / Please select at least 1 item!")
        else:
            most_str = datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M")
            uj_rendeles = {
                "id": f"R_{int(datetime.now().timestamp())}",
                "idopont": most_str,
                "vevo": vevo_nev.strip(),
                "megjegyzes": vevo_megj.strip(),
                "mod": "EU 0% VAT (LEI)" if eu_mod else "HU Bruttó (HUF)",
                "vegosszeg": round(vegosszeg, 2) if eu_mod else int(round(vegosszeg)),
                "penznem": "LEI" if eu_mod else "Ft",
                "tetelek": valasztott_lista,
                "kesz": False
            }
            meglevo_adat, sha = github_json_betoltes(RENDELESEK_FAJL)
            if sha:
                st.session_state[f"gh_sha_{RENDELESEK_FAJL}"] = sha
            lista = meglevo_adat.get("rendelesek", []) if isinstance(meglevo_adat, dict) else []
            lista.append(uj_rendeles)
            siker = github_json_mentes(
                RENDELESEK_FAJL,
                {"rendelesek": lista},
                f"Uj vevoi rendeles: {vevo_nev.strip()}"
            )
            if siker:
                sorok_szoveg = [
                    f"🌸 RENDELÉS - {vevo_nev.strip()} ({most_str})"
                ]
                if vevo_megj.strip():
                    sorok_szoveg.append(f"📝 Megjegyzés: {vevo_megj.strip()}")
                sorok_szoveg.append("-" * 28)
                for item in valasztott_lista:
                    if item.get("egyedi"):
                        sorok_szoveg.append(f"• {item['termeknev']}: {item['db']} db")
                    else:
                        ar_str = f"{item['egysegar']} {item['penznem']}"
                        sorok_szoveg.append(f"• {item['termeknev']}: {item['db']} db ({ar_str}/db)")
                sorok_szoveg.append("-" * 28)
                veg_str = f"{vegosszeg:,.2f} LEI" if eu_mod else f"{int(round(vegosszeg)):,} Ft".replace(",", " ")
                sorok_szoveg.append(f"💰 Összesen: {veg_str}")
                st.session_state["utolso_visszaigazolas"] = "\n".join(sorok_szoveg)
                st.session_state["vevo_kosar"] = {}
                st.session_state["vevo_egyedi_tetelek"] = []
                st.rerun()
            else:
                st.error("⚠️ Mentési hiba történt, kérlek próbáld újra! / Save error, please try again!")

    if st.session_state.get("utolso_visszaigazolas"):
        st.success(
            "✅ Rendelésed sikeresen rögzítettük! / Your order has been recorded!"
        )
        st.info(
            "📋 Ha Viberen is el szeretnéd küldeni a visszaigazolást, kattints a jobb felső sarokban lévő másolás ikonra, és illeszd be a Viberbe:"
            if not eu_mod else
            "📋 To also send this confirmation on Viber, tap the copy icon in the top-right corner of the box below and paste it into Viber:"
        )
        vissza_txt = st.session_state["utolso_visszaigazolas"]
        st.code(vissza_txt, language=None)

        rovid_viber = urllib.parse.quote(vissza_txt[:900])
        st.link_button(
            "🟣 Megnyitás Viberben (mobil) / Open in Viber",
            f"https://vb.me/letsChatOnViber?text={rovid_viber}",
            use_container_width=True
        )
        if st.button("➕ Újabb rendelés indítása / Start new order"):
            st.session_state.pop("utolso_visszaigazolas", None)
            st.rerun()
        st.divider()

    # === 2. KOMPAKT TÁBLÁZATOS KÍNÁLAT + KERESŐ ===
    st.subheader("🌿 Napi Kínálat / Available Plants" if not eu_mod else "🌿 Available Plants (0% VAT)")
    sc1, sc2 = st.columns([2, 1])
    with sc1:
        kereso = st.text_input(
            "🔍 Keresés névre / Search plant:",
            placeholder="Írj be pár betűt (pl. orchidea, rózsa)..." if not eu_mod else "Type plant name...",
            key="vevo_kereso"
        )
    with sc2:
        osszes_kat = ["Összes / All"] + sorted(list(set(t["kategoria"] for t in tetelek)))
        valasztott_kat = st.selectbox("📂 Kategória / Category:", osszes_kat, key="vevo_kat_szuro")

    szurt_tetelek = []
    for t in tetelek:
        if valasztott_kat != "Összes / All" and t["kategoria"] != valasztott_kat:
            continue
        if kereso.strip() and kereso.strip().lower() not in t["termeknev"].lower():
            continue
        szurt_tetelek.append(t)

    if not szurt_tetelek:
        st.info("Nincs találat a szűrésre. / No matching items.")
    else:
        st.caption(
            "Írd be a kívánt darabszámot a **Rendelt db** oszlopba (a rendszer azonnal számolja felül a végösszeget):"
            if not eu_mod else
            "Enter the desired quantity in the **Order Qty** column:"
        )
        tabla_sorok = []
        for t in szurt_tetelek:
            if eu_mod:
                netto_huf = round(t["eladasi_ar_huf"] / 1.27)
                ar_megjelenit = f"{round(netto_huf / ron_arfolyam, 2):.2f} LEI ({netto_huf:,} Ft)".replace(",", " ")
            else:
                ar_megjelenit = f"{int(t['eladasi_ar_huf']):,} Ft".replace(",", " ")

            tabla_sorok.append({
                "_id": t["id"],
                "Növény / Plant": t["termeknev"],
                "Egységár / Price": ar_megjelenit,
                "Rendelt db": int(st.session_state["vevo_kosar"].get(t["id"], 0)),
                "Kategória": t["kategoria"]
            })

        df_vevo = pd.DataFrame(tabla_sorok)
        szerk_vevo = st.data_editor(
            df_vevo,
            use_container_width=True,
            hide_index=True,
            height=min(520, 48 + len(df_vevo) * 35),
            column_config={
                "_id": None,
                "Növény / Plant": st.column_config.TextColumn(disabled=True, width="large"),
                "Egységár / Price": st.column_config.TextColumn(disabled=True, width="medium"),
                "Rendelt db": st.column_config.NumberColumn(min_value=0, max_value=5000, step=1, width="small"),
                "Kategória": st.column_config.TextColumn(disabled=True, width="small")
            },
            key=f"vevo_tabla_ed_{valasztott_kat}_{kereso}"
        )

        valtozott_kosar = False
        for _, r in szerk_vevo.iterrows():
            tid = int(r["_id"])
            uj_db = int(r["Rendelt db"]) if pd.notna(r["Rendelt db"]) else 0
            if int(st.session_state["vevo_kosar"].get(tid, 0)) != uj_db:
                st.session_state["vevo_kosar"][tid] = uj_db
                valtozott_kosar = True
        if valtozott_kosar:
            st.rerun()

    # === 3. EGYEDI / NEM LISTÁS TÉTEL HOZZÁADÁSA ===
    with st.expander("➕ Egyéb / Nem listás növény hozzáadása (Előrendelés) / Add custom item"):
        ec1, ec2, ec3 = st.columns([2, 1, 1])
        with ec1:
            egyedi_nev = st.text_input("Növény megnevezése / Plant name:", key="egyedi_nev_in")
        with ec2:
            egyedi_db = st.number_input("Darabszám / Qty:", min_value=1, value=1, step=1, key="egyedi_db_in")
        with ec3:
            st.write("")
            st.write("")
            if st.button("➕ Hozzáadás / Add", use_container_width=True):
                if egyedi_nev.strip():
                    st.session_state["vevo_egyedi_tetelek"].append({
                        "termeknev": egyedi_nev.strip(),
                        "db": int(egyedi_db)
                    })
                    st.rerun()

        if st.session_state["vevo_egyedi_tetelek"]:
            for idx_e, item_e in enumerate(st.session_state["vevo_egyedi_tetelek"]):
                st.write(f"• **{item_e['termeknev']}** — {item_e['db']} db")


def megjelenit_beerkezett_rendelesek():
    st.subheader("🛒 Beérkezett Vevői Rendelések & Előrendelések")

    rc1, rc2 = st.columns([1, 1])
    with rc1:
        if st.button("🔄 Rendelések frissítése a felhőből", use_container_width=True):
            st.rerun()
    with rc2:
        if st.button("🗑️ Összes beérkezett rendelés törlése (nap vége)", use_container_width=True):
            st.session_state["confirm_torles_rendeles"] = True

    if st.session_state.get("confirm_torles_rendeles"):
        st.warning("Biztosan törlöd az összes eddigi rendelést a felhőből?")
        yc1, yc2 = st.columns(2)
        with yc1:
            if st.button("✅ Igen, töröld mindet", type="primary", use_container_width=True):
                _, sha = github_json_betoltes(RENDELESEK_FAJL)
                if sha:
                    st.session_state[f"gh_sha_{RENDELESEK_FAJL}"] = sha
                github_json_mentes(RENDELESEK_FAJL, {"rendelesek": []}, "Rendelesek torolve")
                st.session_state["confirm_torles_rendeles"] = False
                st.rerun()
        with yc2:
            if st.button("❌ Mégse", use_container_width=True):
                st.session_state["confirm_torles_rendeles"] = False
                st.rerun()

    adat, sha = github_json_betoltes(RENDELESEK_FAJL)
    if sha:
        st.session_state[f"gh_sha_{RENDELESEK_FAJL}"] = sha
    rendelesek = adat.get("rendelesek", []) if isinstance(adat, dict) else []

    if not rendelesek:
        st.info("Még nem érkezett rendelés a vevői linken keresztül.")
        return

    # 1. ÖSSZESÍTETT SZEDŐLISTA FAJTÁNKÉNT
    st.markdown("### 📦 Összesített Szedőlista (Fajtánként)")
    osszesito = {}
    for r in rendelesek:
        for t in r.get("tetelek", []):
            nev = t.get("termeknev", "Ismeretlen tétel")
            db = int(t.get("db", 0))
            osszesito[nev] = osszesito.get(nev, 0) + db

    df_szedo = pd.DataFrame([
        {"Növény megnevezése": k, "Összes rendelt db": v}
        for k, v in sorted(osszesito.items(), key=lambda x: x[0])
    ])
    st.dataframe(df_szedo, use_container_width=True, hide_index=True)

    # Excel letöltés
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df_szedo.to_excel(writer, sheet_name="Osszesito_Szedolista", index=False)
        reszletes_sorok = []
        for r in rendelesek:
            for t in r.get("tetelek", []):
                reszletes_sorok.append({
                    "Időpont": r.get("idopont", ""),
                    "Vevő": r.get("vevo", ""),
                    "Mód": r.get("mod", ""),
                    "Megjegyzés": r.get("megjegyzes", ""),
                    "Növény": t.get("termeknev", ""),
                    "Darab": t.get("db", 0),
                    "Egységár": t.get("egysegar", 0),
                    "Összeg": t.get("osszeg", 0),
                    "Pénznem": t.get("penznem", "Ft"),
                    "Összekészítve": "Igen" if r.get("kesz") else "Nem"
                })
        pd.DataFrame(reszletes_sorok).to_excel(writer, sheet_name="Vevonkenti_Bontas", index=False)

    st.download_button(
        "📥 Összesített rendelések letöltése Excelben",
        data=buf.getvalue(),
        file_name=f"vevoi_rendelesek_{datetime.now(ZoneInfo('Europe/Budapest')).strftime('%Y_%m_%d')}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True
    )

    # 2. VEVŐNKÉNTI BONTÁS (CSOMAGOLÁSHOZ)
    st.divider()
    st.markdown(f"### 👤 Vevőnkénti Csomagolólista ({len(rendelesek)} db rendelés)")

    valtozott = False
    for idx, r in enumerate(reversed(rendelesek)):
        eredeti_idx = len(rendelesek) - 1 - idx
        statusz_ikon = "✅" if r.get("kesz") else "⏳"
        cim = f"{statusz_ikon} {r.get('vevo', 'Ismeretlen')} — {r.get('vegosszeg', 0):,} {r.get('penznem', 'Ft')} ({r.get('idopont', '')})".replace(",", " ")

        with st.expander(cim, expanded=not r.get("kesz", False)):
            if r.get("megjegyzes"):
                st.info(f"📝 Megjegyzés: {r['megjegyzes']}")
            st.caption(f"Árazási mód: {r.get('mod', 'HU Bruttó (HUF)')}")

            df_vevo_reszlet = pd.DataFrame([
                {
                    "Növény megnevezése": t.get("termeknev", ""),
                    "Darab": t.get("db", 0),
                    "Egységár": f"{t.get('egysegar', 0)} {t.get('penznem', 'Ft')}",
                    "Összeg": f"{t.get('osszeg', 0)} {t.get('penznem', 'Ft')}"
                }
                for t in r.get("tetelek", [])
            ])
            st.dataframe(df_vevo_reszlet, use_container_width=True, hide_index=True)

            uj_kesz = st.checkbox(
                "✅ Összekészítve / Kipipálva",
                value=bool(r.get("kesz", False)),
                key=f"rend_kesz_{r.get('id', eredeti_idx)}"
            )
            if uj_kesz != bool(r.get("kesz", False)):
                rendelesek[eredeti_idx]["kesz"] = uj_kesz
                valtozott = True

    if valtozott:
        github_json_mentes(RENDELESEK_FAJL, {"rendelesek": rendelesek}, "Rendeles statusz frissitve")
        st.rerun()
