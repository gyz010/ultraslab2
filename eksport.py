"""Eksport wyników z arkusz.ods do tabele/ (tabele .tex i wykresy .png).

Wszystkie obliczenia i wykresy są w arkusz.ods; ten skrypt tylko je wyciąga:
liczby czyta z komórek (w formacie ustawionym w arkuszu), a wykresy Calc
zapisuje jako PNG. Wymaga LibreOffice - skrypt sam uruchamia się ponownie
Pythonem dołączonym do LibreOffice (moduł uno).
Uruchomienie: python eksport.py
"""

import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ODS = HERE / "arkusz.ods"
OUT = HERE / "tabele"
DPI = 300
FIRST = 5  # pierwszy wiersz danych w arkuszach pionowy/poziomy
ROWS = {"pionowy": 10, "poziomy": 11}


def find_soffice():
    for cand in [shutil.which("soffice"), r"C:\Program Files\LibreOffice\program\soffice.exe",
                 "/Applications/LibreOffice.app/Contents/MacOS/soffice"]:
        if cand and Path(cand).exists():
            return Path(cand)
    raise SystemExit("Nie znaleziono LibreOffice (soffice)")


try:
    import uno
    from com.sun.star.beans import PropertyValue
    from com.sun.star.connection import NoConnectException
except ImportError:  # zwykły Python - uruchom ponownie Pythonem z LibreOffice
    lo_python = find_soffice().with_name("python.exe" if os.name == "nt" else "python")
    sys.exit(subprocess.call([str(lo_python), __file__]))


def pv(name, value):
    p = PropertyValue()
    p.Name, p.Value = name, value
    return p


def open_doc(profile):
    pipe = f"eksport_{os.getpid()}"
    proc = subprocess.Popen([str(find_soffice()), f"-env:UserInstallation={profile.as_uri()}",
                             "--headless", "--invisible", "--norestore", "--nologo", "--nodefault",
                             f"--accept=pipe,name={pipe};urp;"])
    local = uno.getComponentContext()
    resolver = local.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", local)
    for _ in range(240):
        try:
            ctx = resolver.resolve(f"uno:pipe,name={pipe};urp;StarOffice.ComponentContext")
            break
        except NoConnectException:
            time.sleep(0.5)
    else:
        raise SystemExit("LibreOffice nie wystartował")
    desktop = ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
    doc = desktop.loadComponentFromURL(uno.systemPathToFileUrl(str(ODS)), "_blank", 0,
                                       (pv("Hidden", True), pv("ReadOnly", True)))
    doc.calculateAll()
    return proc, ctx, desktop, doc


def check_errors(doc):
    for sh in doc.Sheets:
        cur = sh.createCursor()
        cur.gotoEndOfUsedArea(False)
        end = cur.RangeAddress
        for r in range(end.EndRow + 1):
            for c in range(end.EndColumn + 1):
                if sh.getCellByPosition(c, r).getError():
                    raise SystemExit(f"Błąd formuły w arkuszu {sh.Name}, wiersz {r + 1}, kolumna {c + 1}")


def export_charts(doc, ctx):
    gef = ctx.ServiceManager.createInstanceWithContext("com.sun.star.drawing.GraphicExportFilter", ctx)
    for sh in doc.Sheets:
        names = set(sh.Charts.ElementNames)
        page = sh.DrawPage
        for i in range(page.Count):
            shape = page.getByIndex(i)
            name = getattr(shape, "PersistName", "")
            if name not in names:
                continue
            w, h = (round(v / 2540 * DPI) for v in (shape.Size.Width, shape.Size.Height))
            gef.setSourceDocument(shape)
            data = uno.Any("[]com.sun.star.beans.PropertyValue",
                           (pv("PixelWidth", w), pv("PixelHeight", h)))
            uno.invoke(gef, "filter", ((pv("URL", (OUT / f"wykres_{name}.png").as_uri()),
                                        pv("MediaType", "image/png"), pv("FilterData", data)),))


def cell(sh, addr):
    s = sh.getCellRangeByName(addr).String
    return s.replace("-", "$-$", 1) if s.startswith("-") else s


def rows(sh, cols, n):
    return [" & ".join(cell(sh, f"{c}{FIRST + i}") for c in cols) + " \\\\" for i in range(n)]


def table(spec, header, body):
    return "\n".join([f"\\begin{{tabular}}{{{spec}}}", "\\toprule", *header, "\\midrule", *body,
                      "\\bottomrule", "\\end{tabular}"]) + "\n"


def tank_tables(doc, name):
    sh, n = doc.Sheets.getByName(name), ROWS[name]
    h = table("c cccccc cccc", [
        "& \\multicolumn{6}{c}{Defektoskop analogowy} & \\multicolumn{4}{c}{Defektoskop cyfrowy} \\\\",
        "\\cmidrule(lr){2-7}\\cmidrule(lr){8-11}",
        "$h_\\mathrm{ref}$ & $T$ & $n$ & $z$ & $t$ & $h$ & $h-h_\\mathrm{ref}$ "
        "& $T$ & $t$ & $h$ & $h-h_\\mathrm{ref}$ \\\\",
        "{}[mm] & [$^\\circ$C] & [dz] & [m] & [$\\mu$s] & [mm] & [mm] & [$^\\circ$C] & [$\\mu$s] "
        "& [mm] & [mm] \\\\",
    ], rows(sh, ["A", "C", "D", "E", "F", "H", "I", "S", "T", "V", "W"], n))
    v = table("cc cccc cccc", [
        "& & \\multicolumn{4}{c}{Defektoskop analogowy} & \\multicolumn{4}{c}{Defektoskop cyfrowy} \\\\",
        "\\cmidrule(lr){3-6}\\cmidrule(lr){7-10}",
        "$h_\\mathrm{ref}$ & $V_\\mathrm{ref}$ & $\\Delta h_m$ & $V$ & $\\delta V$ & $\\delta V_m$ "
        "& $\\Delta h_m$ & $V$ & $\\delta V$ & $\\delta V_m$ \\\\",
        "{}[mm] & [ml] & [mm] & [ml] & [\\%] & [\\%] & [mm] & [ml] & [\\%] & [\\%] \\\\",
    ], rows(sh, ["A", "B", "M", "O", "P", "R", "AA", "AC", "AD", "AF"], n))
    (OUT / f"{name}_h.tex").write_text(h, encoding="utf-8")
    (OUT / f"{name}_V.tex").write_text(v, encoding="utf-8")


def summary_table(doc):
    sh = doc.Sheets.getByName("podsumowanie")
    body = [" & ".join(cell(sh, f"{c}{r}") for c in "ABCDEFG") + " \\\\" for r in range(4, 8)]
    t = table("ll ccccc", [
        "Zbiornik & Defektoskop & śr. $h-h_\\mathrm{ref}$ & maks. $|h-h_\\mathrm{ref}|$ "
        "& śr. $|\\delta V|$ & \\multicolumn{2}{c}{$\\delta V_m$} \\\\",
        "\\cmidrule(lr){6-7}",
        " & & [mm] & [mm] & [\\%] & min [\\%] & maks [\\%] \\\\",
    ], body)
    (OUT / "podsumowanie.tex").write_text(t, encoding="utf-8")


def aic_table(doc):
    sh = doc.Sheets.getByName("AIC")
    found, r = {}, 4  # wiersze wyników ciągiem od 4. do pierwszego pustego
    while sh.getCellRangeByName(f"A{r}").String in ROWS:
        found.setdefault(sh.getCellRangeByName(f"A{r}").String, []).append(r)
        r += 1
    left, right = found["pionowy"], found["poziomy"]
    body = []
    for i in range(max(len(left), len(right))):
        part = []
        for rs in (left, right):
            part.append(" & ".join(cell(sh, f"{c}{rs[i]}") for c in "BCDEG") if i < len(rs)
                        else " & & & &")
        body.append(" & ".join(part) + " \\\\")
    t = table("ccccc ccccc", [
        "\\multicolumn{5}{c}{Zbiornik pionowy} & \\multicolumn{5}{c}{Zbiornik poziomy} \\\\",
        "\\cmidrule(lr){1-5}\\cmidrule(lr){6-10}",
        ("$h_\\mathrm{ref}$ & $t_\\mathrm{cz}$ & $t_\\mathrm{AIC}$ & $\\Delta t$ & $\\Delta h$ & " * 2)[:-3]
        + " \\\\",
        "{}" + ("[mm] & [$\\mu$s] & [$\\mu$s] & [$\\mu$s] & [mm] & " * 2)[:-3] + " \\\\",
    ], body)
    (OUT / "aic.tex").write_text(t, encoding="utf-8")


def main():
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        proc, ctx, desktop, doc = open_doc(Path(tmp) / "profile")
        try:
            check_errors(doc)
            for name in ROWS:
                tank_tables(doc, name)
            summary_table(doc)
            aic_table(doc)
            export_charts(doc, ctx)
        finally:
            doc.close(True)
            try:
                desktop.terminate()
            except Exception:
                pass
            proc.wait(timeout=60)
    print("Zapisano:", ", ".join(sorted(p.name for p in OUT.iterdir())))


if __name__ == "__main__":
    main()
