import io
import urllib.parse
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd
import streamlit as st
from kategoria_seged import github_adatok, github_json_betoltes, github_json_mentes

KINALAT_FAJL = "aktualis_kinalat.json"
RENDELESEK_FAJL = "bejovo_rendelesek.json"


def _szamra(val):
    if val is None:
        return 0.0
    if isinstance(val, (int, float)):
        return float(val) if pd.notna(val) else 0.0
    s = str(val).replace("\xa0", "").replace(" ", "").replace("Ft", "").replace("LEI", "").replace("RON", "").replace("€", "").strip()
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except Exception:
        return 0.0


def _kulcs_keres(d, jeloltek):
    if not isinstance(d, dict):
        return None
    for j in jeloltek:
        if j in d and d[j] is not None and str(d[j]).strip() != "":
            return d[j]
    lower_map = {str(k).lower().strip(): v for k, v in d.items()}
    for j in jeloltek:
        jl = j.lower().strip()
        if jl in lower_map and lower_map[jl] is not None and str(lower_map[jl]).strip() != "":
            return lower_map[jl]
    for k, v in d.items():
        kl = str(k).lower()
        for j in jeloltek:
            if j.lower() in kl and v is not None and str(v).strip() != "":
                return v
    return None


def _ar_kiolvas(t, ron_arf=78.0):
    # 1. Magyar bruttó Ft keresése minden lehetséges kulcsból
    huf_raw = _kulcs_keres(t, [
        "ar_huf", "eladasi_ar_huf", "eladasi_ar", "brutto_ar", "ar_ft",
        "Eladási ár (Ft)", "Eladasi ar (Ft)", "Bruttó eladási ár", "Ár (Ft)", "Ar (Ft)", "ar", "price"
    ])
    huf = _szamra(huf_raw)

    # Ha még mindig 0, végignézzük az összes numerikus mezőt, hátha más néven mentette el
    if huf <= 0 and isinstance(t, dict):
        tiltott = {"db", "mennyiseg", "keszlet", "egys", "box", "szorzo", "id", "index", "sorszam"}
        for k, v in t.items():
            kl = str(k).lower()
            if any(ti in kl for ti in tiltott):
                continue
            if "lei" in kl or "ron" in kl or "eur" in kl:
                continue
            sz = _szamra(v)
            if sz >= 10:
                huf = sz
                break

    # 2. Román / EU 0% ÁFA LEI keresése vagy kiszámolása
    lei_raw = _kulcs_keres(t, [
        "ar_lei_0", "ar_lei", "lei_ar", "Eladási ár (LEI)", "Ár (LEI)", "lei", "ron"
    ])
    lei = _szamra(lei_raw)
    if lei <= 0 and huf > 0:
        netto_huf = huf / 1.27
        lei = round(netto_huf / ron_arf, 2) if ron_arf > 0 else 0.0

    # Ha csak LEI volt megadva, HUF-ot visszaszámoljuk
    if huf <= 0 and lei > 0 and ron_arf > 0:
        huf = round(lei * ron_arf * 1.27)

    return int(round(huf)), round(lei, 2)


def _nev_kiolvas(t):
    nev_raw = _kulcs_keres(t, [
        "nev", "termeknev", "Terméknév", "Termeknev", "Megnevezés", "Megnevezes",
        "Név", "Nev", "Virág", "Virag", "name", "item"
    ])
    if nev_raw is not None:
        s = str(nev_raw).strip()
        if s and s.lower() not in {"tétel", "tetel", "nan", "none"}:
            return s
    return "Ismeretlen növény"


def _kategoria_kiolvas(t):
    kat_raw = _kulcs_keres(t, ["kategoria", "Kategória", "Kategoria", "csoport", "category"])
    if kat_raw is not None and str(kat_raw).strip():
        return str(kat_raw).strip()
    return "Egyéb"


def megjelenit_vevoi_oldal():
    st.markdown(
        """
        <style>
        .block-container {
            padding-top: 1.1rem !important;
            padding-left: 0.6rem !important;
            padding-right: 0.6rem !important;
            max-width: 780px !important;
        }
        div[data-testid="stButton"] > button {
            padding: 0.25rem 0.55rem !important;
            font-size: 0.85rem !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    kinalat_adat, _ = github_json_betoltes(KINALAT_FAJL)
    nyers_lista = []
    ron_arf = 78.0
    frissitve_str = ""

    if isinstance(kinalat_adat, dict):
        nyers_lista = kinalat_adat.get("tetelek") or kinalat_adat.get("items") or kinalat_adat.get("lista") or []
        ron_arf = float(kinalat_adat.get("ron_arfolyam") or 78.0)
        frissitve_str = str(kinalat_adat.get("frissitve") or "")
    elif isinstance(kinalat_adat, list):
        nyers_lista = kinalat_adat

    # Nyelv / pénznem váltó
    nyelv = st.radio(
        "Nyelv / Pénznem (Limbă / Monedă):",
        ["🇭🇺 Magyar (Bruttó Ft)", "🇷🇴 / 🇪🇺 Română / EU (0% VAT LEI)"],
        horizontal=True,
        label_visibility="collapsed",
        key="vevoi_nyelv_valto"
    )
    magyar_mod = nyelv.startswith("🇭🇺")

    if magyar_mod:
        st.subheader("🌸 Virág Rendelés & Előrendelés")
        if frissitve_str:
            st.caption(f"Frissítve: {frissitve_str}")
    else:
        st.subheader("🌸 Comandă & Precomandă Flori")
        if frissitve_str:
            st.caption(f"Actualizat: {frissitve_str}")

    if not nyers_lista:
        st.warning(
            "Jelenleg nincs feltöltött napi kínálat. Kérjük, nézz vissza később!"
            if magyar_mod else
            "Momentan nu există ofertă încărcată. Vă rugăm reveniți mai târziu!"
        )
        return

    # Tisztított kínálat összeállítása
    tiszta_tetelek = []
    for idx, t in enumerate(nyers_lista):
        nev = _nev_kiolvas(t)
        kat = _kategoria_kiolvas(t)
        huf, lei = _ar_kiolvas(t, ron_arf=ron_arf)
        tiszta_tetelek.append({
            "id": idx,
            "nev": nev,
            "kat": kat,
            "huf": huf,
            "lei": lei
        })

    if "vevoi_rendelt_db" not in st.session_state:
        st.session_state["vevoi_rendelt_db"] = {}
    if "vevoi_extra_tetelek" not in st.session_state:
        st.session_state["vevoi_extra_tetelek"] = []
    if "vevoi_aktiv_kat" not in st.session_state:
        st.session_state["vevoi_aktiv_kat"] = "Összes"

    # Végösszeg számítása a felső fix sávhoz
    ossz_db = 0
    ossz_huf = 0
    ossz_lei = 0.0
    kivalasztott_sorok = []

    for item in tiszta_tetelek:
        db = int(st.session_state["vevoi_rendelt_db"].get(item["id"], 0))
        if db > 0:
            ossz_db += db
            ossz_huf += db * item["huf"]
            ossz_lei += db * item["lei"]
            kivalasztott_sorok.append({
                "nev": item["nev"],
                "db": db,
                "ar_huf": item["huf"],
                "ar_lei": item["lei"],
                "osszeg_huf": db * item["huf"],
                "osszeg_lei": round(db * item["lei"], 2),
                "egyedi": False
            })

    for ex in st.session_state["vevoi_extra_tetelek"]:
        db = int(ex.get("db", 0))
        if db > 0:
            ossz_db += db
            kivalasztott_sorok.append({
                "nev": f"[Egyedi] {ex['nev']}",
                "db": db,
                "ar_huf": 0,
                "ar_lei": 0.0,
                "osszeg_huf": 0,
                "osszeg_lei": 0.0,
                "egyedi": True
            })

    # === FELSŐ KOMPAKT RENDELÉS LEADÓ DOBOZ (görgetés nélkül elérhető) ===
    with st.container(border=True):
        c_nev, c_megj = st.columns([1, 1])
        with c_nev:
            vevo_nev = st.text_input(
                "Vevő / Cég neve *" if magyar_mod else "Nume client / Firmă *",
                placeholder="Pl. Virágbolt Szeged" if magyar_mod else "Ex. Florărie Arad",
                key="vevoi_nev_inp"
            )
        with c_megj:
            vevo_megj = st.text_input(
                "Megjegyzés / Szállítás" if magyar_mod else "Observații / Livrare",
                placeholder="Pl. Holnap reggelre" if magyar_mod else "Ex. Mâine dimineață",
                key="vevoi_megj_inp"
            )

        if magyar_mod:
            st.markdown(f"**Kosár:** `{ossz_db} db` | **Végösszeg:** `{ossz_huf:,} Ft`".replace(",", " "))
            kuldes_gomb = st.button("🚀 Rendelés leadása", type="primary", use_container_width=True)
        else:
            st.markdown(f"**Coș:** `{ossz_db} buc` | **Total (0% VAT):** `{ossz_lei:.2f} LEI`")
            kuldes_gomb = st.button("🚀 Trimite comanda", type="primary", use_container_width=True)

        if kuldes_gomb:
            if not vevo_nev.strip():
                st.error("Kérjük, add meg a nevedet!" if magyar_mod else "Vă rugăm introduceți numele!")
            elif not kivalasztott_sorok:
                st.error("Még nem adtál meg darabszámot egyik növényhez sem!" if magyar_mod else "Nu ați selectat nicio cantitate!")
            else:
                most_str = datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M")
                uj_rendeles = {
                    "id": f"R_{int(datetime.now().timestamp())}",
                    "idopont": most_str,
                    "vevo": vevo_nev.strip(),
                    "megjegyzes": vevo_megj.strip(),
                    "nyelv": "HU" if magyar_mod else "RO",
                    "tetelek": kivalasztott_sorok,
                    "ossz_db": ossz_db,
                    "ossz_huf": ossz_huf,
                    "ossz_lei": round(ossz_lei, 2),
                    "kesz": False
                }
                meglevo, _ = github_json_betoltes(RENDELESEK_FAJL)
                lista = meglevo.get("rendelesek", []) if isinstance(meglevo, dict) else []
                lista.append(uj_rendeles)
                mentve = github_json_mentes(RENDELESEK_FAJL, {"rendelesek": lista}, f"Uj vevoi rendeles: {vevo_nev.strip()}")
                if mentve:
                    st.session_state["vevoi_utolso_nyugta"] = uj_rendeles
                    st.session_state["vevoi_rendelt_db"] = {}
                    st.session_state["vevoi_extra_tetelek"] = []
                    st.rerun()
                else:
                    st.error("Hiba a mentés során, próbáld újra!" if magyar_mod else "Eroare la salvare, încercați din nou!")

    # Sikeres rendelés utáni nyugta és Viber továbbítás
    if "vevoi_utolso_nyugta" in st.session_state and st.session_state["vevoi_utolso_nyugta"]:
        ny = st.session_state["vevoi_utolso_nyugta"]
        st.success("✅ Rendelésedet sikeresen rögzítettük!" if magyar_mod else "✅ Comanda a fost înregistrată cu succes!")
        sorok_txt = [f"🌸 RENDELÉS - {ny['vevo']} ({ny['idopont']})"]
        for s in ny["tetelek"]:
            if magyar_mod:
                ar_r = f" ({s['osszeg_huf']:,} Ft)".replace(",", " ") if s["osszeg_huf"] > 0 else ""
                sorok_txt.append(f"- {s['nev']}: {s['db']} db{ar_r}")
            else:
                ar_r = f" ({s['osszeg_lei']:.2f} LEI)" if s["osszeg_lei"] > 0 else ""
                sorok_txt.append(f"- {s['nev']}: {s['db']} buc{ar_r}")
        if ny.get("megjegyzes"):
            sorok_txt.append(f"Megj.: {ny['megjegyzes']}")
        nyugta_szoveg = "\n".join(sorok_txt)
        st.code(nyugta_szoveg, language=None)
        viber_url = f"viber://forward?text={urllib.parse.quote(nyugta_szoveg[:800])}"
        st.link_button("🟣 Küldés Viberen (mobil)", viber_url, use_container_width=True)

    # === BILLENTYŰZETMENTES KATEGÓRIA GOMBOK + KÜLÖN KERESŐ ===
    kategoriak = ["Összes"] + sorted(list({x["kat"] for x in tiszta_tetelek if x["kat"]}))
    if st.session_state["vevoi_aktiv_kat"] not in kategoriak:
        st.session_state["vevoi_aktiv_kat"] = "Összes"

    kat_oszlopok = st.columns(min(len(kategoriak), 4))
    for i, kat_nev in enumerate(kategoriak):
        with kat_oszlopok[i % len(kat_oszlopok)]:
            aktiv_e = (st.session_state["vevoi_aktiv_kat"] == kat_nev)
            cimke = ("All" if kat_nev == "Összes" and not magyar_mod else kat_nev)
            if st.button(
                cimke,
                key=f"kat_btn_{i}",
                type="primary" if aktiv_e else "secondary",
                use_container_width=True
            ):
                st.session_state["vevoi_aktiv_kat"] = kat_nev
                st.rerun()

    kereses = st.text_input(
        "🔍 Keresés név alapján" if magyar_mod else "🔍 Căutare după nume",
        placeholder="Írd be a virág nevét..." if magyar_mod else "Scrieți numele florii...",
        label_visibility="collapsed",
        key="vevoi_kereso_inp"
    ).strip().lower()

    # Szűrt táblázat összeállítása
    szurt = []
    for item in tiszta_tetelek:
        if st.session_state["vevoi_aktiv_kat"] != "Összes" and item["kat"] != st.session_state["vevoi_aktiv_kat"]:
            continue
        if kereses and kereses not in item["nev"].lower():
            continue
        szurt.append({
            "ID": item["id"],
            "Növény": item["nev"],
            "Ár": item["huf"] if magyar_mod else item["lei"],
            "Db": int(st.session_state["vevoi_rendelt_db"].get(item["id"], 0))
        })

    if szurt:
        df_tabla = pd.DataFrame(szurt)
        ar_cimke = "Ft" if magyar_mod else "LEI"
        ar_format = "%d Ft" if magyar_mod else "%.2f LEI"

        szerk_df = st.data_editor(
            df_tabla,
            use_container_width=True,
            hide_index=True,
            column_order=["Növény", "Ár", "Db"],
            disabled=["Növény", "Ár"],
            column_config={
                "Növény": st.column_config.TextColumn(
                    "Növény" if magyar_mod else "Plantă",
                    width="medium"
                ),
                "Ár": st.column_config.NumberColumn(
                    ar_cimke,
                    format=ar_format,
                    width="small"
                ),
                "Db": st.column_config.NumberColumn(
                    "Db" if magyar_mod else "Buc",
                    min_value=0,
                    max_value=9999,
                    step=1,
                    width="small"
                ),
            },
            key=f"vevoi_tabla_{st.session_state['vevoi_aktiv_kat']}_{kereses}_{magyar_mod}"
        )

        valtozott = False
        for _, r in szerk_df.iterrows():
            tid = int(r["ID"])
            uj_db = int(r["Db"]) if pd.notna(r["Db"]) else 0
            regi_db = int(st.session_state["vevoi_rendelt_db"].get(tid, 0))
            if uj_db != regi_db:
                st.session_state["vevoi_rendelt_db"][tid] = uj_db
                valtozott = True
        if valtozott:
            st.rerun()
    else:
        st.info("Nincs találat a szűrésre." if magyar_mod else "Niciun rezultat găsit.")

    # === NEM LISTÁS / EGYEDI ELŐRENDELÉSI TÉTEL HOZZÁADÁSA ===
    with st.expander("➕ Egyéb / Nem listás tétel hozzáadása" if magyar_mod else "➕ Adaugă produs suplimentar"):
        ec1, ec2, ec3 = st.columns([3, 1, 1])
        with ec1:
            ex_nev = st.text_input("Növény neve" if magyar_mod else "Nume plantă", key="ex_nev_inp")
        with ec2:
            ex_db = st.number_input("Db" if magyar_mod else "Buc", min_value=1, value=1, step=1, key="ex_db_inp")
        with ec3:
            st.write("")
            st.write("")
            if st.button("➕", key="ex_add_btn", use_container_width=True):
                if ex_nev.strip():
                    st.session_state["vevoi_extra_tetelek"].append({"nev": ex_nev.strip(), "db": int(ex_db)})
                    st.rerun()

        if st.session_state["vevoi_extra_tetelek"]:
            for idx_e, ex in enumerate(st.session_state["vevoi_extra_tetelek"]):
                c_txt, c_del = st.columns([4, 1])
                c_txt.write(f"• **{ex['nev']}** — {ex['db']} db")
                if c_del.button("🗑️", key=f"del_ex_{idx_e}"):
                    st.session_state["vevoi_extra_tetelek"].pop(idx_e)
                    st.rerun()


def megjelenit_beerkezett_rendelesek():
    st.subheader("🛒 Beérkezett Vevői Rendelések & Előrendelések")

    c_friss, c_torol = st.columns([1, 1])
    with c_friss:
        if st.button("🔄 Rendelések frissítése felhőből", use_container_width=True):
            st.rerun()
    with c_torol:
        if st.button("🗑️ Összes mai rendelés törlése", use_container_width=True):
            github_json_mentes(RENDELESEK_FAJL, {"rendelesek": []}, "Rendelesek torlese")
            st.toast("🗑️ Rendelések törölve!")
            st.rerun()

    adat, _ = github_json_betoltes(RENDELESEK_FAJL)
    rendelesek = adat.get("rendelesek", []) if isinstance(adat, dict) else []

    if not rendelesek:
        st.info("Még nem érkezett be vevői rendelés.")
        return

    # 1. AKTÍV SZEDŐLISTA (csak a még nem kipipált rendelésekből)
    st.markdown("### 📦 Aktív Szedőlista (Nyitott rendelések összesítve)")
    szedo_map = {}
    for r in rendelesek:
        if r.get("kesz", False):
            continue
        for t in r.get("tetelek", []):
            nev = t.get("nev", "Ismeretlen")
            db = int(t.get("db", 0))
            osszeg_huf = int(t.get("osszeg_huf", 0))
            if nev not in szedo_map:
                szedo_map[nev] = {"Növény": nev, "Összes db": 0, "Érték (Ft)": 0}
            szedo_map[nev]["Összes db"] += db
            szedo_map[nev]["Érték (Ft)"] += osszeg_huf

    if szedo_map:
        df_szedo = pd.DataFrame(list(szedo_map.values())).sort_values("Növény")
        st.dataframe(df_szedo, use_container_width=True, hide_index=True)
    else:
        st.success("🎉 Minden beérkezett rendelés össze van készítve (kipipálva)!")

    st.divider()

    # 2. VEVŐNKÉNTI RÉSZLETES BONTÁS & KIPÁLÁS
    st.markdown("### 👤 Vevőnkénti bontás (Csomagoláshoz)")
    valtozott_allapot = False

    for idx, r in enumerate(rendelesek):
        kesz_e = bool(r.get("kesz", False))
        statusz_ikon = "✅" if kesz_e else "⏳"
        cim = f"{statusz_ikon} {r.get('vevo', 'Vevő')} — {r.get('ossz_db', 0)} db | {r.get('ossz_huf', 0):,} Ft ({r.get('idopont', '')})".replace(",", " ")
        with st.expander(cim, expanded=not kesz_e):
            if r.get("megjegyzes"):
                st.info(f"📝 Megjegyzés: {r['megjegyzes']}")

            t_sorok = []
            for t in r.get("tetelek", []):
                t_sorok.append({
                    "Növény": t.get("nev", ""),
                    "Darab": int(t.get("db", 0)),
                    "Egységár (Ft)": int(t.get("ar_huf", 0)),
                    "Összesen (Ft)": int(t.get("osszeg_huf", 0)),
                    "Összesen (LEI)": float(t.get("osszeg_lei", 0.0))
                })
            if t_sorok:
                st.dataframe(pd.DataFrame(t_sorok), use_container_width=True, hide_index=True)

            uj_kesz = st.checkbox(
                "✅ Összekészítve (levonás az aktív szedőlistából)",
                value=kesz_e,
                key=f"rend_kesz_{r.get('id', idx)}"
            )
            if uj_kesz != kesz_e:
                rendelesek[idx]["kesz"] = uj_kesz
                valtozott_allapot = True

    if valtozott_allapot:
        github_json_mentes(RENDELESEK_FAJL, {"rendelesek": rendelesek}, "Rendeles allapot frissites")
        st.rerun()

    # Excel letöltés
    export_sorok = []
    for r in rendelesek:
        for t in r.get("tetelek", []):
            export_sorok.append({
                "Időpont": r.get("idopont", ""),
                "Vevő": r.get("vevo", ""),
                "Státusz": "Kész" if r.get("kesz") else "Nyitott",
                "Növény": t.get("nev", ""),
                "Darab": int(t.get("db", 0)),
                "Egységár (Ft)": int(t.get("ar_huf", 0)),
                "Összeg (Ft)": int(t.get("osszeg_huf", 0)),
                "Összeg (LEI)": float(t.get("osszeg_lei", 0.0)),
                "Megjegyzés": r.get("megjegyzes", "")
            })
    if export_sorok:
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            pd.DataFrame(export_sorok).to_excel(writer, index=False, sheet_name="Rendelesek")
        st.download_button(
            "📥 Összes rendelés letöltése Excelben",
            data=buf.getvalue(),
            file_name=f"vevoi_rendelesek_{datetime.now(ZoneInfo('Europe/Budapest')).strftime('%Y_%m_%d')}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True
        )
