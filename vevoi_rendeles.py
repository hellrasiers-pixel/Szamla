import re
import urllib.parse
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd
import streamlit as st
from kategoria_seged import github_adatok, github_json_betoltes, github_json_mentes

KINALAT_FAJL = "aktualis_kinalat.json"
RENDELESEK_FAJL = "bejovo_rendelesek.json"


def _szamra(val):
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).replace("\xa0", "").replace(" ", "").replace("Ft", "").replace("LEI", "").replace("RON", "").replace(",", ".").strip()
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    return float(m.group(0)) if m else 0.0


def _nev_kiolvas(item):
    if not isinstance(item, dict):
        return "Ismeretlen növény"
    for k in ["nev", "Terméknév", "Termeknev", "Megnevezés", "Megnevezes", "Név", "Nev", "name", "title"]:
        v = item.get(k)
        if v and str(v).strip() and str(v).strip().lower() not in ("tétel", "tetel", "none", "nan", "ismeretlen növény"):
            return str(v).strip()
    for k, v in item.items():
        if k.lower() in ("kategoria", "kategória", "id", "index", "tipus", "típus"):
            continue
        if isinstance(v, str) and len(v.strip()) > 2 and not v.strip().replace(".", "").isdigit():
            if v.strip().lower() not in ("tétel", "tetel", "ismeretlen növény"):
                return v.strip()
    return "Ismeretlen növény"


def _ar_kiolvas(item, ron_arf=78.0):
    if not isinstance(item, dict):
        return 0, 0.0
    ar_huf = 0.0
    for k in ["ar_huf", "Eladási ár (Ft)", "Eladasi ar (Ft)", "eladasi_ar", "Eladási ár", "Bruttó ár", "Brutto ar", "ar", "price"]:
        if k in item and _szamra(item[k]) > 0:
            ar_huf = _szamra(item[k])
            break
    if ar_huf <= 0:
        for k, v in item.items():
            kl = k.lower()
            if ("ar" in kl or "ár" in kl or "price" in kl) and "alap" not in kl and "beker" not in kl and "lei" not in kl and "ron" not in kl:
                val = _szamra(v)
                if val > 0:
                    ar_huf = val
                    break

    ar_lei = 0.0
    for k in ["ar_lei_0", "ar_lei", "Eladási ár (LEI)", "lei", "ron"]:
        if k in item and _szamra(item[k]) > 0:
            ar_lei = _szamra(item[k])
            break
    if ar_lei <= 0 and ar_huf > 0:
        netto_huf = ar_huf / 1.27
        ar_lei = round(netto_huf / max(ron_arf, 1.0), 2)

    return int(round(ar_huf)), float(round(ar_lei, 2))


def kinalat_betoltese():
    adat, _ = github_json_betoltes(KINALAT_FAJL)
    if not isinstance(adat, dict):
        return {"tetelek": [], "ron_arfolyam": 78.0, "frissitve": ""}
    tetelek = adat.get("tetelek") or adat.get("items") or adat.get("lista") or []
    ron_arf = _szamra(adat.get("ron_arfolyam") or 78.0) or 78.0
    tisztitott = []
    for idx, t in enumerate(tetelek):
        nev = _nev_kiolvas(t)
        ar_huf, ar_lei = _ar_kiolvas(t, ron_arf)
        kat = str(t.get("kategoria") or t.get("Kategória") or "Egyéb").strip() if isinstance(t, dict) else "Egyéb"
        tisztitott.append({
            "id": f"tetel_{idx}",
            "nev": nev,
            "kategoria": kat if kat else "Egyéb",
            "ar_huf": ar_huf,
            "ar_lei_0": ar_lei
        })
    return {
        "tetelek": tisztitott,
        "ron_arfolyam": ron_arf,
        "frissitve": adat.get("frissitve", "")
    }


def rendelesek_betoltese():
    adat, sha = github_json_betoltes(RENDELESEK_FAJL)
    if sha:
        st.session_state[f"gh_sha_{RENDELESEK_FAJL}"] = sha
    if isinstance(adat, dict):
        return adat.get("rendelesek", [])
    return []


def rendelesek_mentese(lista, uzenet="Vevői rendelés mentése"):
    adat = {
        "rendelesek": lista,
        "frissitve": datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M")
    }
    return github_json_mentes(RENDELESEK_FAJL, adat, uzenet)


def megjelenit_vevoi_oldal():
    st.markdown("""
        <style>
        .block-container { padding-top: 1rem !important; padding-left: 0.6rem !important; padding-right: 0.6rem !important; max-width: 720px !important; }
        [data-testid="stSidebar"] { display: none !important; }
        </style>
    """, unsafe_allow_html=True)

    c_lang1, c_lang2 = st.columns(2)
    if "vevo_lang" not in st.session_state:
        st.session_state["vevo_lang"] = "HU"
    with c_lang1:
        if st.button("🇭🇺 Magyar (Bruttó Ft)", use_container_width=True, type="primary" if st.session_state["vevo_lang"] == "HU" else "secondary"):
            st.session_state["vevo_lang"] = "HU"
            st.rerun()
    with c_lang2:
        if st.button("🇪🇺 / 🇷🇴 EU / RO (0% VAT LEI)", use_container_width=True, type="primary" if st.session_state["vevo_lang"] == "EU" else "secondary"):
            st.session_state["vevo_lang"] = "EU"
            st.rerun()

    hu = st.session_state["vevo_lang"] == "HU"
    st.title("🌸 Napi Kínálat & Rendelés" if hu else "🌸 Daily Offer & Order")

    kinalat = kinalat_betoltese()
    tetelek = kinalat["tetelek"]

    if not tetelek:
        st.warning("Jelenleg nincs feltöltött aktív kínálat. Kérjük, nézz vissza később!" if hu else "No active offer uploaded yet. Please check back later!")
        return

    if kinalat["frissitve"]:
        st.caption(f"Frissítve: {kinalat['frissitve']}" if hu else f"Updated: {kinalat['frissitve']}")

    if "vevo_kosar" not in st.session_state:
        st.session_state["vevo_kosar"] = {}
    if "vevo_egyedi" not in st.session_state:
        st.session_state["vevo_egyedi"] = []

    # Kiszámítjuk az élő végösszeget
    osszes_db = 0
    osszes_ertek = 0.0
    kivalasztott_sorok = []

    for t in tetelek:
        db = int(st.session_state["vevo_kosar"].get(t["id"], 0))
        if db > 0:
            ar = t["ar_huf"] if hu else t["ar_lei_0"]
            osszes_db += db
            osszes_ertek += db * ar
            kivalasztott_sorok.append({
                "nev": t["nev"],
                "db": db,
                "egysegar": ar,
                "osszeg": round(db * ar, 2),
                "penznem": "Ft" if hu else "LEI"
            })

    for e in st.session_state["vevo_egyedi"]:
        if e["db"] > 0:
            osszes_db += e["db"]
            kivalasztott_sorok.append({
                "nev": f"[Egyedi] {e['nev']}",
                "db": e["db"],
                "egysegar": 0,
                "osszeg": 0,
                "penznem": "Ft" if hu else "LEI"
            })

    # Fix felső rendelés-leadó blokk
    with st.container(border=True):
        nc1, nc2 = st.columns(2)
        with nc1:
            vevo_nev = st.text_input("Név / Cégnév *" if hu else "Name / Company *", placeholder="Pl. Virágbolt Szeged" if hu else "E.g. Flower Shop")
        with nc2:
            vevo_megj = st.text_input("Megjegyzés / Szállítás" if hu else "Note / Delivery", placeholder="Pl. Holnap reggel 7-re" if hu else "E.g. Tomorrow 7 AM")

        sc1, sc2 = st.columns([1.2, 1])
        with sc1:
            if hu:
                st.markdown(f"**Összesen:** {osszes_db} db | **{int(round(osszes_ertek)):,} Ft**".replace(",", " "))
            else:
                st.markdown(f"**Total:** {osszes_db} pcs | **{osszes_ertek:,.2f} LEI**".replace(",", " "))
        with sc2:
            kuldes_gomb = st.button("🚀 Rendelés leadása" if hu else "🚀 Submit Order", type="primary", use_container_width=True)

        if kuldes_gomb:
            if not vevo_nev.strip():
                st.error("Kérjük, add meg a neved vagy céged nevét!" if hu else "Please enter your name or company!")
            elif not kivalasztott_sorok:
                st.error("Legalább 1 növényhez írj be darabszámot!" if hu else "Please enter quantity for at least 1 item!")
            else:
                most_str = datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M")
                uj_rendeles = {
                    "id": f"ord_{int(datetime.now().timestamp())}",
                    "idopont": most_str,
                    "vevo": vevo_nev.strip(),
                    "megjegyzes": vevo_megj.strip(),
                    "nyelv": "HU (Bruttó Ft)" if hu else "EU/RO (0% VAT LEI)",
                    "penznem": "Ft" if hu else "LEI",
                    "tetelek": kivalasztott_sorok,
                    "osszes_db": osszes_db,
                    "vegosszeg": int(round(osszes_ertek)) if hu else round(osszes_ertek, 2),
                    "kesz": False
                }
                meglevo = rendelesek_betoltese()
                meglevo.append(uj_rendeles)
                if rendelesek_mentese(meglevo, f"Rendeles: {vevo_nev.strip()}"):
                    st.session_state["utolso_rendeles_szoveg"] = _visszaigazolas_szoveg(uj_rendeles, hu)
                    st.session_state["vevo_kosar"] = {}
                    st.session_state["vevo_egyedi"] = []
                    st.rerun()
                else:
                    st.error("Hiba történt a mentéskor, próbáld újra!" if hu else "Error saving order, please retry!")

    if st.session_state.get("utolso_rendeles_szoveg"):
        st.success("✅ Rendelésed sikeresen rögzítettük!" if hu else "✅ Your order has been recorded!")
        v_txt = st.session_state["utolso_rendeles_szoveg"]
        st.code(v_txt, language=None)
        rovid_txt = v_txt[:600]
        viber_url = f"viber://forward?text={urllib.parse.quote(rovid_txt)}"
        st.link_button("🟣 Küldés Viberen (mobil)" if hu else "🟣 Send via Viber (mobile)", viber_url, use_container_width=True)

    # Kategória gombok (billentyűzet nélkül) + Kereső
    kategoriak = ["Összes" if hu else "All"] + sorted(list({t["kategoria"] for t in tetelek}))
    if "vevo_kat" not in st.session_state or st.session_state["vevo_kat"] not in kategoriak:
        st.session_state["vevo_kat"] = kategoriak[0]

    kat_cols = st.columns(min(len(kategoriak), 4))
    for i, kat in enumerate(kategoriak):
        with kat_cols[i % len(kat_cols)]:
            if st.button(kat, key=f"vkat_{i}", use_container_width=True, type="primary" if st.session_state["vevo_kat"] == kat else "secondary"):
                st.session_state["vevo_kat"] = kat
                st.rerun()

    kereses = st.text_input("🔍 Keresés növény nevére..." if hu else "🔍 Search plant name...", key="vevo_kereso").strip().lower()

    szurt = []
    for t in tetelek:
        if st.session_state["vevo_kat"] != kategoriak[0] and t["kategoria"] != st.session_state["vevo_kat"]:
            continue
        if kereses and kereses not in t["nev"].lower():
            continue
        szurt.append(t)

    if szurt:
        ar_oszlop_nev = "Ft" if hu else "LEI"
        tabla_adat = []
        for t in szurt:
            tabla_adat.append({
                "id": t["id"],
                "Növény" if hu else "Plant": t["nev"],
                ar_oszlop_nev: t["ar_huf"] if hu else t["ar_lei_0"],
                "Db" if hu else "Pcs": int(st.session_state["vevo_kosar"].get(t["id"], 0))
            })
        df_tabla = pd.DataFrame(tabla_adat)
        noveny_col = "Növény" if hu else "Plant"
        db_col = "Db" if hu else "Pcs"

        szerk = st.data_editor(
            df_tabla,
            use_container_width=True,
            hide_index=True,
            disabled=[noveny_col, ar_oszlop_nev],
            column_order=[noveny_col, ar_oszlop_nev, db_col],
            column_config={
                noveny_col: st.column_config.TextColumn(noveny_col, width="medium"),
                ar_oszlop_nev: st.column_config.NumberColumn(
                    ar_oszlop_nev,
                    width="small",
                    format="%d Ft" if hu else "%.2f"
                ),
                db_col: st.column_config.NumberColumn(db_col, min_value=0, max_value=9999, step=1, width="small")
            },
            key=f"vevo_tabla_{st.session_state['vevo_lang']}_{st.session_state['vevo_kat']}_{kereses}"
        )

        valtozott = False
        for _, r in szerk.iterrows():
            tid = r["id"]
            uj_db = int(r[db_col]) if pd.notna(r[db_col]) else 0
            if int(st.session_state["vevo_kosar"].get(tid, 0)) != uj_db:
                st.session_state["vevo_kosar"][tid] = uj_db
                valtozott = True
        if valtozott:
            st.rerun()

    with st.expander("➕ Egyéb / Nem listás növény hozzáadása" if hu else "➕ Add custom / unlisted item"):
        ec1, ec2, ec3 = st.columns([2.2, 1, 1])
        with ec1:
            egyedi_nev = st.text_input("Növény neve" if hu else "Plant name", key="egyedi_nev_in")
        with ec2:
            egyedi_db = st.number_input("Db" if hu else "Pcs", min_value=1, value=1, step=1, key="egyedi_db_in")
        with ec3:
            st.write("")
            st.write("")
            if st.button("Hozzáad" if hu else "Add", use_container_width=True):
                if egyedi_nev.strip():
                    st.session_state["vevo_egyedi"].append({"nev": egyedi_nev.strip(), "db": int(egyedi_db)})
                    st.rerun()


def _visszaigazolas_szoveg(rendeles, hu=True):
    sorok = [
        f"🌸 RENDELÉS - {rendeles['vevo']} ({rendeles['idopont']})" if hu else f"🌸 ORDER - {rendeles['vevo']} ({rendeles['idopont']})"
    ]
    if rendeles.get("megjegyzes"):
        sorok.append(f"Megjegyzés: {rendeles['megjegyzes']}" if hu else f"Note: {rendeles['megjegyzes']}")
    sorok.append("-" * 24)
    for t in rendeles["tetelek"]:
        if t["egysegar"] > 0:
            sorok.append(f"• {t['nev']}: {t['db']} db ({t['osszeg']} {t['penznem']})")
        else:
            sorok.append(f"• {t['nev']}: {t['db']} db")
    sorok.append("-" * 24)
    sorok.append(f"Összesen: {rendeles['osszes_db']} db | {rendeles['vegosszeg']} {rendeles['penznem']}" if hu else f"Total: {rendeles['osszes_db']} pcs | {rendeles['vegosszeg']} {rendeles['penznem']}")
    return "\n".join(sorok)


def megjelenit_beerkezett_rendelesek():
    st.subheader("🛒 Beérkezett Vevői Rendelések & Szedőlista")

    c1, c2 = st.columns([1, 1])
    with c1:
        if st.button("🔄 Rendelések frissítése felhőből", use_container_width=True):
            st.rerun()
    with c2:
        if st.button("🗑️ Összes beérkezett rendelés törlése", use_container_width=True):
            rendelesek_mentese([], "Rendelesek torlese")
            st.toast("🗑️ Rendelések törölve!")
            st.rerun()

    rendelesek = rendelesek_betoltese()
    if not rendelesek:
        st.info("Még nem érkezett be vevői rendelés.")
        return

    # 1. Aktív szedőlista (csak a még NEM kipipált rendelésekből)
    st.markdown("#### 📦 Aktív Szedőlista (Csak a még össze nem készített rendelések)")
    szedo = {}
    for r in rendelesek:
        if r.get("kesz", False):
            continue
        for t in r.get("tetelek", []):
            nev = t.get("nev", "Ismeretlen növény")
            db = int(t.get("db", 0))
            szedo[nev] = szedo.get(nev, 0) + db

    if szedo:
        df_szedo = pd.DataFrame([{"Növény": k, "Összesen (db)": v} for k, v in sorted(szedo.items())])
        st.dataframe(df_szedo, use_container_width=True, hide_index=True)
    else:
        st.success("🎉 Minden beérkezett rendelés össze van készítve (kipipálva)!")

    st.divider()
    st.markdown("#### 👤 Vevőnkénti részletes bontás")

    valtozott_allapot = False
    for idx, r in enumerate(rendelesek):
        statusz_ikon = "✅" if r.get("kesz", False) else "⏳"
        cim = f"{statusz_ikon} {r.get('vevo', 'Vevő')} — {r.get('osszes_db', 0)} db | {r.get('vegosszeg', 0)} {r.get('penznem', 'Ft')} ({r.get('idopont', '')})"
        with st.expander(cim, expanded=not r.get("kesz", False)):
            if r.get("megjegyzes"):
                st.caption(f"📝 Megjegyzés: {r['megjegyzes']}")
            kesz_pipa = st.checkbox("✅ Összekészítve (levonás a szedőlistából)", value=bool(r.get("kesz", False)), key=f"ord_kesz_{r.get('id', idx)}")
            if kesz_pipa != bool(r.get("kesz", False)):
                rendelesek[idx]["kesz"] = kesz_pipa
                valtozott_allapot = True

            t_df = pd.DataFrame(r.get("tetelek", []))
            if not t_df.empty:
                st.dataframe(t_df, use_container_width=True, hide_index=True)

    if valtozott_allapot:
        rendelesek_mentese(rendelesek, "Rendeles statusz frissites")
        st.rerun()
