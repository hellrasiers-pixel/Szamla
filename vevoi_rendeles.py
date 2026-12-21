import streamlit as st
import pandas as pd
import io
import uuid
import urllib.parse
from datetime import datetime
from zoneinfo import ZoneInfo
from kategoria_seged import github_adatok, github_json_betoltes, github_json_mentes

KINALAT_FAJL = "aktualis_kinalat.json"
RENDELESEK_FAJL = "bejovo_rendelesek.json"

def kinalat_felho_mentes(tetelek_lista, ron_arfolyam=78.0):
    token, _ = github_adatok()
    if not token:
        st.error("⚠️ Nincs beállítva GitHub token a felhő mentéshez!")
        return False
    adat = {
        "frissitve": datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M"),
        "ron_arfolyam": float(ron_arfolyam),
        "tetelek": tetelek_lista
    }
    return github_json_mentes(KINALAT_FAJL, adat, "Aktualis vevoi kinalat frissitese")

def kinalat_felho_betoltes():
    adat, sha = github_json_betoltes(KINALAT_FAJL)
    if sha:
        st.session_state[f"gh_sha_{KINALAT_FAJL}"] = sha
    return adat or {}

def rendelesek_felho_betoltes():
    adat, sha = github_json_betoltes(RENDELESEK_FAJL)
    if sha:
        st.session_state[f"gh_sha_{RENDELESEK_FAJL}"] = sha
    if isinstance(adat, dict) and "rendelesek" in adat:
        return adat["rendelesek"]
    if isinstance(adat, list):
        return adat
    return []

def rendelesek_felho_mentes(rendelesek_lista):
    token, _ = github_adatok()
    if not token:
        return False
    adat = {
        "frissitve": datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M"),
        "rendelesek": rendelesek_lista
    }
    return github_json_mentes(RENDELESEK_FAJL, adat, "Bejovo vevoi rendelesek frissitese")

def megjelenit_vevoi_oldal():
    st.markdown("""
        <style>
        #MainMenu {visibility: hidden;}
        footer {visibility: hidden;}
        header {visibility: hidden;}
        .block-container {padding-top: 1.2rem; padding-bottom: 2rem; max-width: 780px;}
        </style>
    """, unsafe_allow_html=True)

    nyelv = st.radio(
        "Nyelv / Language:",
        ["🇭🇺 Magyar (Bruttó HUF)", "🇷🇴 / 🇬🇧 EU / Română (0% VAT – LEI & HUF)"],
        horizontal=True
    )
    eu_mod = "EU" in nyelv

    kinalat_adat = kinalat_felho_betoltes()
    tetelek = kinalat_adat.get("tetelek", [])
    frissitve = kinalat_adat.get("frissitve", "")
    ron_arf = float(kinalat_adat.get("ron_arfolyam", 78.0)) or 78.0

    if eu_mod:
        st.title("🌿 Plant & Flower Order Form")
        if frissitve:
            st.caption(f"Last updated: {frissitve} | Prices are net (0% EU VAT) in LEI and HUF.")
    else:
        st.title("🌿 Virág & Növény Rendelőlap")
        if frissitve:
            st.caption(f"Utolsó frissítés: {frissitve} | Az árak bruttó (27% ÁFÁ-s) forint árak.")

    if not tetelek:
        if eu_mod:
            st.info("No active offer list is published right now. Please check back later!")
        else:
            st.info("Jelenleg nincs publikált aktív árlista. Nézz vissza később!")
        return

    with st.container(border=True):
        if eu_mod:
            st.subheader("1. Customer Details")
            vevo_nev = st.text_input("Name / Company Name *:", placeholder="e.g. Flower Shop Oradea")
            vevo_tel = st.text_input("Phone / Viber (optional):", placeholder="+40...")
            vevo_megj = st.text_input("Note / Delivery time (optional):", placeholder="e.g. For tomorrow morning")
        else:
            st.subheader("1. Megrendelő adatai")
            vevo_nev = st.text_input("Név / Cégnév *:", placeholder="pl. Virágbolt Szeged / Kovács Anna")
            vevo_tel = st.text_input("Telefonszám / Viber (opcionális):", placeholder="+36...")
            vevo_megj = st.text_input("Megjegyzés / Átvétel ideje (opcionális):", placeholder="pl. Holnap reggel 7-re kérem")

    st.subheader("2. Select Plants & Quantities" if eu_mod else "2. Válaszd ki a növényeket és a darabszámot")

    kivalasztott_tetelek = []
    ossz_db = 0
    ossz_huf = 0
    ossz_lei = 0.0

    for idx, t in enumerate(tetelek):
        nev = str(t.get("nev", "")).strip()
        kat = str(t.get("kategoria", "")).strip()
        brutto_huf = int(t.get("brutto_huf", 0))
        netto_huf = int(t.get("netto_huf", round(brutto_huf / 1.27)))
        netto_lei = round(netto_huf / ron_arf, 2)

        with st.container(border=True):
            c1, c2 = st.columns([3, 1.3])
            with c1:
                st.markdown(f"**{nev}**")
                if eu_mod:
                    st.caption(f"{kat} | **{netto_lei:.2f} LEI** ({netto_huf:,} Ft) / pc (0% VAT)".replace(",", " "))
                else:
                    st.caption(f"{kat} | **{brutto_huf:,} Ft / db** (bruttó)".replace(",", " "))
            with c2:
                db = st.number_input(
                    "Qty" if eu_mod else "Db",
                    min_value=0,
                    max_value=5000,
                    value=0,
                    step=1,
                    key=f"vevo_qty_{idx}",
                    label_visibility="collapsed"
                )
            if db > 0:
                ossz_db += db
                if eu_mod:
                    sor_huf = db * netto_huf
                    sor_lei = round(db * netto_lei, 2)
                    ossz_huf += sor_huf
                    ossz_lei += sor_lei
                    kivalasztott_tetelek.append({
                        "nev": nev,
                        "db": int(db),
                        "egysegar_huf": netto_huf,
                        "egysegar_lei": netto_lei,
                        "osszes_huf": sor_huf,
                        "osszes_lei": sor_lei
                    })
                else:
                    sor_huf = db * brutto_huf
                    ossz_huf += sor_huf
                    kivalasztott_tetelek.append({
                        "nev": nev,
                        "db": int(db),
                        "egysegar_huf": brutto_huf,
                        "egysegar_lei": 0.0,
                        "osszes_huf": sor_huf,
                        "osszes_lei": 0.0
                    })

    st.divider()
    if eu_mod:
        st.markdown(f"### Total: **{ossz_db} pcs** | **{ossz_lei:.2f} LEI** ({ossz_huf:,} Ft)".replace(",", " "))
        gomb_szoveg = "✅ Submit Order"
    else:
        st.markdown(f"### Összesen: **{ossz_db} db** | **{ossz_huf:,} Ft**".replace(",", " "))
        gomb_szoveg = "✅ Rendelés leadása"

    if st.button(gomb_szoveg, type="primary", use_container_width=True):
        if not vevo_nev.strip():
            st.error("Please enter your Name / Company Name!" if eu_mod else "⚠️ Kérlek add meg a nevedet vagy a cégnevedet!")
        elif ossz_db == 0:
            st.error("Please select at least 1 item!" if eu_mod else "⚠️ Legalább 1 növényből válassz mennyiséget!")
        else:
            with st.spinner("Sending order..." if eu_mod else "Rendelés rögzítése..."):
                meglevo = rendelesek_felho_betoltes()
                most_str = datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M")
                uj_rendeles = {
                    "id": str(uuid.uuid4())[:8],
                    "idopont": most_str,
                    "vevo": vevo_nev.strip(),
                    "telefon": vevo_tel.strip(),
                    "megjegyzes": vevo_megj.strip(),
                    "tipus": "EU (0% VAT)" if eu_mod else "Magyar (Bruttó HUF)",
                    "ossz_db": int(ossz_db),
                    "ossz_huf": int(ossz_huf),
                    "ossz_lei": round(ossz_lei, 2),
                    "osszekeszitve": False,
                    "tetelek": kivalasztott_tetelek
                }
                meglevo.append(uj_rendeles)
                if rendelesek_felho_mentes(meglevo):
                    if eu_mod:
                        st.success(f"🎉 Thank you, {vevo_nev.strip()}! Your order (#{uj_rendeles['id']}) has been recorded.")
                    else:
                        st.success(f"🎉 Köszönjük, {vevo_nev.strip()}! A rendelésedet (#{uj_rendeles['id']}) sikeresen rögzítettük.")

                    viber_sorok = [f"RENDELÉS - {vevo_nev.strip()} ({most_str})"]
                    for kt in kivalasztott_tetelek:
                        viber_sorok.append(f"- {kt['nev']}: {kt['db']} db")
                    if eu_mod:
                        viber_sorok.append(f"Total: {ossz_lei:.2f} LEI ({ossz_huf:,} Ft)".replace(",", " "))
                    else:
                        viber_sorok.append(f"Összesen: {ossz_huf:,} Ft".replace(",", " "))
                    if vevo_megj.strip():
                        viber_sorok.append(f"Megjegyzés: {vevo_megj.strip()}")
                    viber_szoveg = "\n".join(viber_sorok)
                    viber_link = f"viber://forward?text={urllib.parse.quote(viber_szoveg)}"
                    st.link_button(
                        "🟣 Send copy via Viber" if eu_mod else "🟣 Másolat küldése Viberen is",
                        viber_link,
                        use_container_width=True
                    )
                else:
                    st.error("Cloud save error. Please try again!" if eu_mod else "Hiba történt a mentéskor, kérlek próbáld újra!")

def megjelenit_beerkezett_rendelesek():
    st.subheader("🛒 Beérkezett Vevői Rendelések")
    c1, c2 = st.columns([2, 1])
    with c1:
        st.caption("Itt látod a rendelési linken (?rendeles=1) leadott összes vevői igényt.")
    with c2:
        if st.button("🔄 Rendelések frissítése felhőből", use_container_width=True):
            st.rerun()

    rendelesek = rendelesek_felho_betoltes()
    if not rendelesek:
        st.info("Még nem érkezett rendelés a vevői linkről.")
        return

    osszes_vevo = len(rendelesek)
    osszes_noveny = sum(int(r.get("ossz_db", 0)) for r in rendelesek)
    osszes_ertek_huf = sum(int(r.get("ossz_huf", 0)) for r in rendelesek)

    m1, m2, m3 = st.columns(3)
    m1.metric("Beérkezett rendelések", f"{osszes_vevo} db")
    m2.metric("Összes rendelt növény", f"{osszes_noveny:,} db".replace(",", " "))
    m3.metric("Rendelések összértéke", f"{osszes_ertek_huf:,} Ft".replace(",", " "))

    tab_szedo, tab_vevo = st.tabs(["📦 Szedőlista (Fajtánként összesítve)", "👤 Vevőnkénti bontás (Csomagoláshoz)"])

    with tab_szedo:
        szedo_dict = {}
        for r in rendelesek:
            for t in r.get("tetelek", []):
                nev = t.get("nev", "Ismeretlen")
                db = int(t.get("db", 0))
                szedo_dict[nev] = szedo_dict.get(nev, 0) + db

        if szedo_dict:
            df_szedo = pd.DataFrame([
                {"Növény megnevezése": k, "Összes rendelt db": v}
                for k, v in sorted(szedo_dict.items(), key=lambda x: x[0].lower())
            ])
            st.dataframe(df_szedo, use_container_width=True, hide_index=True)

            buf = io.BytesIO()
            with pd.ExcelWriter(buf, engine="openpyxl") as writer:
                df_szedo.to_excel(writer, sheet_name="Szedolista", index=False)
                vevo_sorok = []
                for r in rendelesek:
                    for t in r.get("tetelek", []):
                        vevo_sorok.append({
                            "Időpont": r.get("idopont", ""),
                            "Vevő": r.get("vevo", ""),
                            "Típus": r.get("tipus", ""),
                            "Növény": t.get("nev", ""),
                            "Db": t.get("db", 0),
                            "Összeg (Ft)": t.get("osszes_huf", 0),
                            "Megjegyzés": r.get("megjegyzes", "")
                        })
                if vevo_sorok:
                    pd.DataFrame(vevo_sorok).to_excel(writer, sheet_name="Vevonkenti_bontas", index=False)

            st.download_button(
                "📥 Szedőlista & Vevői bontás letöltése (.xlsx)",
                data=buf.getvalue(),
                file_name=f"vevoi_rendelesek_{datetime.now(ZoneInfo('Europe/Budapest')).strftime('%Y_%m_%d')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True
            )

    with tab_vevo:
        valtozott = False
        for i, r in enumerate(rendelesek):
            kesz = bool(r.get("osszekeszitve", False))
            ikon = "✅" if kesz else "⏳"
            cim = f"{ikon} {r.get('vevo', 'Névtelen')} – {r.get('ossz_db', 0)} db ({r.get('ossz_huf', 0):,} Ft) | {r.get('idopont', '')}".replace(",", " ")
            with st.expander(cim, expanded=not kesz):
                st.write(f"**Típus:** {r.get('tipus', '')} | **Telefon:** {r.get('telefon') or '-'} | **Megjegyzés:** {r.get('megjegyzes') or '-'}")
                if r.get("ossz_lei", 0) > 0:
                    st.write(f"**EU Végösszeg:** {r.get('ossz_lei'):.2f} LEI ({r.get('ossz_huf'):,} Ft)".replace(",", " "))
                df_rt = pd.DataFrame(r.get("tetelek", []))
                if not df_rt.empty:
                    st.dataframe(df_rt, use_container_width=True, hide_index=True)

                uj_kesz = st.checkbox("✅ Összekészítve / Kipipálva", value=kesz, key=f"rend_kesz_{r.get('id', i)}_{i}")
                if uj_kesz != kesz:
                    rendelesek[i]["osszekeszitve"] = uj_kesz
                    valtozott = True

        if valtozott:
            rendelesek_felho_mentes(rendelesek)
            st.toast("✅ Rendelés státusza elmentve a felhőbe!")
            st.rerun()

    st.divider()
    with st.expander("🗑️ Összes beérkezett rendelés törlése (nap végi nullázás)"):
        st.warning("Ez a gomb törli az összes eddig beérkezett rendelést a felhőből!")
        if st.button("🗑️ Tényleg törlöm az összes rendelést", type="primary"):
            rendelesek_felho_mentes([])
            st.toast("🗑️ Összes rendelés törölve!")
            st.rerun()
