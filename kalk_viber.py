import urllib.parse
from datetime import datetime
from zoneinfo import ZoneInfo
import streamlit as st
from kategoria_seged import github_adatok, github_json_betoltes, github_json_mentes


def _kinalat_publikalas(tetelek_lista, eur_arfolyam, ron_arfolyam):
    token, _ = github_adatok()
    if not token:
        st.error("Nincs beállítva GitHub token a felhőmentéshez!")
        return False

    tiszta_tetelek = []
    for t in tetelek_lista:
        nev = (
            t.get("Terméknév")
            or t.get("Termeknev")
            or t.get("termeknev")
            or t.get("Név")
            or t.get("nev")
            or ""
        )
        nev = str(nev).strip()
        if not nev:
            continue

        kat = str(t.get("Kategória") or t.get("Kategoria") or t.get("kategoria") or "Egyéb").strip()
        try:
            eladasi_huf = int(round(float(t.get("Eladási ár (Ft)") or t.get("Eladasi_ar") or t.get("eladasi_ar") or 0)))
        except Exception:
            eladasi_huf = 0

        try:
            netto_huf = int(round(float(t.get("Nettó eladási (Ft)") or (eladasi_huf / 1.27))))
        except Exception:
            netto_huf = int(round(eladasi_huf / 1.27))

        if eladasi_huf <= 0:
            continue

        tiszta_tetelek.append({
            "Terméknév": nev,
            "Kategória": kat,
            "Eladási ár (Ft)": eladasi_huf,
            "Nettó eladási (Ft)": netto_huf
        })

    if not tiszta_tetelek:
        st.warning("Nincs publikálható, árazott tétel a listában.")
        return False

    most_str = datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M")
    adat = {
        "frissitve": most_str,
        "eur_arfolyam": float(eur_arfolyam),
        "ron_arfolyam": float(ron_arfolyam),
        "tetelek": tiszta_tetelek
    }
    return github_json_mentes("aktualis_kinalat.json", adat, f"Aktualis viber kinalat ({most_str})")


def megjelenit_viber_blokk(df_vegleges, nyitasi_ido, eur_arfolyam, ron_arfolyam):
    st.divider()
    st.subheader("📲 Viber Árlista & Vevői Rendelési Link")

    vc1, vc2, vc3 = st.columns([1.2, 1.2, 1.6])
    with vc1:
        nyelv = st.radio(
            "Árlista nyelve és ÁFA mód:",
            ["🇭🇺 Magyar (Bruttó Ft)", "🇪🇺 / 🇷🇴 EU / Román (0% VAT - LEI & Ft)"],
            key="viber_nyelv_radio"
        )
    with vc2:
        kategoria_csoport = st.checkbox("Kategóriánként csoportosítva", value=True, key="viber_kat_csop")
        link_hozzaadasa = st.checkbox("Rendelési link csatolása a végére", value=True, key="viber_link_csat")
    with vc3:
        alap_url = st.text_input(
            "Alkalmazásod publikus címe (egyszer kell megadni):",
            value=st.session_state.get("app_publikus_url", ""),
            placeholder="https://te-appod.streamlit.app",
            key="app_url_input"
        )
        st.session_state["app_publikus_url"] = alap_url.strip().rstrip("/")

    tetelek_lista = df_vegleges.to_dict(orient="records") if df_vegleges is not None and not df_vegleges.empty else []

    if st.button("🌐 Kínálat feltöltése a vevői rendelési linkre", use_container_width=True, type="primary"):
        if _kinalat_publikalas(tetelek_lista, eur_arfolyam, ron_arfolyam):
            st.success("✅ A mai kínálat és árak frissültek a vevői rendelési linken!")

    magyar_e = nyelv.startswith("🇭🇺")
    sorok = []
    if magyar_e:
        sorok.append(f"🌸 FRISS KÍNÁLAT ({datetime.now(ZoneInfo('Europe/Budapest')).strftime('%m.%d.')}) 🌸")
        if nyitasi_ido:
            sorok.append(f"⏰ Nyitás / Átvétel: kb. {nyitasi_ido}-tól")
        sorok.append("Áraink bruttó (27% ÁFÁ-s) forint árak:")
    else:
        sorok.append(f"🌸 FRESH FLOWERS & PLANTS ({datetime.now(ZoneInfo('Europe/Budapest')).strftime('%m.%d.')}) 🌸")
        if nyitasi_ido:
            sorok.append(f"⏰ Available from: ~{nyitasi_ido}")
        sorok.append("0% VAT (EU Intracommunity) prices:")

    sorok.append("")

    feldolgozott = []
    for t in tetelek_lista:
        nev = str(t.get("Terméknév") or t.get("Termeknev") or t.get("termeknev") or "").strip()
        if not nev:
            continue
        kat = str(t.get("Kategória") or t.get("Kategoria") or "Egyéb").strip()
        try:
            brutto_ft = int(round(float(t.get("Eladási ár (Ft)") or 0)))
        except Exception:
            brutto_ft = 0
        if brutto_ft <= 0:
            continue
        netto_ft = int(round(brutto_ft / 1.27))
        lei_ar = round(netto_ft / float(ron_arfolyam), 2) if float(ron_arfolyam) > 0 else 0.0
        feldolgozott.append((kat, nev, brutto_ft, netto_ft, lei_ar))

    if kategoria_csoport:
        aktualis_kat = None
        for kat, nev, brutto_ft, netto_ft, lei_ar in sorted(feldolgozott, key=lambda x: (x[0], x[1])):
            if kat != aktualis_kat:
                if aktualis_kat is not None:
                    sorok.append("")
                sorok.append(f"🌿 {kat.upper()}:")
                aktualis_kat = kat
            if magyar_e:
                sorok.append(f"• {nev} – {brutto_ft:,} Ft".replace(",", " "))
            else:
                sorok.append(f"• {nev} – {lei_ar:.2f} LEI ({netto_ft:,} Ft)".replace(",", " "))
    else:
        for _, nev, brutto_ft, netto_ft, lei_ar in feldolgozott:
            if magyar_e:
                sorok.append(f"• {nev} – {brutto_ft:,} Ft".replace(",", " "))
            else:
                sorok.append(f"• {nev} – {lei_ar:.2f} LEI ({netto_ft:,} Ft)".replace(",", " "))

    if link_hozzaadasa and st.session_state.get("app_publikus_url"):
        rendeles_link = f"{st.session_state['app_publikus_url']}/?rendeles=1"
        sorok.append("")
        if magyar_e:
            sorok.append(f"🛒 Gyors rendelés és előrendelés itt:\n{rendeles_link}")
        else:
            sorok.append(f"🛒 Quick order & pre-order link:\n{rendeles_link}")

    vegso_szoveg = "\n".join(sorok)

    st.markdown("##### 📋 Viber üzenet (a doboz jobb felső sarkában lévő ikonnal másolható):")
    st.code(vegso_szoveg, language=None)

    st.link_button(
        "🟣 Viber megnyitása",
        "viber://chat",
        use_container_width=True
    )
