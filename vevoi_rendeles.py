import io
import uuid
import streamlit as st
import pandas as pd
from datetime import datetime
from zoneinfo import ZoneInfo
from kategoria_seged import github_adatok, github_json_betoltes, github_json_mentes

def _betolt_kinalat():
    adat, _ = github_json_betoltes("aktualis_kinalat.json")
    return adat if isinstance(adat, dict) else {}

def _betolt_rendelesek():
    adat, sha = github_json_betoltes("bejovo_rendelesek.json")
    if sha:
        st.session_state["gh_sha_bejovo_rendelesek.json"] = sha
    if isinstance(adat, dict) and isinstance(adat.get("rendelesek"), list):
        return adat["rendelesek"]
    return []

def _ment_rendelesek(rendeles_lista, uzenet="Vevoi rendelesek frissitese"):
    csomag = {
        "frissitve": datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M"),
        "rendelesek": rendeles_lista
    }
    return github_json_mentes("bejovo_rendelesek.json", csomag, uzenet)

def megjelenit_vevoi_oldal():
    st.set_page_config(page_title="Virág Rendelés", page_icon="🌸", layout="centered")
    st.markdown(
        """
        <style>
            [data-testid="stSidebar"] {display: none;}
            [data-testid="collapsedControl"] {display: none;}
        </style>
        """,
        unsafe_allow_html=True
    )

    nyelv = st.radio(
        "Nyelv / Language / Limbă:",
        ["🇭🇺 Magyar (Bruttó Ft)", "🇪🇺 / 🇷🇴 English / Română (0% VAT - LEI & HUF)"],
        horizontal=True
    )
    eu_mod = "EU" in nyelv

    kinalat = _betolt_kinalat()
    tetelek = kinalat.get("tetelek", [])
    frissitve = kinalat.get("frissitve", "")
    nyitas = kinalat.get("nyitasi_ido", "")

    if eu_mod:
        st.title("🌸 Flower & Plant Order Form")
        if frissitve:
            st.caption(f"Updated: {frissitve} | Pickup / Open: {nyitas} | Prices: 0% VAT (EU)")
    else:
        st.title("🌸 Virág & Növény Rendelőlap")
        if frissitve:
            st.caption(f"Frissítve: {frissitve} | Átvétel / Nyitás: {nyitas}-tól | Bruttó Ft árak")

    if not tetelek:
        st.warning("Jelenleg nincs publikált napi kínálat. / No active offer list available right now.")

    st.divider()
    c1, c2 = st.columns(2)
    with c1:
        vevo_nev = st.text_input(
            "Vevő neve / Cégnév *" if not eu_mod else "Customer / Company Name *",
            placeholder="pl. Virágbolt Szeged" if not eu_mod else "e.g. Flower Shop Arad"
        )
    with c2:
        vevo_tel = st.text_input(
            "Telefonszám (opcionális)" if not eu_mod else "Phone number (optional)",
            placeholder="+36..." if not eu_mod else "+40..."
        )
    megjegyzes = st.text_input(
        "Megjegyzés / Átvétel időpontja" if not eu_mod else "Note / Pickup time",
        placeholder="pl. Holnap reggel 7-kor viszem" if not eu_mod else "e.g. Tomorrow morning pickup"
    )

    st.divider()
    st.subheader("🌷 Napi kínálat" if not eu_mod else "🌷 Available Items")
    kereso = st.text_input(
        "🔍 Keresés a növények között:" if not eu_mod else "🔍 Search flowers / plants:",
        placeholder="Írd be a növény nevét..." if not eu_mod else "Type flower name..."
    ).strip().lower()

    kivalasztott_tetelek = []
    if tetelek:
        szurt = [
            (idx, t) for idx, t in enumerate(tetelek)
            if not kereso or kereso in str(t.get("termeknev", "")).lower() or kereso in str(t.get("kategoria", "")).lower()
        ]
        if not szurt:
            st.info("Nincs a keresésnek megfelelő növény. / No matching items found.")

        for idx, t in szurt:
            nev = str(t.get("termeknev", "Ismeretlen"))
            brutto_ft = int(t.get("brutto_ft", 0))
            netto_ft = int(t.get("netto_ft", round(brutto_ft / 1.27)))
            netto_lei = float(t.get("netto_lei", 0.0))

            ar_szoveg = (
                f"{netto_lei:.2f} LEI ({netto_ft:,} Ft) + 0% VAT".replace(",", " ")
                if eu_mod else f"{brutto_ft:,} Ft / db".replace(",", " ")
            )

            col_nev, col_db = st.columns([3, 1])
            with col_nev:
                st.markdown(f"**{nev}**")
                st.caption(f"💰 {ar_szoveg}")
            with col_db:
                db = st.number_input(
                    "Db",
                    min_value=0,
                    max_value=5000,
                    value=0,
                    step=1,
                    key=f"vevo_qty_{idx}",
                    label_visibility="collapsed"
                )
            if db > 0:
                kivalasztott_tetelek.append({
                    "termeknev": nev,
                    "db": int(db),
                    "egysegar_ft": netto_ft if eu_mod else brutto_ft,
                    "egysegar_lei": netto_lei if eu_mod else 0.0,
                    "osszeg_ft": int(db) * (netto_ft if eu_mod else brutto_ft),
                    "osszeg_lei": round(int(db) * netto_lei, 2) if eu_mod else 0.0,
                    "egyedi": False
                })

    # Kézi / nem listás tétel hozzáadása
    st.divider()
    with st.expander("➕ Egyéb / Nem listás tétel hozzáadása (Előrendelés)" if not eu_mod else "➕ Add Custom / Unlisted Item (Pre-order)"):
        if "egyedi_sorok_szama" not in st.session_state:
            st.session_state["egyedi_sorok_szama"] = 1
        for i in range(st.session_state["egyedi_sorok_szama"]):
            ec1, ec2 = st.columns([3, 1])
            with ec1:
                e_nev = st.text_input(
                    f"Kért növény neve #{i+1}" if not eu_mod else f"Requested item #{i+1}",
                    key=f"egyedi_nev_{i}"
                ).strip()
            with ec2:
                e_db = st.number_input(
                    "Db",
                    min_value=0,
                    max_value=5000,
                    value=0,
                    step=1,
                    key=f"egyedi_db_{i}"
                )
            if e_nev and e_db > 0:
                kivalasztott_tetelek.append({
                    "termeknev": f"[Egyedi] {e_nev}",
                    "db": int(e_db),
                    "egysegar_ft": 0,
                    "egysegar_lei": 0.0,
                    "osszeg_ft": 0,
                    "osszeg_lei": 0.0,
                    "egyedi": True
                })
        if st.button("➕ Még egy egyedi sor" if not eu_mod else "➕ Add another custom row"):
            st.session_state["egyedi_sorok_szama"] += 1
            st.rerun()

    # Összesítés és beküldés
    st.divider()
    ossz_db = sum(x["db"] for x in kivalasztott_tetelek)
    ossz_ft = sum(x["osszeg_ft"] for x in kivalasztott_tetelek)
    ossz_lei = round(sum(x["osszeg_lei"] for x in kivalasztott_tetelek), 2)

    if eu_mod:
        st.markdown(f"### Total: **{ossz_db} pcs** | **{ossz_lei:.2f} LEI** ({ossz_ft:,} Ft) + 0% VAT".replace(",", " "))
    else:
        st.markdown(f"### Összesen: **{ossz_db} db** | **{ossz_ft:,} Ft**".replace(",", " "))

    gomb_felirat = "🚀 Rendelés elküldése" if not eu_mod else "🚀 Submit Order"
    if st.button(gomb_felirat, type="primary", use_container_width=True):
        if not vevo_nev.strip():
            st.error("Kérlek add meg a neved vagy a céged nevét! / Please enter your name!")
        elif not kivalasztott_tetelek:
            st.error("Nem választottál ki egyetlen növényt sem! / Please select at least one item!")
        else:
            meglevo = _betolt_rendelesek()
            uj_rendeles = {
                "id": str(uuid.uuid4())[:8],
                "idopont": datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M"),
                "vevo": vevo_nev.strip(),
                "telefon": vevo_tel.strip(),
                "megjegyzes": megjegyzes.strip(),
                "penznem_mod": "EU_0_VAT" if eu_mod else "HU_BRUTTO",
                "ossz_db": ossz_db,
                "ossz_ft": ossz_ft,
                "ossz_lei": ossz_lei,
                "kesz": False,
                "tetelek": kivalasztott_tetelek
            }
            meglevo.append(uj_rendeles)
            if _ment_rendelesek(meglevo, f"Uj rendeles: {vevo_nev.strip()}"):
                st.success(
                    "✅ Rendelésed sikeresen rögzítve! Köszönjük!"
                    if not eu_mod else "✅ Your order has been submitted! Thank you!"
                )
                st.balloons()
            else:
                st.error("Hiba történt a mentés során, kérlek próbáld újra!")

def megjelenit_admin_rendelesek():
    st.subheader("🛒 Beérkezett Vevői Rendelések & Előrendelések")

    ac1, ac2 = st.columns([2, 1])
    with ac1:
        if st.button("🔄 Rendelések frissítése felhőből", use_container_width=True):
            st.rerun()
    with ac2:
        if st.button("🗑️ Összes beérkezett rendelés törlése", use_container_width=True):
            if _ment_rendelesek([], "Bejovo rendelesek uritese"):
                st.success("Minden rendelés törölve.")
                st.rerun()

    rendelesek = _betolt_rendelesek()
    if not rendelesek:
        st.info("Még nem érkezett rendelés a vevői linken keresztül.")
        return

    # 1. Fajtánkénti összesítés (Szedőlista)
    st.markdown("### 📦 Összesítés fajtánként (Szedőlista)")
    szedo_map = {}
    for r in rendelesek:
        for t in r.get("tetelek", []):
            nev = str(t.get("termeknev", "Ismeretlen"))
            db = int(t.get("db", 0))
            osszeg_ft = int(t.get("osszeg_ft", 0))
            if nev not in szedo_map:
                szedo_map[nev] = {"Növény / Tétel neve": nev, "Összes kért db": 0, "Becsült érték (Ft)": 0}
            szedo_map[nev]["Összes kért db"] += db
            szedo_map[nev]["Becsült érték (Ft)"] += osszeg_ft

    df_szedo = pd.DataFrame(list(szedo_map.values())).sort_values(by="Növény / Tétel neve")
    st.dataframe(df_szedo, use_container_width=True, hide_index=True)

    # Excel letöltés a szedőlistáról és vevői bontásról
    reszletes_sorok = []
    for r in rendelesek:
        for t in r.get("tetelek", []):
            reszletes_sorok.append({
                "Időpont": r.get("idopont", ""),
                "Vevő": r.get("vevo", ""),
                "Telefon": r.get("telefon", ""),
                "Megjegyzés": r.get("megjegyzes", ""),
                "Típus": "EU 0% ÁFA" if r.get("penznem_mod") == "EU_0_VAT" else "Magyar Bruttó",
                "Növény neve": t.get("termeknev", ""),
                "Mennyiség (db)": int(t.get("db", 0)),
                "Egységár (Ft)": int(t.get("egysegar_ft", 0)),
                "Összeg (Ft)": int(t.get("osszeg_ft", 0)),
                "Összeg (LEI)": float(t.get("osszeg_lei", 0.0)),
                "Összekészítve": "Igen" if r.get("kesz") else "Nem"
            })
    df_reszletes = pd.DataFrame(reszletes_sorok)

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df_szedo.to_excel(writer, sheet_name="Szedolista", index=False)
        df_reszletes.to_excel(writer, sheet_name="Vevonkenti_bontas", index=False)
    st.download_button(
        "📥 Összes rendelés letöltése Excelben (.xlsx)",
        data=buf.getvalue(),
        file_name=f"vevoi_rendelesek_{datetime.now(ZoneInfo('Europe/Budapest')).strftime('%Y_%m_%d')}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True
    )

    # 2. Vevőnkénti részletes bontás
    st.divider()
    st.markdown("### 👤 Vevőnkénti részletes bontás (Csomagoláshoz)")
    valtozott = False
    for idx, r in enumerate(rendelesek):
        statusz_ikon = "✅" if r.get("kesz") else "⏳"
        mod_cimke = "🇪🇺 EU 0% ÁFA" if r.get("penznem_mod") == "EU_0_VAT" else "🇭🇺 Magyar Bruttó"
        osszeg_str = (
            f"{r.get('ossz_lei', 0):.2f} LEI ({r.get('ossz_ft', 0):,} Ft)".replace(",", " ")
            if r.get("penznem_mod") == "EU_0_VAT"
            else f"{r.get('ossz_ft', 0):,} Ft".replace(",", " ")
        )
        cim = f"{statusz_ikon} {r.get('vevo', 'Ismeretlen')} — {r.get('ossz_db', 0)} db | {osszeg_str} ({mod_cimke} | {r.get('idopont', '')})"

        with st.expander(cim, expanded=not r.get("kesz", False)):
            if r.get("telefon"):
                st.write(f"📞 **Telefon:** {r['telefon']}")
            if r.get("megjegyzes"):
                st.write(f"📝 **Megjegyzés:** {r['megjegyzes']}")

            t_df = pd.DataFrame([
                {
                    "Növény / Tétel neve": t.get("termeknev", ""),
                    "Darabszám (db)": int(t.get("db", 0)),
                    "Egységár (Ft)": int(t.get("egysegar_ft", 0)),
                    "Összesen (Ft)": int(t.get("osszeg_ft", 0)),
                    "Összesen (LEI)": float(t.get("osszeg_lei", 0.0))
                }
                for t in r.get("tetelek", [])
            ])
            st.dataframe(t_df, use_container_width=True, hide_index=True)

            uj_kesz = st.checkbox(
                "✅ Összekészítve / Kipipálva",
                value=bool(r.get("kesz", False)),
                key=f"rendeles_kesz_{r.get('id', idx)}"
            )
            if uj_kesz != bool(r.get("kesz", False)):
                rendelesek[idx]["kesz"] = uj_kesz
                valtozott = True

    if valtozott:
        _ment_rendelesek(rendelesek, "Rendeles allapot frissitese")
        st.rerun()
