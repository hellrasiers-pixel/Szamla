import streamlit as st
from datetime import datetime
from zoneinfo import ZoneInfo
from kalk_ai import kerekitett_nyitasi_ido

def megjelenit_viber_blokk(szerkesztett_df):
    st.divider()
    st.subheader("📲 Viber Árlista Küldése a Csoportba")

    vc1, vc2 = st.columns(2)
    with vc1:
        mutat_db = st.checkbox("Darabszámok (készlet) megjelenítése", value=True)
    with vc2:
        nyitasi_uzenet_kell = st.checkbox("Nyitási üzenet hozzáadása (+2,5 óra)", value=False)

    nyitasi_szoveg = ""
    if nyitasi_uzenet_kell:
        nyitasi_szoveg = st.text_input(
            "Nyitási üzenet szövege:",
            value=f"🕒 Sziasztok! Ma {kerekitett_nyitasi_ido()}-tól leszünk nyitva!"
        )

    nbsp = "\u00A0"
    sorok = []
    if nyitasi_uzenet_kell and nyitasi_szoveg.strip():
        sorok.extend([nyitasi_szoveg.strip(), ""])

    datum_szep = datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y.%m.%d.")
    sorok.extend([f"🌸 *Aktuális kínálatunk ({datum_szep}):*", ""])

    for _, row in szerkesztett_df.iterrows():
        nev = str(row["Terméknév"]).strip()
        db = int(row["Összes db"])
        ar_str = f"{int(row['Eladási ár (Ft)']):,}".replace(",", nbsp)
        sorok.append(f"🌿 *{nev}* ({db}{nbsp}db)" if mutat_db else f"🌿 *{nev}*")
        sorok.extend([f"   🏷️ *{ar_str}{nbsp}Ft/db*", ""])

    viber_szoveg = "\n".join(sorok).strip()
    with st.expander("✏️ Árlista szövegének módosítása küldés előtt"):
        viber_szoveg = st.text_area("Szerkeszthető szöveg:", value=viber_szoveg, height=220)

    st.caption("👇 Koppints a doboz jobb felső sarkában a **Másolás (két kis lap) ikonra**, majd nyomj a lila gombra!")
    st.code(viber_szoveg, language=None)
    st.link_button("🟣 Megnyitás Viberben (Csoport kiválasztása)", url="viber://forward?text=%20", use_container_width=True)
