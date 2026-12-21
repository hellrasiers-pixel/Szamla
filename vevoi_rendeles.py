import json
import urllib.parse
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd
import streamlit as st
from kategoria_seged import github_adatok, github_json_betoltes, github_json_mentes


def _szamra(val):
    if val is None:
        return 0.0
    if isinstance(val, (int, float)):
        return float(val) if pd.notna(val) else 0.0
    s = str(val).replace("Ft", "").replace("LEI", "").replace("RON", "").replace(" ", "").replace("\xa0", "").replace(",", ".").strip()
    try:
        return float(s)
    except Exception:
        return 0.0


def _nev_kiolvas(tetel):
    if not isinstance(tetel, dict):
        return ""
    for k in ["nev", "Terméknév", "Termeknev", "Megnevezés", "Megnevezes", "name", "Név", "Nev"]:
        v = tetel.get(k)
        if v is not None and str(v).strip() and str(v).strip().lower() not in ["tétel", "tetel", "none", "nan"]:
            return str(v).strip()
    for k, v in tetel.items():
        if isinstance(v, str) and v.strip() and v.strip().lower() not in ["tétel", "tetel", "none", "nan"]:
            if not any(x in k.lower() for x in ["kat", "id", "datum", "penz"]):
                return v.strip()
    return ""


def _ar_kiolvas(tetel):
    if not isinstance(tetel, dict):
        return 0
    for k in ["ar_huf", "Eladási ár (Ft)", "Eladasi ar (Ft)", "eladasi_ar", "brutto_ar", "Bruttó ár", "ar", "Ar", "price"]:
        if k in tetel:
            sz = _szamra(tetel[k])
            if sz > 0:
                return int(round(sz))
    for k, v in tetel.items():
        kl = k.lower()
        if any(w in kl for w in ["ar", "ár", "huf", "ft", "price"]) and not any(w in kl for w in ["beker", "alap", "szorzo", "lei", "ron"]):
            sz = _szamra(v)
            if sz > 0:
                return int(round(sz))
    for k, v in tetel.items():
        kl = k.lower()
        if not any(w in kl for w in ["db", "egyseg", "box", "szorzo", "lei", "ron", "id"]):
            sz = _szamra(v)
            if sz >= 50:
                return int(round(sz))
    return 0


def _biztos_github_mentes(fajlnev, adat_dict, uzenet="Adatok mentese"):
    token, repo = github_adatok()
    if not token or not repo:
        return False
    p = chr(47)
    host = "api" + "." + "github" + "." + "com"
    url = f"https:{p}{p}{host}{p}repos{p}{repo}{p}contents{p}{fajlnev}"
    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json",
        "Content-Type": "application/json",
        "User-Agent": "StreamlitApp"
    }
    sha_kulcs = f"gh_sha_{fajlnev}"
    import base64
    uj_tartalom = json.dumps(adat_dict, ensure_ascii=False, indent=2).encode("utf-8")

    for probalkozas in range(3):
        sha = None
        try:
            req_get = urllib.request.Request(f"{url}?t={int(datetime.now().timestamp())}_{probalkozas}", headers=headers)
            with urllib.request.urlopen(req_get, timeout=8) as resp:
                sha = json.loads(resp.read().decode("utf-8")).get("sha")
        except Exception:
            sha = None

        payload = {
            "message": uzenet,
            "content": base64.b64encode(uj_tartalom).decode("utf-8")
        }
        if sha:
            payload["sha"] = sha

        try:
            req_put = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="PUT")
            with urllib.request.urlopen(req_put, timeout=10) as resp:
                res = json.loads(resp.read().decode("utf-8"))
                st.session_state[sha_kulcs] = res.get("content", {}).get("sha")
            return True
        except urllib.error.HTTPError as he:
            if he.code == 409:
                st.session_state.pop(sha_kulcs, None)
                continue
            st.error(f"⚠️ GitHub mentési hiba ({fajlnev}): HTTP {he.code}")
            return False
        except Exception as e:
            st.error(f"⚠️ GitHub mentési hiba ({fajlnev}): {e}")
            return False
    return False


def _kinalat_betolt():
    adat, _ = github_json_betoltes("aktualis_kinalat.json")
    return adat if isinstance(adat, dict) else {}


def _rendelesek_betolt():
    adat, _ = github_json_betoltes("bejovo_rendelesek.json")
    if isinstance(adat, dict):
        return adat.get("rendelesek", [])
    return []


def megjelenit_vevoi_oldal():
    st.markdown(
        """
        <style>
        .block-container { padding-top: 1rem; padding-left: 0.6rem; padding-right: 0.6rem; max-width: 750px; }
        </style>
        """,
        unsafe_allow_html=True
    )

    kinalat_adat = _kinalat_betolt()
    nyers_tetelek = kinalat_adat.get("tetelek", [])
    ron_arfolyam = float(kinalat_adat.get("ron_arfolyam", 78.0))
    frissitve = kinalat_adat.get("frissitve", "")

    nyelv = st.radio(
        "Nyelv / Pénznem:",
        ["🇭🇺 Magyar (Bruttó HUF)", "🇷🇴 / 🇪🇺 EU / Román (0% VAT – LEI & HUF)"],
        horizontal=True,
        label_visibility="collapsed"
    )
    eu_mod = "EU" in nyelv

    if eu_mod:
        st.subheader("🌷 Flower Order / Comandă Flori (0% VAT)")
        if frissitve:
            st.caption(f"Price list updated: {frissitve} | 1 LEI ≈ {ron_arfolyam:.2f} HUF")
    else:
        st.subheader("🌷 Virág Rendelés & Előrendelés")
        if frissitve:
            st.caption(f"Kínálat frissítve: {frissitve}")

    if not nyers_tetelek:
        st.warning("Jelenleg nincs feltöltött napi kínálat. Kérjük, nézz vissza kicsit később!")
        return

    feldolgozott = []
    kategoriak = ["Összes"]
    for idx, t in enumerate(nyers_tetelek):
        nev = _nev_kiolvas(t)
        if not nev:
            continue
        ar_huf = _ar_kiolvas(t)
        ar_lei = round((ar_huf / 1.27) / ron_arfolyam, 2) if ron_arfolyam > 0 else 0.0
        kat = str(t.get("kategoria", t.get("Kategória", "Egyéb"))).strip() or "Egyéb"
        if kat not in kategoriak:
            kategoriak.append(kat)
        feldolgozott.append({
            "id": idx,
            "Növény": nev,
            "Kategória": kat,
            "Ft": ar_huf,
            "LEI": ar_lei
        })

    if "vevo_mennyisegek" not in st.session_state:
        st.session_state["vevo_mennyisegek"] = {}
    if "vevo_aktiv_kat" not in st.session_state:
        st.session_state["vevo_aktiv_kat"] = "Összes"
    if "vevo_extra_tetelek" not in st.session_state:
        st.session_state["vevo_extra_tetelek"] = []

    # === RÖGZÍTETT FELSŐ RENDELÉS-LEADÓ DOBOZ ===
    with st.container(border=True):
        c1, c2 = st.columns(2)
        with c1:
            vevo_nev = st.text_input(
                "Name / Company *" if eu_mod else "Név / Virágbolt neve *",
                placeholder="Pl. Kovács Virágbolt"
            )
        with c2:
            vevo_megj = st.text_input(
                "Note / Delivery time" if eu_mod else "Megjegyzés / Átvétel",
                placeholder="Pl. Holnap reggel 7-re"
            )

        kivalasztott_tetelek = []
        osszes_db = 0
        osszes_huf = 0
        osszes_lei = 0.0

        for item in feldolgozott:
            db = int(st.session_state["vevo_mennyisegek"].get(item["id"], 0))
            if db > 0:
                kivalasztott_tetelek.append({
                    "nev": item["Növény"],
                    "db": db,
                    "ar_huf": item["Ft"],
                    "ar_lei": item["LEI"]
                })
                osszes_db += db
                osszes_huf += db * item["Ft"]
                osszes_lei += db * item["LEI"]

        for ex in st.session_state["vevo_extra_tetelek"]:
            kivalasztott_tetelek.append({
                "nev": f"[Egyedi] {ex['nev']}",
                "db": ex["db"],
                "ar_huf": 0,
                "ar_lei": 0.0
            })
            osszes_db += ex["db"]

        if eu_mod:
            st.markdown(f"**Selected:** `{osszes_db} pcs` | **Total (0% VAT):** `{osszes_lei:,.2f} LEI` (~`{osszes_huf:,} Ft`)".replace(",", " "))
        else:
            st.markdown(f"**Kiválasztva:** `{osszes_db} db` | **Összesen (bruttó):** `{osszes_huf:,} Ft`".replace(",", " "))

        gomb_szoveg = "🚀 Send Order" if eu_mod else "🚀 Rendelés leadása"
        if st.button(gomb_szoveg, type="primary", use_container_width=True):
            if not vevo_nev.strip():
                st.error("Please enter your name!" if eu_mod else "Kérlek, add meg a neved vagy a bolt nevét!")
            elif not kivalasztott_tetelek:
                st.error("Please select at least 1 item!" if eu_mod else "Kérlek, írj be legalább 1 tételhez darabszámot!")
            else:
                most_str = datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M")
                uj_rendeles = {
                    "id": f"ord_{int(datetime.now().timestamp())}",
                    "ido": most_str,
                    "vevo": vevo_nev.strip(),
                    "megjegyzes": vevo_megj.strip(),
                    "eu_mod": eu_mod,
                    "tetelek": kivalasztott_tetelek,
                    "osszes_db": osszes_db,
                    "osszes_huf": osszes_huf,
                    "osszes_lei": round(osszes_lei, 2),
                    "kesz": False
                }
                meglevo = _rendelesek_betolt()
                meglevo.append(uj_rendeles)
                if _biztos_github_mentes("bejovo_rendelesek.json", {"rendelesek": meglevo}, f"Uj rendeles: {vevo_nev.strip()}"):
                    st.session_state["utolso_sikeres_rendeles"] = uj_rendeles
                    st.session_state["vevo_mennyisegek"] = {}
                    st.session_state["vevo_extra_tetelek"] = []
                    st.rerun()

    if "utolso_sikeres_rendeles" in st.session_state and st.session_state["utolso_sikeres_rendeles"]:
        r_sik = st.session_state["utolso_sikeres_rendeles"]
        st.success("✅ Order received! / Rendelés sikeresen rögzítve!")
        sorok = [f"🌷 RENDELÉS - {r_sik['vevo']} ({r_sik['ido']})"]
        if r_sik.get("megjegyzes"):
            sorok.append(f"Megjegyzés: {r_sik['megjegyzes']}")
        for t in r_sik["tetelek"]:
            ar_txt = f" ({t['ar_lei']} LEI)" if r_sik.get("eu_mod") else (f" ({t['ar_huf']} Ft)" if t['ar_huf'] > 0 else "")
            sorok.append(f"• {t['db']} db {t['nev']}{ar_txt}")
        visszaig_szoveg = "\n".join(sorok)
        st.code(visszaig_szoveg, language=None)
        viber_url = f"viber://forward?text={urllib.parse.quote(visszaig_szoveg)}"
        st.link_button("🟣 Megnyitás Viberben", viber_url, use_container_width=True)

    # === BILLENTYŰZETMENTES KATEGÓRIA GOMBOK + KERESŐ ===
    kereses = st.text_input(
        "🔍 Search flower..." if eu_mod else "🔍 Keresés növény nevére...",
        placeholder="Pl. Orchidea, Rózsa..."
    )

    if len(kategoriak) > 1:
        kat_cols = st.columns(min(4, len(kategoriak)))
        for i, k_nev in enumerate(kategoriak):
            with kat_cols[i % len(kat_cols)]:
                aktiv = (st.session_state["vevo_aktiv_kat"] == k_nev)
                if st.button(
                    f"✓ {k_nev}" if aktiv else k_nev,
                    key=f"kat_btn_{i}",
                    type="primary" if aktiv else "secondary",
                    use_container_width=True
                ):
                    st.session_state["vevo_aktiv_kat"] = k_nev
                    st.rerun()

    szurt = []
    for item in feldolgozott:
        if st.session_state["vevo_aktiv_kat"] != "Összes" and item["Kategória"] != st.session_state["vevo_aktiv_kat"]:
            continue
        if kereses.strip() and kereses.strip().lower() not in item["Növény"].lower():
            continue
        szurt.append({
            "id": item["id"],
            "Növény": item["Növény"],
            "Ár": item["LEI"] if eu_mod else item["Ft"],
            "Db": int(st.session_state["vevo_mennyisegek"].get(item["id"], 0))
        })

    if szurt:
        df_mutat = pd.DataFrame(szurt)
        ar_cimke = "LEI" if eu_mod else "Ft"
        ar_fmt = "%.2f LEI" if eu_mod else "%d Ft"

        szerk_df = st.data_editor(
            df_mutat[["Növény", "Ár", "Db"]],
            use_container_width=True,
            hide_index=True,
            disabled=["Növény", "Ár"],
            column_config={
                "Növény": st.column_config.TextColumn("Növény", width="medium"),
                "Ár": st.column_config.NumberColumn(ar_cimke, format=ar_fmt, width="small"),
                "Db": st.column_config.NumberColumn("Db", min_value=0, max_value=9999, step=1, width="small")
            },
            key=f"vevo_tabla_{st.session_state['vevo_aktiv_kat']}_{kereses}_{eu_mod}"
        )

        valtozott = False
        for idx_row, row in szerk_df.iterrows():
            orig_id = szurt[idx_row]["id"]
            uj_db = int(row["Db"]) if pd.notna(row["Db"]) else 0
            if st.session_state["vevo_mennyisegek"].get(orig_id, 0) != uj_db:
                st.session_state["vevo_mennyisegek"][orig_id] = uj_db
                valtozott = True
        if valtozott:
            st.rerun()
    else:
        st.info("Nincs találat a szűrésre.")

    with st.expander("➕ Egyéb / Nem listás növény hozzáadása"):
        ec1, ec2, ec3 = st.columns([3, 1, 1])
        with ec1:
            ex_nev = st.text_input("Növény megnevezése", key="ex_nev_in")
        with ec2:
            ex_db = st.number_input("Db", min_value=1, value=1, step=1, key="ex_db_in")
        with ec3:
            st.write("")
            st.write("")
            if st.button("Hozzáad", key="ex_add_btn"):
                if ex_nev.strip():
                    st.session_state["vevo_extra_tetelek"].append({"nev": ex_nev.strip(), "db": int(ex_db)})
                    st.rerun()


def megjelenit_beerkezett_rendelesek():
    st.subheader("🛒 Beérkezett Vevői Rendelések")

    c_top1, c_top2 = st.columns([1, 1])
    with c_top1:
        if st.button("🔄 Rendelések frissítése", use_container_width=True):
            st.rerun()
    with c_top2:
        if st.button("🗑️ Összes rendelés törlése (nap vége)", use_container_width=True):
            if _biztos_github_mentes("bejovo_rendelesek.json", {"rendelesek": []}, "Rendelesek torlese"):
                st.toast("✅ Minden rendelés törölve!")
                st.rerun()

    rendelesek = _rendelesek_betolt()
    if not rendelesek:
        st.info("Még nem érkezett rendelés a vevői linkről.")
        return

    # === 1. AKTÍV SZEDŐLISTA (CSAK A MÉG NEM KIPIPÁLT RENDELÉSEKBŐL) ===
    st.markdown("#### 📦 Aktív Szedőlista (Nyitott rendelések összesítve)")
    szedo = {}
    for r in rendelesek:
        if r.get("kesz", False):
            continue
        for t in r.get("tetelek", []):
            nev = t.get("nev", "Ismeretlen")
            db = int(t.get("db", 0))
            szedo[nev] = szedo.get(nev, 0) + db

    if szedo:
        df_szedo = pd.DataFrame([{"Növény": k, "Összesítve (db)": v} for k, v in sorted(szedo.items())])
        st.dataframe(df_szedo, use_container_width=True, hide_index=True)
    else:
        st.success("🎉 Minden beérkezett rendelés össze van készítve!")

    st.divider()

    # === 2. VEVŐNKÉNTI BONTÁS & TÖRLÉS ===
    st.markdown("#### 👤 Rendelések vevőnként")
    valtozott_lista = False
    uj_rendeles_lista = []

    for i, r in enumerate(rendelesek):
        allapot_ikon = "✅" if r.get("kesz") else "⏳"
        cim = f"{allapot_ikon} {r.get('vevo', 'Vevő')} — {r.get('osszes_db', 0)} db | {r.get('osszes_huf', 0):,} Ft ({r.get('ido', '')})".replace(",", " ")
        with st.expander(cim, expanded=not r.get("kesz", False)):
            if r.get("megjegyzes"):
                st.info(f"📝 Megjegyzés: {r['megjegyzes']}")

            t_sorok = []
            for t in r.get("tetelek", []):
                db = int(t.get("db", 0))
                ar = int(t.get("ar_huf", 0))
                t_sorok.append({
                    "Növény": t.get("nev", ""),
                    "Db": db,
                    "Egységár (Ft)": ar,
                    "Összesen (Ft)": db * ar
                })
            if t_sorok:
                st.dataframe(pd.DataFrame(t_sorok), use_container_width=True, hide_index=True)

            bc1, bc2 = st.columns([2, 1])
            with bc1:
                uj_kesz = st.checkbox("✅ Összekészítve (levonás a szedőlistából)", value=bool(r.get("kesz", False)), key=f"kesz_chk_{r.get('id', i)}_{i}")
            with bc2:
                torol_ez = st.button("🗑️ Rendelés törlése", key=f"del_ord_{r.get('id', i)}_{i}", use_container_width=True)

            if torol_ez:
                valtozott_lista = True
                continue

            if uj_kesz != bool(r.get("kesz", False)):
                r["kesz"] = uj_kesz
                valtozott_lista = True

            uj_rendeles_lista.append(r)

    if valtozott_lista:
        if _biztos_github_mentes("bejovo_rendelesek.json", {"rendelesek": uj_rendeles_lista}, "Rendeles allapot frissites"):
            st.rerun()
