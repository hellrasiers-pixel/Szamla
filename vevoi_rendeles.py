import streamlit as st
import pandas as pd
import io
from datetime import datetime
from zoneinfo import ZoneInfo
from kategoria_seged import github_adatok, github_json_betoltes, github_json_mentes

def _aktualis_ido_str():
    return datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M")

def megjelenit_vevoi_oldal():
    st.markdown("## 🌸 Napi Virágkínálat & Rendelés / Daily Flower Offer & Order")

    nyelv = st.radio(
        "Válassz nyelvet és pénznemet / Select language & currency:",
        ["🇭🇺 Magyar (Bruttó HUF)", "🇪🇺 / 🇷🇴 EU / Román (0% VAT - LEI & HUF)"],
        horizontal=True,
        key="vevo_nyelv_valaszto"
    )
    eu_mod = ("EU" in nyelv)

    adat, _ = github_json_betoltes("aktualis_kinalat.json")
    tetelek = adat.get("tetelek", []) if isinstance(adat, dict) else []
    ron_arfolyam = float(adat.get("ron_arfolyam", 78.0)) if isinstance(adat, dict) else 78.0
    frissitve = adat.get("frissitve", "") if isinstance(adat, dict) else ""

    if frissitve:
        st.caption(f"🕒 Kínálat frissítve / Offer updated: **{frissitve}**")

    if not tetelek:
        st.info(
            "Jelenleg nincs feltöltött napi kínálat. Az alábbiakban egyedi előrendelést tudsz leadni! / "
            "No daily list uploaded right now. You can submit a custom pre-order below!"
        )

    c1, c2 = st.columns(2)
    with c1:
        vevo_nev = st.text_input(
            "Név / Cégnév (Kötelező) * / Name / Company (Required) *:",
            placeholder="pl. Virágbolt Szeged / Kovács Anna",
            key="vevo_nev_input"
        )
    with c2:
        vevo_megjegyzes = st.text_input(
            "Telefonszám / Megjegyzés / Phone / Note:",
            placeholder="pl. Holnap reggel 7-re kérem / +36...",
            key="vevo_megj_input"
        )

    st.divider()

    kereses = st.text_input(
        "🔍 Keresés a kínálatban / Search products:",
        placeholder="Írd be a növény nevét... / Type plant name...",
        key="vevo_kereso_input"
    ).strip().lower()

    kivalasztott_tetelek = []
    if tetelek:
        st.markdown("### 📋 Elérhető tételek / Available items")
        for idx, t in enumerate(tetelek):
            nev = str(t.get("nev") or t.get("Terméknév") or "Növény").strip()
            if kereses and kereses not in nev.lower():
                continue

            brutto_huf = int(round(float(t.get("eladasi_huf") or t.get("Eladási ár (Ft)") or 0)))
            netto_huf = int(round(brutto_huf / 1.27))
            netto_ron = round(netto_huf / ron_arfolyam, 2) if ron_arfolyam > 0 else 0.0

            if eu_mod:
                ar_szoveg = f"**{netto_ron:.2f} LEI** ({netto_huf:,} Ft) *0% VAT*".replace(",", " ")
                egyseg_ar_szam = netto_huf
            else:
                ar_szoveg = f"**{brutto_huf:,} Ft** *(bruttó)*".replace(",", " ")
                egyseg_ar_szam = brutto_huf

            col_nev, col_ar, col_db = st.columns([3, 2, 1.5])
            with col_nev:
                st.markdown(f"**{nev}**")
            with col_ar:
                st.markdown(ar_szoveg)
            with col_db:
                db = st.number_input(
                    "Db / Qty",
                    min_value=0,
                    max_value=5000,
                    value=0,
                    step=1,
                    key=f"vevo_db_{idx}",
                    label_visibility="collapsed"
                )
            if db > 0:
                kivalasztott_tetelek.append({
                    "nev": nev,
                    "db": int(db),
                    "egysegar_huf": int(egyseg_ar_szam),
                    "egysegar_ron": float(netto_ron),
                    "osszeg_huf": int(db * egyseg_ar_szam),
                    "egyedi": False
                })

    st.divider()
    with st.expander("➕ Egyéb / Nem listás növény hozzáadása (Előrendelés) / Add custom item"):
        if "vevo_egyedi_lista" not in st.session_state:
            st.session_state["vevo_egyedi_lista"] = []

        ec1, ec2, ec3 = st.columns([3, 1.5, 1.5])
        with ec1:
            uj_egyedi_nev = st.text_input("Növény megnevezése / Plant name:", key="uj_egyedi_nev")
        with ec2:
            uj_egyedi_db = st.number_input("Darabszám / Qty:", min_value=1, value=10, step=1, key="uj_egyedi_db")
        with ec3:
            st.write("")
            st.write("")
            if st.button("➕ Hozzáad / Add", use_container_width=True):
                if uj_egyedi_nev.strip():
                    st.session_state["vevo_egyedi_lista"].append({
                        "nev": f"[Egyedi] {uj_egyedi_nev.strip()}",
                        "db": int(uj_egyedi_db),
                        "egysegar_huf": 0,
                        "egysegar_ron": 0.0,
                        "osszeg_huf": 0,
                        "egyedi": True
                    })
                    st.rerun()

        if st.session_state["vevo_egyedi_lista"]:
            for i, e_item in enumerate(st.session_state["vevo_egyedi_lista"]):
                st.write(f"• **{e_item['nev']}** — {e_item['db']} db")
            if st.button("🗑️ Egyedi tételek törlése / Clear custom items"):
                st.session_state["vevo_egyedi_lista"] = []
                st.rerun()

    osszes_kivalasztott = kivalasztott_tetelek + st.session_state.get("vevo_egyedi_lista", [])

    st.divider()
    if osszes_kivalasztott:
        ossz_db = sum(x["db"] for x in osszes_kivalasztott)
        ossz_huf = sum(x["osszeg_huf"] for x in osszes_kivalasztott)
        ossz_ron = round(ossz_huf / ron_arfolyam, 2) if ron_arfolyam > 0 else 0.0

        st.subheader("🛒 Rendelés összesítő / Order summary")
        ossz_df = pd.DataFrame([
            {
                "Növény / Plant": x["nev"],
                "Darab / Qty": x["db"],
                "Egységár": f"{x['egysegar_ron']:.2f} LEI" if eu_mod else f"{x['egysegar_huf']:,} Ft".replace(",", " "),
                "Összesen": f"{round(x['osszeg_huf'] / ron_arfolyam, 2):.2f} LEI" if eu_mod else f"{x['osszeg_huf']:,} Ft".replace(",", " ")
            }
            for x in osszes_kivalasztott
        ])
        st.dataframe(ossz_df, use_container_width=True, hide_index=True)

        if eu_mod:
            st.success(f"**Összesen / Total:** {ossz_db} db | **{ossz_ron:.2f} LEI** ({ossz_huf:,} Ft, 0% VAT)".replace(",", " "))
        else:
            st.success(f"**Összesen:** {ossz_db} db | **{ossz_huf:,} Ft** (bruttó)".replace(",", " "))

    if st.button("✅ Rendelés elküldése / Submit Order", type="primary", use_container_width=True):
        if not vevo_nev.strip():
            st.error("⚠️ Kérlek add meg a neved vagy a céged nevét! / Please enter your name or company!")
        elif not osszes_kivalasztott:
            st.error("⚠️ Nem választottál ki egyetlen tételt sem! / Please select at least one item!")
        else:
            meglevo_adat, sha = github_json_betoltes("bejovo_rendelesek.json")
            if sha:
                st.session_state["gh_sha_bejovo_rendelesek.json"] = sha
            rendelesek = meglevo_adat.get("rendelesek", []) if isinstance(meglevo_adat, dict) else []

            uj_rendeles = {
                "id": f"ORD-{int(datetime.now().timestamp())}",
                "idopont": _aktualis_ido_str(),
                "vevo": vevo_nev.strip(),
                "megjegyzes": vevo_megjegyzes.strip(),
                "penznem": "EUR/LEI (0% VAT)" if eu_mod else "HUF (Bruttó)",
                "tetelek": osszes_kivalasztott,
                "osszes_db": sum(x["db"] for x in osszes_kivalasztott),
                "osszes_huf": sum(x["osszeg_huf"] for x in osszes_kivalasztott),
                "kesz": False
            }
            rendelesek.append(uj_rendeles)
            siker = github_json_mentes(
                "bejovo_rendelesek.json",
                {"rendelesek": rendelesek},
                f"Uj vevoi rendeles: {vevo_nev.strip()}"
            )
            if siker:
                st.session_state["vevo_egyedi_lista"] = []
                st.balloons()
                st.success(
                    f"🎉 Köszönjük, **{vevo_nev.strip()}**! A rendelésedet sikeresen rögzítettük. / "
                    f"Thank you! Your order has been submitted."
                )
            else:
                st.error("❌ Hiba történt a mentés közben. Kérlek próbáld újra!")


def megjelenit_beerkezett_rendelesek():
    st.subheader("🛒 Beérkezett Vevői Rendelések & Előrendelések")

    c1, c2 = st.columns([1, 1])
    with c1:
        if st.button("🔄 Rendelések frissítése felhőből", use_container_width=True):
            st.session_state.pop("gh_sha_bejovo_rendelesek.json", None)
            st.rerun()
    with c2:
        if st.button("🗑️ Összes beérkezett rendelés törlése (Nap vége)", use_container_width=True):
            github_json_mentes("bejovo_rendelesek.json", {"rendelesek": []}, "Rendelesek torlese")
            st.toast("🗑️ Rendelések törölve!")
            st.rerun()

    adat, sha = github_json_betoltes("bejovo_rendelesek.json")
    if sha:
        st.session_state["gh_sha_bejovo_rendelesek.json"] = sha
    rendelesek = adat.get("rendelesek", []) if isinstance(adat, dict) else []

    if not rendelesek:
        st.info("📭 Jelenleg nincs beérkezett vevői rendelés a felhőben.")
        return

    # 1. SZEDŐLISTA (Fajtánként összesítve)
    st.markdown("### 📦 1. Összesítés fajtánként (Szedőlista)")
    szedo_map = {}
    for r in rendelesek:
        for t in r.get("tetelek", []):
            nev = str(t.get("nev", "Ismeretlen")).strip()
            db = int(t.get("db", 0))
            osszeg = int(t.get("osszeg_huf", 0))
            if nev not in szedo_map:
                szedo_map[nev] = {"Növény neve": nev, "Összes kért db": 0, "Összérték (Ft)": 0, "Megrendelők": []}
            szedo_map[nev]["Összes kért db"] += db
            szedo_map[nev]["Összérték (Ft)"] += osszeg
            szedo_map[nev]["Megrendelők"].append(f"{r.get('vevo', '')} ({db} db)")

    szedo_lista = []
    for k in sorted(szedo_map.keys(), key=lambda x: x.lower()):
        item = szedo_map[k]
        szedo_lista.append({
            "Növény neve": item["Növény neve"],
            "Összes kért db": item["Összes kért db"],
            "Összérték (Ft)": f"{item['Összérték (Ft)']:,}".replace(",", " "),
            "Kik kérték": ", ".join(item["Megrendelők"])
        })
    szedo_df = pd.DataFrame(szedo_lista)
    st.dataframe(szedo_df, use_container_width=True, hide_index=True)

    # Excel export a rendelésekhez
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        szedo_df.to_excel(writer, sheet_name="Szedolista", index=False)
        reszletes_sorok = []
        for r in rendelesek:
            for t in r.get("tetelek", []):
                reszletes_sorok.append({
                    "Időpont": r.get("idopont", ""),
                    "Vevő": r.get("vevo", ""),
                    "Megjegyzés": r.get("megjegyzes", ""),
                    "Növény neve": t.get("nev", ""),
                    "Darab": int(t.get("db", 0)),
                    "Egységár (Ft)": int(t.get("egysegar_huf", 0)),
                    "Összeg (Ft)": int(t.get("osszeg_huf", 0)),
                    "Összekészítve": "Igen" if r.get("kesz") else "Nem"
                })
        pd.DataFrame(reszletes_sorok).to_excel(writer, sheet_name="Vevonkenti_reszletes", index=False)

    st.download_button(
        "📥 Összes rendelés letöltése Excelben (.xlsx)",
        data=buf.getvalue(),
        file_name=f"vevoi_rendelesek_{datetime.now(ZoneInfo('Europe/Budapest')).strftime('%Y_%m_%d')}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True
    )

    # 2. VEVŐNKÉNTI BONTÁS (Csomagolólista)
    st.divider()
    st.markdown("### 👤 2. Vevőnkénti részletes bontás (Csomagoláshoz)")
    valtozott = False
    for idx, r in enumerate(rendelesek):
        statusz_ikon = "✅" if r.get("kesz") else "⏳"
        cim = (
            f"{statusz_ikon} {r.get('vevo', 'Ismeretlen')} — "
            f"{r.get('osszes_db', 0)} db | {int(r.get('osszes_huf', 0)):,} Ft ({r.get('idopont', '')})"
        ).replace(",", " ")

        with st.expander(cim, expanded=not r.get("kesz", False)):
            if r.get("megjegyzes"):
                st.info(f"💬 **Megjegyzés:** {r.get('megjegyzes')}")
            st.caption(f"Pénznem / Mód: {r.get('penznem', 'HUF')}")

            t_df = pd.DataFrame([
                {
                    "Növény neve": t.get("nev", ""),
                    "Darab": int(t.get("db", 0)),
                    "Egységár (Ft)": f"{int(t.get('egysegar_huf', 0)):,}".replace(",", " "),
                    "Összeg (Ft)": f"{int(t.get('osszeg_huf', 0)):,}".replace(",", " ")
                }
                for t in r.get("tetelek", [])
            ])
            st.dataframe(t_df, use_container_width=True, hide_index=True)

            uj_kesz = st.checkbox(
                "✅ Összekészítve / Kipipálva",
                value=bool(r.get("kesz", False)),
                key=f"rend_kesz_{r.get('id', idx)}_{idx}"
            )
            if uj_kesz != bool(r.get("kesz", False)):
                rendelesek[idx]["kesz"] = uj_kesz
                valtozott = True

    if valtozott:
        github_json_mentes("bejovo_rendelesek.json", {"rendelesek": rendelesek}, "Rendeles statusz frissitve")
        st.rerun()
