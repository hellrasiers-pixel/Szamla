import io
from openpyxl import Workbook
from openpyxl.styles import PatternFill, Font

def general_kalkulacio_excel(szerkesztett_df, akt_kat, teljes_szkt):
    wb = Workbook()
    ws = wb.active
    ws.title = "Kalkulacio"
    headers = [
        "Box", "Db/Box", "Terméknév", "Összes db", "Cserép", "Súlyozás",
        "Hossz", "Alapár", "Bruttó ár (Ft)", "Össz. bruttó (Ft)",
        "Szállítás/db", "Bekerülési ár", "Eladási ár (+30%)",
        "Kategória", "Egyedi szállítás", "Össz. szállítás", "Haszon (Ft)",
        "EUR szorzó", "ÁFA szorzó", "Számlaszám"
    ]
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        ws.cell(row=1, column=col_idx).font = Font(bold=True)

    sarga = PatternFill(start_color="FFFF99", end_color="FFFF99", fill_type="solid")
    zold = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
    kek = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")

    n_sor = len(szerkesztett_df)
    sor_osszesen = n_sor + 2
    sor_szkt = n_sor + 3

    for idx, row in szerkesztett_df.iterrows():
        r = idx + 2
        ws[f"A{r}"] = int(row["Egység (Box)"])
        ws[f"B{r}"] = int(row["Db / Egység"])
        ws[f"C{r}"] = str(row["Terméknév"])
        ws[f"D{r}"] = f"=A{r}*B{r}"
        ws[f"E{r}"] = str(row["Cserép"])
        ws[f"F{r}"] = float(row["Súlyozás"])
        ws[f"G{r}"] = float(row["Hossz"])
        ws[f"H{r}"] = float(row["Alapár"])

        eur_sz = float(row["EUR szorzó"])
        afa_sz = float(row["ÁFA szorzó"])
        haszon_sz = float(row["Haszon szorzó"])
        fix_ar = float(row["Fix eladási ár"])

        ws[f"I{r}"] = f"=ROUND(H{r}*{eur_sz}*{afa_sz}, 0)"
        ws[f"J{r}"] = f"=ROUND(I{r}*D{r}, 0)"
        ws[f"K{r}"] = f'=ROUND(IF(LEN(O{r})>0,O{r},IF($O${sor_osszesen}>0,($O${sor_szkt}/$O${sor_osszesen})*F{r},0)), 0)'
        ws[f"L{r}"] = f"=ROUND(I{r}+K{r}, 0)"
        ws[f"M{r}"] = int(round(fix_ar)) if fix_ar > 0 else f"=ROUND(L{r}*{haszon_sz}, 0)"
        ws[f"N{r}"] = str(row["Kategória"])
        ws[f"P{r}"] = f"=ROUND(K{r}*D{r}, 0)"
        ws[f"Q{r}"] = f"=ROUND((M{r}-L{r})*D{r}, 0)"
        ws[f"R{r}"] = eur_sz
        ws[f"S{r}"] = afa_sz
        ws[f"T{r}"] = str(row.get("Számlaszám", "")).strip()


        ws[f"I{r}"].fill = sarga
        ws[f"L{r}"].fill = zold
        ws[f"M{r}"].fill = kek

        for col_l in ["A", "B", "D", "I", "J", "K", "L", "M", "P", "Q"]:
            ws[f"{col_l}{r}"].number_format = "#,##0"

    ws[f"B{sor_osszesen}"] = "Összesen:"
    ws[f"D{sor_osszesen}"] = f"=SUM(D2:D{n_sor+1})"
    ws[f"J{sor_osszesen}"] = f"=SUM(J2:J{n_sor+1})"
    ws[f"O{sor_osszesen}"] = f'=SUMPRODUCT((O2:O{n_sor+1}="")*D2:D{n_sor+1},F2:F{n_sor+1})'
    ws[f"Q{sor_osszesen}"] = f"=SUM(Q2:Q{n_sor+1})"

    ws[f"A{sor_szkt}"] = "SZKT"
    ws[f"D{sor_szkt}"] = int(teljes_szkt)
    ws[f"O{sor_szkt}"] = f"=D{sor_szkt}-SUMPRODUCT(O2:O{n_sor+1},D2:D{n_sor+1})"

    for col_l in ["D", "J", "O", "Q"]:
        ws[f"{col_l}{sor_osszesen}"].number_format = "#,##0"
        ws[f"{col_l}{sor_osszesen}"].font = Font(bold=True)
    ws[f"D{sor_szkt}"].number_format = "#,##0"
    ws[f"D{sor_szkt}"].font = Font(bold=True)

    ws2 = wb.create_sheet(title="Kategoria_Osszesito")
    ws2.append(["Kategória", "Beszerzett_db", "Bekerulesi_ertek_Ft", "Tervezett_haszon_Ft"])
    for c in range(1, 5):
        ws2.cell(row=1, column=c).font = Font(bold=True)
    for idx2, r2 in akt_kat.iterrows():
        rr = idx2 + 2
        ws2[f"A{rr}"] = r2["Kategória"]
        ws2[f"B{rr}"] = int(r2["Beszerzett_db"])
        ws2[f"C{rr}"] = int(r2["Bekerulesi_ertek_Ft"])
        ws2[f"D{rr}"] = int(r2["Tervezett_haszon_Ft"])
        for col_l in ["B", "C", "D"]:
            ws2[f"{col_l}{rr}"].number_format = "#,##0"

    excel_buf = io.BytesIO()
    wb.save(excel_buf)
    return excel_buf.getvalue()
