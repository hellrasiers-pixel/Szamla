import urllib.parse
import streamlit as st
from datetime import datetime
from zoneinfo import ZoneInfo
from kategoria_seged import github_adatok, github_json_mentes
from kalk_ai import kerekitett_nyitasi_ido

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

def _ertek_keres(sor, kulcs_szavak):
    for k in sor.index:
        kl = str(k).lower()
        if any(s in kl for s in kulcs_szavak):
            v = sor[k]
            if v is not None and str(v).strip() not in ("", "nan", "None"):
                return v
    return None

def megjelenit_viber_blokk(szerkesztett_df, nyitasi_ido=None, eur_arfolyam=None, ron_arfolyam=None):
    st.divider()
    st.subheader("📲 Viber Árlista & Vevői Rendelési Link Kiküldése")

    if nyitasi_ido is None:
        nyitasi_ido = st.session_state.get("nyitasi_ido") or kerekitett_nyitasi_ido()
    if eur_arfolyam is None:
        eur_arfolyam = float(st.session_state.get("eur_arfolyam", 390.0))
    if ron_arfolyam is None:
        ron_arfolyam = float(st.session_state.get("ron_arfolyam", 78.0))

    vc1, vc2, vc3 = st.columns([2, 2, 2])
    with vc1:
        nyelv_mod = st.radio(
            "Viber üzenet nyelve / módja:",
            ["🇭🇺 Magyar (Bruttó HUF)", "🇪🇺 / 🇷🇴 EU / Román (0% VAT – LEI & HUF)"],
            key="viber_nyelv_mod"
        )
    with vc2:
        alap_url = st.text_input(
            "Alkalmazás webcíme (rendelési linkhez):",
            value=st.session_state.get("app_publikus_url", ""),
            placeholder="https://te-appod.streamlit.app",
            key="viber_app_url_input"
        )
        st.session_state["app_publikus_url"] = alap_url.strip()
    with vc3:
        ido_input = st.text_input("Nyitás / Átvétel időpontja:", value=str(nyitasi_ido), key="viber_nyitas_input")

    tiszta_url = st.session_state.get("app_publikus_url", "").rstrip("/")
    rendeles_link = f"{tiszta_url}/?rendeles=1" if tiszta_url else ""

    kinalat_lista = []
    sorok_szoveg = []

    for _, row in szerkesztett_df.iterrows():
        nev_raw = _ertek_keres(row, ["terméknév", "termeknev", "megnevezés", "megnevezes", "név", "nev"])
        nev = str(nev_raw).strip() if nev_raw is not None else ""
        if not nev or nev.lower() == "nan":
            continue

        ar_raw = _ertek_keres(row, ["eladási ár", "eladasi ar", "eladási", "eladasi", "bruttó eladási", "ár", "ar"])
        fix_raw = _ertek_keres(row, ["fix eladási", "fix ar", "fix ár"])
        fix_ar = _szam_tisztit(fix_raw)
        brutto_huf = int(round(fix_ar if fix_ar > 0 else _szam_tisztit(ar_raw)))

        kat_raw = _ertek_keres(row, ["kategória", "kategoria"])
        kat = str(kat_raw).strip() if kat_raw is not None and str(kat_raw).strip() != "nan" else "Egyéb"

        netto_huf = int(round(brutto_huf / 1.27)) if brutto_huf > 0 else 0
        netto_ron = round(netto_huf / ron_arfolyam, 2) if ron_arfolyam > 0 else 0.0

        kinalat_lista.append({
            "termeknev": nev,
            "kategoria": kat,
            "brutto_huf": brutto_huf,
            "netto_huf": netto_huf,
            "netto_ron": netto_ron
        })

        if "Magyar" in nyelv_mod:
            sorok_szoveg.append(f"• {nev} – {brutto_huf:,} Ft".replace(",", " "))
        else:
            sorok_szoveg.append(f"• {nev} – {netto_ron:.2f} LEI ({netto_huf:,} Ft) [0% VAT]".replace(",", " "))

    if "Magyar" in nyelv_mod:
        fejlec = f"🌸 Friss kínálatunk (Nyitás / Átvétel: {ido_input}):\n\n"
        lablec = f"\n\n🛒 Online rendelés / előrendelés itt:\n{rendeles_link}" if rendeles_link else ""
    else:
        fejlec = f"🌸 Fresh arrivals (Opening / Pickup: {ido_input}) – 0% EU VAT:\n\n"
        lablec = f"\n\n🛒 Order / Pre-order online here:\n{rendeles_link}" if rendeles_link else ""

    teljes_uzenet = fejlec + "\n".join(sorok_szoveg) + lablec

    if st.button("🌐 Kínálat feltöltése a vevői rendelési linkre", type="primary", use_container_width=True):
        token, _ = github_adatok()
        if not token:
            st.error("❌ Nincs beállítva GitHub token a Secrets-ben!")
        else:
            adat = {
                "frissitve": datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d. %H:%M"),
                "nyitas": ido_input,
                "ron_arfolyam": ron_arfolyam,
                "tetelek": kinalat_lista
            }
            if github_json_mentes("aktualis_kinalat.json", adat, "Aktualis vevoi kinalat frissitese"):
                st.success(f"✅ Sikeresen publikálva ({len(kinalat_lista)} tétel) a vevői rendelési oldalra!")

    st.caption("📋 Koppints a szövegdoboz jobb felső sarkában lévő másolás ikonra, majd nyisd meg a Vibert:")
    st.code(teljes_uzenet, language=None)

    # Pontosan ugyanaz a Viber indító gomb, ami a vevői oldalon is bevált
    rovid_indito = urllib.parse.quote("🌸 Friss virág kínálat")
    st.link_button("🟣 Viber megnyitása", f"viber://forward?text={rovid_indito}", use_container_width=True)
