import re
import streamlit as st
from datetime import datetime
from zoneinfo import ZoneInfo
from kalk_ai import kerekitett_nyitasi_ido

def megjelenit_viber_blokk(szerkesztett_df):
    st.divider()
    st.subheader("📲 Viber Árlista Küldése a Csoportba")

    nyelv = st.radio(
        "Üzenet nyelve / Message language:",
        ["🇭🇺 Magyar", "🇬🇧 English"],
        horizontal=True,
        key="viber_nyelv"
    )
    angol_e = (nyelv == "🇬🇧 English")

    vc1, vc2 = st.columns(2)
    with vc1:
        mutat_db = st.checkbox(
            "Darabszámok (készlet) megjelenítése" if not angol_e else "Show stock quantities (pcs)",
            value=True
        )
    with vc2:
        nyitasi_uzenet_kell = st.checkbox(
            "Nyitási üzenet hozzáadása (+2,5 óra)" if not angol_e else "Add opening hours message (+2.5 hrs)",
            value=False
        )

    penznem_mod = "Csak Ft (HUF)"
    netto_eu_e = False
    if angol_e:
        ac1, ac2 = st.columns([2, 1])
        with ac1:
            penznem_mod = st.radio(
                "Ár megjelenítése / Currency display:",
                ["Csak LEI (RON)", "LEI + HUF együtt", "Csak HUF"],
                horizontal=True,
                key="viber_penznem"
            )
        with ac2:
            netto_eu_e = st.checkbox(
                "0% ÁFA / Nettó ár (EU vevő)",
                value=True,
                key="viber_netto_eu"
            )

    nyitasi_szoveg = ""
    if nyitasi_uzenet_kell:
        ido = kerekitett_nyitasi_ido()
        alap_nyitas = (
            f"🕒 Hi everyone! Today we are open from {ido}!"
            if angol_e else
            f"🕒 Sziasztok! Ma {ido}-tól leszünk nyitva!"
        )
        nyitasi_szoveg = st.text_input(
            "Nyitási üzenet szövege:" if not angol_e else "Opening message text:",
            value=alap_nyitas
        )

    nbsp = "\u00A0"
    sorok = []
    if nyitasi_uzenet_kell and nyitasi_szoveg.strip():
        sorok.extend([nyitasi_szoveg.strip(), ""])

    datum_szep = datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d.")
    if angol_e:
        afa_jelzes = " - 0% VAT" if netto_eu_e else ""
        fejlec = f"🌸 *Our current selection ({datum_szep}{afa_jelzes}):*"
    else:
        fejlec = f"🌸 *Aktuális kínálatunk ({datum_szep}):*"
    sorok.extend([fejlec, ""])

    db_egyseg = "pcs" if angol_e else "db"
    ron_arf = float(st.session_state.get("ron_arfolyam_input", 76.0))

    tiszta_tetelek = []
    for _, row in szerkesztett_df.iterrows():
        nev = str(row["Terméknév"]).strip()
        nev = re.sub(r"06[,\.]?0[1-4](?:[,\.\s]?\d{2,6})*[\s\-:;/,]*", "", nev).strip(" -:/;,")
        tiszta_tetelek.append((nev, int(row["Összes db"]), int(row["Eladási ár (Ft)"])))

    tiszta_tetelek.sort(key=lambda x: x[0].lower())

    for nev, db, ar_brutto_ft in tiszta_tetelek:
        # Ha EU-s 0% ÁFA mód aktív, visszaszámoljuk nettóra (/ 1.27)
        ar_ft = round(ar_brutto_ft / 1.27) if (angol_e and netto_eu_e) else ar_brutto_ft
        ar_ft_str = f"{ar_ft:,}".replace(",", nbsp)
        ar_lei = ar_ft / ron_arf if ron_arf > 0 else 0
        ar_lei_str = f"{ar_lei:,.2f}".replace(",", nbsp)

        if not angol_e or penznem_mod == "Csak HUF":
            egyseg = "HUF/pc" if angol_e else "Ft/db"
            ar_kijelzes = f"{ar_ft_str}{nbsp}{egyseg}"
        elif penznem_mod == "Csak LEI (RON)":
            ar_kijelzes = f"{ar_lei_str}{nbsp}LEI/pc"
        else:
            ar_kijelzes = f"{ar_lei_str}{nbsp}LEI/pc ({ar_ft_str}{nbsp}HUF)"

        sorok.append(f"🌿 *{nev}* ({db}{nbsp}{db_egyseg})" if mutat_db else f"🌿 *{nev}*")
        sorok.extend([f"   🏷️ *{ar_kijelzes}*", ""])

    viber_szoveg = "\n".join(sorok).strip()
    with st.expander("✏️ Árlista szövegének módosítása küldés előtt"):
        viber_szoveg = st.text_area("Szerkeszthető szöveg:", value=viber_szoveg, height=220)

    st.caption("👇 Koppints a doboz jobb felső sarkában a **Másolás (két kis lap) ikonra**, majd nyomj a lila gombra!")
    st.code(viber_szoveg, language=None)
    st.link_button("🟣 Megnyitás Viberben (Csoport kiválasztása)", url="viber://forward?text=%20", use_container_width=True)
