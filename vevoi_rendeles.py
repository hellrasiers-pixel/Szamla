import urllib.parse
import streamlit as st
import pandas as pd
from datetime import datetime
from zoneinfo import ZoneInfo
from kategoria_seged import github_adatok, github_json_betoltes, github_json_mentes

def _szam_tisztit(val):
    if val is None:
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    s = "".join(ch for ch in str(val).replace(",", ".") if ch.isdigit() or ch == ".")
    try:
        return float(s) if s else 0.0
    except Exception:
        return 0.0

def _tetelek_normalizalasa(nyers_kinalat):
    if isinstance(nyers_kinalat, dict):
        lista = nyers_kinalat.get("tetelek") or nyers_kinalat.get("items") or []
        ron_arf = float(nyers_kinalat.get("ron_arfolyam", 78.0))
        frissitve = nyers_kinalat.get("frissitve", "")
    elif isinstance(nyers_kinalat, list):
        lista = nyers_kinalat
        ron_arf = 78.0
        frissitve = ""
    else:
        return [], 78.0, ""

    tisztitott = []
    for item in lista:
        if not isinstance(item, dict):
            continue
        nev = (
            item.get("termeknev")
            or item.get("Terméknév")
            or item.get("termek_nev")
            or item.get("nev")
            or item.get("Megnevezés")
            or ""
        )
        nev = str(nev).strip()
        if not nev or nev.lower() == "nan":
            continue

        kat = str(item.get("kategoria") or item.get("Kategória") or "Egyéb").strip()
        brutto_huf = int(round(_szam_tisztit(
            item.get("brutto_huf")
            or item.get("Eladási ár (Ft)")
            or item.get("eladasi_ar")
            or item.get("ar")
            or 0
        )))
        netto_huf = int(round(_szam_tisztit(item.get("netto_huf") or 0)))
        if netto_huf == 0 and brutto_huf > 0:
            netto_huf = int(round(brutto_huf / 1.27))

        netto_ron = round(_szam_tisztit(item.get("netto_ron") or 0), 2)
        if netto_ron == 0.0 and netto_huf > 0 and ron_arf > 0:
            netto_ron = round(netto_huf / ron_arf, 2)

        tisztitott.append({
            "termeknev": nev,
            "kategoria": kat if kat and kat.lower() != "nan" else "Egyéb",
            "brutto_huf": brutto_huf,
            "netto_huf": netto_huf,
            "netto_ron": netto_ron
        })
    return tisztitott, ron_arf, frissitve

def megjelenit_vevoi_oldal():
    st.markdown("""
        <style>
        .block-container { padding-top: 1.2rem; padding-bottom: 2rem; max-width: 720px; }
        div[data-testid="stHorizontalBlock"] { gap: 0.4rem; }
        </style>
    """, unsafe_allow_html=True)

    nyelv = st.radio(
        "Nyelv / Language:",
        ["🇭🇺 Magyar (Bruttó HUF)", "🇪🇺 / 🇷🇴 English / Română (0% VAT – LEI & HUF)"],
        horizontal=True,
        label_visibility="collapsed"
    )
    magyar = "Magyar" in nyelv

    if magyar:
        st.title("🌸 Online Rendelés / Előrendelés")
    else:
        st.title("🌸 Online Order / Pre-order (0% EU VAT)")

    kinalat_adat, _ = github_json_betoltes("aktualis_kinalat.json")
    tetelek, _, frissitve = _tetelek_normalizalasa(kinalat_adat)

    if frissitve:
        st.caption(f"🕒 {'Frissítve' if magyar else 'Updated'}: {frissitve}")

    if "vevoi_kosar" not in st.session_state:
        st.session_state["vevoi_kosar"] = {}
    if "vevoi_egyedi_tetelek" not in st.session_state:
        st.session_state["vevoi_egyedi_tetelek"] = []
    if "vevoi_aktiv_kat" not in st.session_state:
        st.session_state["vevoi_aktiv_kat"] = "Összes"

    # === 1. VEVŐ ADATAI ÉS KÜLDÉS A TETEJÉN ===
    with st.container(border=True):
        c1, c2 = st.columns(2)
        with c1:
            vevo_nev = st.text_input(
                "👤 Név / Virágbolt *" if magyar else "👤 Name / Flower Shop *",
                placeholder="Pl. Kovács Virágbolt" if magyar else "e.g. Flora Shop",
                key="vevo_nev_inp"
            )
        with c2:
            vevo_megj = st.text_input(
                "📝 Megjegyzés / Átvétel" if magyar else "📝 Note / Pickup time",
                placeholder="Pl. Holnap reggel 7-re" if magyar else "e.g. Tomorrow 7 AM",
                key="vevo_megj_inp"
            )

        # Kosár összegzése
        kivalasztott_sorok = []
        osszes_db = 0
        vegosszeg_huf = 0
        vegosszeg_ron = 0.0

        for idx, t in enumerate(tetelek):
            kulcs = f"item_{idx}_{t['termeknev']}"
            db = int(st.session_state["vevoi_kosar"].get(kulcs, 0))
            if db > 0:
                if magyar:
                    ar = t["brutto_huf"]
                    osszeg_huf = db * ar
                    osszeg_ron = 0.0
                else:
                    ar = t["netto_huf"]
                    osszeg_huf = db * ar
                    osszeg_ron = round(db * t["netto_ron"], 2)

                osszes_db += db
                vegosszeg_huf += osszeg_huf
                vegosszeg_ron += osszeg_ron
                kivalasztott_sorok.append({
                    "termeknev": t["termeknev"],
                    "db": db,
                    "egysegar_huf": ar,
                    "egysegar_ron": t["netto_ron"],
                    "osszeg_huf": osszeg_huf,
                    "osszeg_ron": osszeg_ron,
                    "egyedi": False
                })

        for e_item in st.session_state["vevoi_egyedi_tetelek"]:
            db = int(e_item.get("db", 0))
            if db > 0:
                osszes_db += db
                kivalasztott_sorok.append({
                    "termeknev": f"[Egyedi] {e_item['nev']}",
                    "db": db,
                    "egysegar_huf": 0,
                    "egysegar_ron": 0.0,
                    "osszeg_huf": 0,
                    "osszeg_ron": 0.0,
                    "egyedi": True
                })

        if magyar:
            st.markdown(f"**🛒 Kosár: {osszes_db} db** | **Végösszeg: {vegosszeg_huf:,} Ft**".replace(",", " "))
        else:
            st.markdown(f"**🛒 Cart: {osszes_db} pcs** | **Total: {vegosszeg_ron:.2f} LEI ({vegosszeg_huf:,} Ft)**".replace(",", " "))

        kuldes_gomb = st.button(
            "🚀 Rendelés elküldése" if magyar else "🚀 Submit Order",
            type="primary",
            use_container_width=True
        )

    if kuldes_gomb:
        if not vevo_nev.strip():
            st.error("❌ Kérlek add meg a nevedet vagy a bolt nevét!" if magyar else "❌ Please enter your name or shop name!")
        elif not kivalasztott_sorok:
            st.error("❌ Még nem választottál ki egyetlen növényt sem!" if magyar else "❌ Please select at least one item!")
        else:
            most_str = datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M")
            rendeles_id = f"R_{int(datetime.now().timestamp())}"
            uj_rendeles = {
                "id": rendeles_id,
                "idopont": most_str,
                "vevo": vevo_nev.strip(),
                "megjegyzes": vevo_megj.strip(),
                "nyelv": "HU" if magyar else "EU",
                "osszes_db": osszes_db,
                "vegosszeg_huf": vegosszeg_huf,
                "vegosszeg_ron": round(vegosszeg_ron, 2),
                "kesz": False,
                "tetelek": kivalasztott_sorok
            }
            meglevo, sha = github_json_betoltes("bejovo_rendelesek.json")
            if sha:
                st.session_state["gh_sha_bejovo_rendelesek.json"] = sha
            rendeles_lista = meglevo.get("rendelesek", []) if isinstance(meglevo, dict) else []
            rendeles_lista.insert(0, uj_rendeles)

            if github_json_mentes("bejovo_rendelesek.json", {"rendelesek": rendeles_lista}, f"Uj vevoi rendeles: {vevo_nev.strip()}"):
                visszaig_sorok = [
                    f"✅ RENDELÉS ({most_str})",
                    f"👤 {vevo_nev.strip()}"
                ]
                if vevo_megj.strip():
                    visszaig_sorok.append(f"📝 {vevo_megj.strip()}")
                visszaig_sorok.append("")
                for ks in kivalasztott_sorok:
                    if ks["egyedi"]:
                        visszaig_sorok.append(f"• {ks['db']} db × {ks['termeknev']}")
                    elif magyar:
                        visszaig_sorok.append(f"• {ks['db']} db × {ks['termeknev']} ({ks['osszeg_huf']:,} Ft)".replace(",", " "))
                    else:
                        visszaig_sorok.append(f"• {ks['db']} db × {ks['termeknev']} ({ks['osszeg_ron']:.2f} LEI)".replace(",", " "))
                visszaig_sorok.append("")
                if magyar:
                    visszaig_sorok.append(f"💰 Összesen: {osszes_db} db | {vegosszeg_huf:,} Ft".replace(",", " "))
                else:
                    visszaig_sorok.append(f"💰 Total: {osszes_db} pcs | {vegosszeg_ron:.2f} LEI ({vegosszeg_huf:,} Ft)".replace(",", " "))

                st.session_state["utolso_visszaigazolas"] = "\n".join(visszaig_sorok)
                st.session_state["vevoi_kosar"] = {}
                st.session_state["vevoi_egyedi_tetelek"] = []
                st.rerun()

    if st.session_state.get("utolso_visszaigazolas"):
        st.success("✅ Rendelésed sikeresen rögzítve!" if magyar else "✅ Your order has been recorded!")
        v_szoveg = st.session_state["utolso_visszaigazolas"]
        st.code(v_szoveg, language=None)
        st.link_button(
            "🟣 Küldés Viberen" if magyar else "🟣 Send via Viber",
            f"viber://forward?text={urllib.parse.quote(v_szoveg)}",
            use_container_width=True
        )
        if st.button("🔄 Új rendelés indítása" if magyar else "🔄 Start new order", use_container_width=True):
            st.session_state["utolso_visszaigazolas"] = None
            st.rerun()

    # === 2. KERESŐ ÉS GOMBOS KATEGÓRIA SZŰRŐ (BILLENTYŰZET NÉLKÜL) ===
    kereso = st.text_input(
        "🔍 Keresés növény nevére:" if magyar else "🔍 Search plant name:",
        placeholder="Írd be a növény nevét..." if magyar else "Type plant name...",
        key="vevoi_kereso_inp"
    )

    kategoriak = ["Összes"] + sorted(list({t["kategoria"] for t in tetelek}))
    if st.session_state["vevoi_aktiv_kat"] not in kategoriak:
        st.session_state["vevoi_aktiv_kat"] = "Összes"

    if len(kategoriak) > 1:
        st.caption("Kategória szűrő (koppints a gombra):" if magyar else "Category filter (tap a button):")
        gomb_oszlopok = st.columns(min(len(kategoriak), 4))
        for i, kat in enumerate(kategoriak):
            aktiv = (st.session_state["vevoi_aktiv_kat"] == kat)
            cimke = ("All" if kat == "Összes" and not magyar else kat)
            with gomb_oszlopok[i % 4]:
                if st.button(
                    cimke,
                    key=f"kat_btn_{i}",
                    type="primary" if aktiv else "secondary",
                    use_container_width=True
                ):
                    st.session_state["vevoi_aktiv_kat"] = kat
                    st.rerun()

    # === 3. TÖMÖR, TELEFONBARÁT LISTA (NEM LÓG KI A KÉPERNYŐBŐL) ===
    if not tetelek:
        st.info("ℹ️ Jelenleg nincs feltöltött napi lista, de alább bármilyen előrendelést fel tudsz venni!" if magyar else "ℹ️ No daily list uploaded yet, you can add any pre-order items below!")
    else:
        szurt = []
        for idx, t in enumerate(tetelek):
            if st.session_state["vevoi_aktiv_kat"] != "Összes" and t["kategoria"] != st.session_state["vevoi_aktiv_kat"]:
                continue
            if kereso.strip() and kereso.strip().lower() not in t["termeknev"].lower():
                continue
            szurt.append((idx, t))

        st.caption(f"{'Találatok' if magyar else 'Items'}: {len(szurt)} db")

        for idx, t in szurt:
            kulcs = f"item_{idx}_{t['termeknev']}"
            akt_db = int(st.session_state["vevoi_kosar"].get(kulcs, 0))
            ar_str = (
                f"{t['brutto_huf']:,} Ft / db".replace(",", " ")
                if magyar
                else f"{t['netto_ron']:.2f} LEI ({t['netto_huf']:,} Ft)".replace(",", " ")
            )

            with st.container(border=True):
                col_info, col_minus, col_qty, col_plus = st.columns([5, 1.2, 1.3, 1.2])
                with col_info:
                    st.markdown(f"**{t['termeknev']}**")
                    st.caption(f"💰 {ar_str}  |  🏷️ {t['kategoria']}")
                with col_minus:
                    if st.button("➖", key=f"min_{idx}", use_container_width=True):
                        if akt_db > 0:
                            st.session_state["vevoi_kosar"][kulcs] = akt_db - 1
                            st.rerun()
                with col_qty:
                    st.markdown(f"<div style='text-align:center; font-size:1.15rem; font-weight:700; padding-top:6px;'>{akt_db}</div>", unsafe_allow_html=True)
                with col_plus:
                    if st.button("➕", key=f"pls_{idx}", use_container_width=True):
                        st.session_state["vevoi_kosar"][kulcs] = akt_db + 1
                        st.rerun()

    # === 4. EGYEDI / NEM LISTÁS NÖVÉNY HOZZÁADÁSA ===
    with st.expander("➕ Egyéb / Nem listás növény hozzáadása" if magyar else "➕ Add custom / unlisted plant"):
        ec1, ec2, ec3 = st.columns([3, 1.5, 1.5])
        with ec1:
            egyedi_nev = st.text_input("Növény neve:" if magyar else "Plant name:", key="egyedi_nev_inp")
        with ec2:
            egyedi_db = st.number_input("Db:" if magyar else "Qty:", min_value=1, value=1, step=1, key="egyedi_db_inp")
        with ec3:
            st.write("")
            st.write("")
            if st.button("Hozzáad" if magyar else "Add", use_container_width=True):
                if egyedi_nev.strip():
                    st.session_state["vevoi_egyedi_tetelek"].append({"nev": egyedi_nev.strip(), "db": int(egyedi_db)})
                    st.rerun()

def megjelenit_beerkezett_rendelesek():
    st.subheader("🛒 Beérkezett Vevői Rendelések & Szedőlista")

    c_top1, c_top2 = st.columns([1, 1])
    with c_top1:
        if st.button("🔄 Rendelések frissítése felhőből", use_container_width=True):
            st.session_state.pop("gh_sha_bejovo_rendelesek.json", None)
            st.rerun()
    with c_top2:
        if st.button("🗑️ Összes rendelés törlése (nap végi zárás)", use_container_width=True):
            github_json_mentes("bejovo_rendelesek.json", {"rendelesek": []}, "Rendelesek torlese")
            st.rerun()

    adat, sha = github_json_betoltes("bejovo_rendelesek.json")
    if sha:
        st.session_state["gh_sha_bejovo_rendelesek.json"] = sha
    rendelesek = adat.get("rendelesek", []) if isinstance(adat, dict) else []

    if not rendelesek:
        st.info("📭 Jelenleg nincs beérkezett rendelés a felhőben.")
        return

    # 1. AKTÍV SZEDŐLISTA (CSAK A MÉG NEM ÖSSZEKÉSZÍTETT RENDELÉSEKBŐL)
    st.markdown("#### 📦 Aktív Szedőlista (Csak a nyitott, még nem kipipált rendelésekből)")
    nyitott_rendelesek = [r for r in rendelesek if not r.get("kesz", False)]

    if not nyitott_rendelesek:
        st.success("🎉 Minden beérkezett rendelés össze van készítve!")
    else:
        osszesitett = {}
        for r in nyitott_rendelesek:
            for t in r.get("tetelek", []):
                nev = t.get("termeknev", "Ismeretlen")
                db = int(t.get("db", 0))
                osszeg_huf = int(t.get("osszeg_huf", 0))
                if nev not in osszesitett:
                    osszesitett[nev] = {"Növény neve": nev, "Összesen (db)": 0, "Érték (Ft)": 0}
                osszesitett[nev]["Összesen (db)"] += db
                osszesitett[nev]["Érték (Ft)"] += osszeg_huf

        df_szedo = pd.DataFrame(list(osszesitett.values())).sort_values("Növény neve")
        df_szedo["Érték (Ft)"] = df_szedo["Érték (Ft)"].map(lambda x: f"{x:,} Ft".replace(",", " "))
        st.dataframe(df_szedo, use_container_width=True, hide_index=True)

    # 2. VEVŐNKÉNTI BONTÁS ÉS KIPIPÁLÁS
    st.divider()
    st.markdown(f"#### 👤 Vevőnkénti Rendelések ({len(rendelesek)} db)")

    valtozott = False
    for idx, r in enumerate(rendelesek):
        kesz = bool(r.get("kesz", False))
        cim = f"{'✅ [KÉSZ]' if kesz else '🟡 [NYITOTT]'} {r.get('vevo', 'Vevő')} – {r.get('osszes_db', 0)} db ({r.get('vegosszeg_huf', 0):,} Ft) | {r.get('idopont', '')}".replace(",", " ")
        with st.expander(cim, expanded=not kesz):
            if r.get("megjegyzes"):
                st.info(f"📝 Megjegyzés: {r['megjegyzes']}")

            t_sorok = []
            for t in r.get("tetelek", []):
                t_sorok.append({
                    "Növény neve": t.get("termeknev", ""),
                    "Mennyiség (db)": int(t.get("db", 0)),
                    "Egységár (Ft)": f"{int(t.get('egysegar_huf', 0)):,} Ft".replace(",", " "),
                    "Összeg (Ft)": f"{int(t.get('osszeg_huf', 0)):,} Ft".replace(",", " ")
                })
            if t_sorok:
                st.dataframe(pd.DataFrame(t_sorok), use_container_width=True, hide_index=True)

            uj_kesz = st.checkbox(
                "✅ Összekészítve (levonás az aktív szedőlistából)",
                value=kesz,
                key=f"rend_kesz_{r.get('id', idx)}_{idx}"
            )
            if uj_kesz != kesz:
                rendelesek[idx]["kesz"] = uj_kesz
                valtozott = True

    if valtozott:
        github_json_mentes("bejovo_rendelesek.json", {"rendelesek": rendelesek}, "Rendeles statusz frissitese")
        st.rerun()
