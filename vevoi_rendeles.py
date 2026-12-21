import json
import urllib.parse
import io
import pandas as pd
import streamlit as st
from datetime import datetime
from zoneinfo import ZoneInfo
from kategoria_seged import github_adatok, github_json_betoltes, github_json_mentes

KINALAT_FAJL = "aktualis_kinalat.json"
RENDELESEK_FAJL = "bejovo_rendelesek.json"

def _szamra(val):
    if val is None:
        return 0.0
    if isinstance(val, (int, float)):
        return float(val) if pd.notna(val) else 0.0
    s = str(val).replace("\xa0", "").replace(" ", "").replace("Ft", "").replace("LEI", "").replace("RON", "").replace(",", ".").strip()
    try:
        return float(s)
    except Exception:
        return 0.0

def _tiszta_nev(t):
    for k in ["nev", "Terméknév", "Termeknev", "Név", "Nev", "Megnevezés", "Megnevezes"]:
        v = t.get(k)
        if v is not None and str(v).strip() and str(v).strip().lower() not in ("tétel", "tetel", "none", "nan"):
            return str(v).strip()
    return "Ismeretlen növény"

def _tiszta_kat(t):
    for k in ["kategoria", "Kategória", "Kategoria"]:
        v = t.get(k)
        if v is not None and str(v).strip() and str(v).strip().lower() not in ("none", "nan"):
            return str(v).strip()
    return "Egyéb"

def _tiszta_ar_huf(t):
    for k in ["ar_huf", "eladasi_ar", "Eladási ár (Ft)", "Eladasi ar (Ft)", "Eladási ár", "Bruttó ár", "Ar", "ar"]:
        v = _szamra(t.get(k))
        if v > 0:
            return int(round(v))
    return 0

def _tiszta_ar_lei_0(t, ar_huf, ron_arf):
    for k in ["ar_lei_0", "ar_lei", "Eladási ár (LEI)"]:
        v = _szamra(t.get(k))
        if v > 0:
            return round(v, 2)
    if ar_huf > 0 and ron_arf > 0:
        netto_huf = ar_huf / 1.27
        return round(netto_huf / ron_arf, 2)
    return 0.0

def megjelenit_vevoi_oldal():
    st.markdown("""
        <style>
        .block-container { padding-top: 0.8rem; padding-left: 0.6rem; padding-right: 0.6rem; max-width: 720px; }
        </style>
    """, unsafe_allow_html=True)

    nyelv = st.radio(
        "Nyelv / Language:",
        ["🇭🇺 Magyar (Bruttó Ft)", "🇪🇺 / 🇷🇴 EU / Román (0% VAT - LEI)"],
        horizontal=True,
        label_visibility="collapsed"
    )
    eu_mod = "EU" in nyelv

    if "vevoi_kinalat_cache" not in st.session_state or st.button("🔄 Lista frissítése / Refresh", use_container_width=True):
        adat, _ = github_json_betoltes(KINALAT_FAJL)
        st.session_state["vevoi_kinalat_cache"] = adat if isinstance(adat, dict) else {}

    kinalat_adat = st.session_state.get("vevoi_kinalat_cache", {})
    nyers_tetelek = kinalat_adat.get("tetelek", [])
    frissitve = kinalat_adat.get("frissitve", "")
    ron_arf = _szamra(kinalat_adat.get("ron_arfolyam", 80.0))
    if ron_arf <= 0:
        ron_arf = 80.0

    if eu_mod:
        st.title("🌿 Flower Order / Pre-order")
        if frissitve:
            st.caption(f"Updated: {frissitve} | Prices: 0% VAT (EU) in LEI")
    else:
        st.title("🌿 Virág Rendelés & Előrendelés")
        if frissitve:
            st.caption(f"Frissítve: {frissitve} | Árak: Bruttó Ft")

    if not nyers_tetelek:
        st.warning("Jelenleg nincs feltöltött kínálat. / No active offer available right now.")
        return

    if "vevoi_kosar" not in st.session_state:
        st.session_state["vevoi_kosar"] = {}
    if "vevoi_extra_tetelek" not in st.session_state:
        st.session_state["vevoi_extra_tetelek"] = []
    if "vevoi_aktiv_kat" not in st.session_state:
        st.session_state["vevoi_aktiv_kat"] = "Összes"

    feldolgozott = []
    kategoriak = ["Összes"]
    for idx, t in enumerate(nyers_tetelek):
        nev = _tiszta_nev(t)
        kat = _tiszta_kat(t)
        ar_huf = _tiszta_ar_huf(t)
        ar_lei = _tiszta_ar_lei_0(t, ar_huf, ron_arf)
        tid = str(t.get("id", f"item_{idx}_{nev}"))
        if kat not in kategoriak:
            kategoriak.append(kat)
        feldolgozott.append({
            "id": tid,
            "nev": nev,
            "kat": kat,
            "ar_huf": ar_huf,
            "ar_lei": ar_lei
        })

    # Kosár összegzése a felső fix blokkhoz
    kosar = st.session_state["vevoi_kosar"]
    extra_lista = st.session_state["vevoi_extra_tetelek"]
    osszes_db = sum(int(v) for v in kosar.values() if int(v) > 0) + sum(int(x.get("db", 0)) for x in extra_lista)
    osszes_ertek = 0.0
    for item in feldolgozott:
        db = int(kosar.get(item["id"], 0))
        if db > 0:
            osszes_ertek += db * (item["ar_lei"] if eu_mod else item["ar_huf"])

    # Felső gyors vezérlő és beküldő blokk (nincs görgetés)
    with st.container(border=True):
        c1, c2 = st.columns(2)
        with c1:
            vevo_nev = st.text_input(
                "Name / Company *" if eu_mod else "Vevő neve / Cégnév *",
                placeholder="Pl. Virágbolt Szeged" if not eu_mod else "E.g. Flower Shop Arad"
            )
        with c2:
            megjegyzes = st.text_input(
                "Note / Delivery time" if eu_mod else "Megjegyzés / Átvétel",
                placeholder="Pl. Holnap reggel 7-re" if not eu_mod else "E.g. Tomorrow morning"
            )

        m1, m2 = st.columns([1, 1])
        with m1:
            if eu_mod:
                st.metric("Selected", f"{osszes_db} pcs", f"{osszes_ertek:,.2f} LEI".replace(",", " "))
            else:
                st.metric("Kiválasztva", f"{osszes_db} db", f"{int(round(osszes_ertek)):,} Ft".replace(",", " "))
        with m2:
            st.write("")
            kuldes_gomb = st.button(
                "🚀 Send Order" if eu_mod else "🚀 Rendelés leadása",
                type="primary",
                use_container_width=True
            )

    if kuldes_gomb:
        if not vevo_nev.strip():
            st.error("Please enter your name! / Kérlek add meg a neved!")
        elif osszes_db <= 0:
            st.error("Please select at least 1 item! / Kérlek válassz legalább 1 tételt!")
        else:
            rendelt_sorok = []
            for item in feldolgozott:
                db = int(kosar.get(item["id"], 0))
                if db > 0:
                    rendelt_sorok.append({
                        "nev": item["nev"],
                        "db": db,
                        "ar_huf": item["ar_huf"],
                        "ar_lei": item["ar_lei"],
                        "egyedi": False
                    })
            for ex in extra_lista:
                if int(ex.get("db", 0)) > 0:
                    rendelt_sorok.append({
                        "nev": f"[Egyedi] {ex['nev']}",
                        "db": int(ex["db"]),
                        "ar_huf": 0,
                        "ar_lei": 0.0,
                        "egyedi": True
                    })

            most_str = datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M")
            uj_rendeles = {
                "id": f"ord_{int(datetime.now().timestamp())}",
                "ido": most_str,
                "vevo": vevo_nev.strip(),
                "megjegyzes": megjegyzes.strip(),
                "penznem": "LEI (0% VAT)" if eu_mod else "HUF (Bruttó)",
                "osszes_db": osszes_db,
                "osszes_ertek": round(osszes_ertek, 2) if eu_mod else int(round(osszes_ertek)),
                "tetelek": rendelt_sorok,
                "kesz": False
            }

            meglevo_adat, sha = github_json_betoltes(RENDELESEK_FAJL)
            if not isinstance(meglevo_adat, dict):
                meglevo_adat = {"rendelesek": []}
            if sha:
                st.session_state[f"gh_sha_{RENDELESEK_FAJL}"] = sha
            meglevo_adat.setdefault("rendelesek", []).append(uj_rendeles)

            if github_json_mentes(RENDELESEK_FAJL, meglevo_adat, f"Uj vevoi rendeles: {vevo_nev.strip()}"):
                st.success("✅ Rendelés sikeresen rögzítve! / Order successfully sent!")
                st.session_state["utolso_visszaigazolas"] = uj_rendeles
                st.session_state["vevoi_kosar"] = {}
                st.session_state["vevoi_extra_tetelek"] = []
                st.rerun()
            else:
                st.error("⚠️ Hiba a mentéskor, kérlek próbáld újra! / Save error, please try again.")

    if "utolso_visszaigazolas" in st.session_state and st.session_state["utolso_visszaigazolas"]:
        u = st.session_state["utolso_visszaigazolas"]
        sorok_txt = [f"🌿 RENDELÉS - {u['vevo']} ({u['ido']})"]
        if u.get("megjegyzes"):
            sorok_txt.append(f"Megj.: {u['megjegyzes']}")
        for s in u["tetelek"]:
            sorok_txt.append(f"- {s['nev']}: {s['db']} db")
        vissza_szoveg = "\n".join(sorok_txt)
        st.info("📋 Rendelés összesítő (másold ki vagy küldd el Viberen):")
        st.code(vissza_szoveg, language=None)
        viber_url = f"viber://forward?text={urllib.parse.quote(vissza_szoveg[:800])}"
        st.link_button("🟣 Küldés Viberen (mobil)", viber_url, use_container_width=True)

    # Kereső (külön szövegmező) és gombos kategória-szűrő (nincs telefonos billentyűzet)
    kereses = st.text_input(
        "🔍 Search flower / Növény keresése:",
        placeholder="Írd be a növény nevét..." if not eu_mod else "Type flower name..."
    ).strip().lower()

    if len(kategoriak) > 1:
        st.caption("Kategória szűrő / Category:" if not eu_mod else "Category filter:")
        kat_cols = st.columns(min(len(kategoriak), 4))
        for i, k in enumerate(kategoriak):
            with kat_cols[i % len(kat_cols)]:
                aktiv = (st.session_state["vevoi_aktiv_kat"] == k)
                if st.button(
                    f"✓ {k}" if aktiv else k,
                    key=f"kat_btn_{i}_{k}",
                    type="primary" if aktiv else "secondary",
                    use_container_width=True
                ):
                    st.session_state["vevoi_aktiv_kat"] = k
                    st.rerun()

    aktiv_kat = st.session_state["vevoi_aktiv_kat"]
    szurt_lista = []
    for item in feldolgozott:
        if aktiv_kat != "Összes" and item["kat"] != aktiv_kat:
            continue
        if kereses and kereses not in item["nev"].lower():
            continue
        szurt_lista.append({
            "_id": item["id"],
            "Növény": item["nev"],
            "Ár": item["ar_lei"] if eu_mod else item["ar_huf"],
            "Db": int(kosar.get(item["id"], 0))
        })

    if szurt_lista:
        df_megj = pd.DataFrame(szurt_lista)
        ar_felirat = "LEI (0%)" if eu_mod else "Ft"
        ar_formatum = "%.2f LEI" if eu_mod else "%d Ft"

        szerk_df = st.data_editor(
            df_megj[["Növény", "Ár", "Db"]],
            use_container_width=True,
            hide_index=True,
            disabled=["Növény", "Ár"],
            column_config={
                "Növény": st.column_config.TextColumn("Növény" if not eu_mod else "Flower", width="medium"),
                "Ár": st.column_config.NumberColumn(ar_felirat, format=ar_formatum, width="small"),
                "Db": st.column_config.NumberColumn("Db" if not eu_mod else "Pcs", min_value=0, max_value=9999, step=1, width="small")
            },
            key=f"vevoi_tabla_{aktiv_kat}_{kereses}_{nyelv}"
        )

        valtozott = False
        for idx_r, row_r in szerk_df.iterrows():
            orig_id = szurt_lista[idx_r]["_id"]
            uj_db = int(row_r["Db"]) if pd.notna(row_r["Db"]) else 0
            if int(kosar.get(orig_id, 0)) != uj_db:
                kosar[orig_id] = uj_db
                valtozott = True
        if valtozott:
            st.session_state["vevoi_kosar"] = kosar
            st.rerun()
    else:
        st.info("Nincs találat a szűrésre. / No matching flowers.")

    # Egyedi / nem listás tétel hozzáadása
    with st.expander("➕ Egyéb / Nem listás tétel hozzáadása (Előrendelés)"):
        ec1, ec2, ec3 = st.columns([3, 1, 1])
        with ec1:
            ex_nev = st.text_input("Növény megnevezése:", key="ex_nev_in")
        with ec2:
            ex_db = st.number_input("Db:", min_value=1, value=1, step=1, key="ex_db_in")
        with ec3:
            st.write("")
            st.write("")
            if st.button("Hozzáad", use_container_width=True):
                if ex_nev.strip():
                    st.session_state["vevoi_extra_tetelek"].append({"nev": ex_nev.strip(), "db": int(ex_db)})
                    st.rerun()

        if st.session_state["vevoi_extra_tetelek"]:
            for idx_e, ex_item in enumerate(st.session_state["vevoi_extra_tetelek"]):
                xc1, xc2 = st.columns([4, 1])
                xc1.write(f"• **{ex_item['nev']}** — {ex_item['db']} db")
                if xc2.button("🗑️", key=f"del_ex_{idx_e}"):
                    st.session_state["vevoi_extra_tetelek"].pop(idx_e)
                    st.rerun()


def megjelenit_beerkezett_rendelesek():
    st.subheader("🛒 Beérkezett Vevői Rendelések & Szedőlista")

    bc1, bc2 = st.columns([1, 1])
    with bc1:
        if st.button("🔄 Rendelések frissítése felhőből", use_container_width=True):
            st.session_state.pop("admin_rendelesek_cache", None)
            st.rerun()
    with bc2:
        if st.button("🗑️ Összes rendelés törlése (Nap vége)", use_container_width=True):
            _, sha = github_json_betoltes(RENDELESEK_FAJL)
            if sha:
                st.session_state[f"gh_sha_{RENDELESEK_FAJL}"] = sha
            github_json_mentes(RENDELESEK_FAJL, {"rendelesek": []}, "Rendelesek nullazasa")
            st.session_state["admin_rendelesek_cache"] = {"rendelesek": []}
            st.toast("✅ Rendelések törölve!")
            st.rerun()

    if "admin_rendelesek_cache" not in st.session_state:
        adat, sha = github_json_betoltes(RENDELESEK_FAJL)
        if sha:
            st.session_state[f"gh_sha_{RENDELESEK_FAJL}"] = sha
        st.session_state["admin_rendelesek_cache"] = adat if isinstance(adat, dict) else {"rendelesek": []}

    rendelesek = st.session_state["admin_rendelesek_cache"].get("rendelesek", [])
    if not rendelesek:
        st.info("📭 Jelenleg nincs beérkezett rendelés a felhőben.")
        return

    # 1. Aktív Szedőlista (csak a még NEM kipipált rendelésekből)
    st.markdown("### 📦 Aktív Szedőlista (Összekészítésre váró tételek)")
    szedo_map = {}
    nyitott_db = 0
    for r in rendelesek:
        if r.get("kesz", False):
            continue
        nyitott_db += 1
        for t in r.get("tetelek", []):
            nev = t.get("nev", "Ismeretlen")
            db = int(t.get("db", 0))
            ar_huf = int(t.get("ar_huf", 0))
            if nev not in szedo_map:
                szedo_map[nev] = {"Növény neve": nev, "Összesen (db)": 0, "Egységár (Ft)": ar_huf, "Összesen (Ft)": 0}
            szedo_map[nev]["Összesen (db)"] += db
            szedo_map[nev]["Összesen (Ft)"] += db * ar_huf

    if szedo_map:
        df_szedo = pd.DataFrame(list(szedo_map.values())).sort_values(by="Növény neve")
        st.dataframe(df_szedo, use_container_width=True, hide_index=True)

        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            df_szedo.to_excel(writer, index=False, sheet_name="Szedolista")
            vevo_sorok = []
            for r in rendelesek:
                for t in r.get("tetelek", []):
                    vevo_sorok.append({
                        "Státusz": "Kész" if r.get("kesz") else "Nyitott",
                        "Időpont": r.get("ido", ""),
                        "Vevő": r.get("vevo", ""),
                        "Megjegyzés": r.get("megjegyzes", ""),
                        "Növény": t.get("nev", ""),
                        "Db": int(t.get("db", 0)),
                        "Egységár (Ft)": int(t.get("ar_huf", 0)),
                        "Összeg (Ft)": int(t.get("db", 0)) * int(t.get("ar_huf", 0))
                    })
            if vevo_sorok:
                pd.DataFrame(vevo_sorok).to_excel(writer, index=False, sheet_name="Vevonkenti_bontas")

        st.download_button(
            "📥 Rendelések letöltése Excelben (.xlsx)",
            data=buf.getvalue(),
            file_name=f"vevoi_rendelesek_{datetime.now(ZoneInfo('Europe/Budapest')).strftime('%Y_%m_%d')}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True
        )
    else:
        st.success("🎉 Minden beérkezett rendelés össze van készítve (kipipálva)!")

    # 2. Vevőnkénti részletes bontás
    st.divider()
    st.markdown(f"### 👤 Vevőnkénti részletes bontás ({len(rendelesek)} db rendelés)")

    valtozott_allapot = False
    for idx, r in enumerate(reversed(rendelesek)):
        eredeti_idx = len(rendelesek) - 1 - idx
        kesz_e = bool(r.get("kesz", False))
        ikon = "✅" if kesz_e else "⏳"
        cim = f"{ikon} {r.get('vevo', 'Ismeretlen')} — {r.get('osszes_db', 0)} db ({r.get('osszes_ertek', 0)} {r.get('penznem', 'Ft')}) | {r.get('ido', '')}"

        with st.expander(cim, expanded=not kesz_e):
            if r.get("megjegyzes"):
                st.caption(f"📝 Megjegyzés: **{r['megjegyzes']}**")

            uj_kesz = st.checkbox(
                "✅ Összekészítve (levonás az aktív szedőlistából)",
                value=kesz_e,
                key=f"ord_chk_{r.get('id', eredeti_idx)}"
            )
            if uj_kesz != kesz_e:
                rendelesek[eredeti_idx]["kesz"] = uj_kesz
                valtozott_allapot = True

            t_tabla = []
            for t in r.get("tetelek", []):
                db = int(t.get("db", 0))
                ar_h = int(t.get("ar_huf", 0))
                ar_l = float(t.get("ar_lei", 0.0))
                t_tabla.append({
                    "Növény neve": t.get("nev", ""),
                    "Db": db,
                    "Egységár (Ft)": ar_h,
                    "Összeg (Ft)": db * ar_h,
                    "Egységár (LEI)": ar_l
                })
            if t_tabla:
                st.dataframe(pd.DataFrame(t_tabla), use_container_width=True, hide_index=True)

    if valtozott_allapot:
        st.session_state["admin_rendelesek_cache"]["rendelesek"] = rendelesek
        github_json_mentes(RENDELESEK_FAJL, {"rendelesek": rendelesek}, "Rendeles statusz frissitese")
        st.rerun()
