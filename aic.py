import csv
from itertools import zip_longest
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
OUT = HERE / "tabele"
C_WODA = 1490.0
BRAMKA_US = 10.0
STREFA_MARTWA_US = 8.0
OKNO1_US = 25.0
OKNO2_US = 4.0
MARCZAK = [1402.385, 5.038813, -0.05799136, 0.0003287156, -1.398845e-6, 2.78786e-9]


def wczytaj(path):
    lines = path.read_text(encoding="latin-1").splitlines()
    kreski = [i for i, l in enumerate(lines) if l.startswith("---")]
    naglowek = dict(l.split(":", 1) for l in lines[kreski[0] + 1 : kreski[1]])
    fs = float(naglowek["Sampling "].split()[0]) * 1e6
    kody = np.array([int(l) for l in lines[kreski[1] + 1 :] if l.strip()])
    u = kody[:-1] / 255 - 0.5
    return u, fs


def aic(x):
    n = len(x)
    k = np.arange(2, n - 1)
    s1, s2 = np.cumsum(x), np.cumsum(x * x)
    var1 = s2[k - 1] / k - (s1[k - 1] / k) ** 2
    var2 = (s2[-1] - s2[k - 1]) / (n - k) - ((s1[-1] - s1[k - 1]) / (n - k)) ** 2
    return k, k * np.log(var1 + 1e-12) + (n - k - 1) * np.log(var2 + 1e-12)


def poczatek_echa(u, fs, h_mm):
    us = fs * 1e-6
    t_exp = 2 * h_mm * 1e-3 / C_WODA * 1e6
    a = int(max(STREFA_MARTWA_US, t_exp - BRAMKA_US) * us)
    b = int(min(len(u), (t_exp + BRAMKA_US) * us))
    x = u - np.median(u)
    i_max = a + np.argmax(np.abs(x[a:b]))
    w1 = int(max(a, i_max - OKNO1_US * us))
    k, a1 = aic(x[w1 : i_max + 1])
    i1 = w1 + k[np.argmin(a1)]
    w2 = int(i1 - OKNO2_US * us)
    k2, a2 = aic(x[w2 : int(i1 + OKNO2_US * us)])
    return w2 + k2[np.argmin(a2)], (w1, k, a1)


def liczba(wartosc):
    return f"{wartosc:.2f}".replace(".", ",").replace("-", "$-$")


def zapisz_tabele(wiersze):
    naglowek = r"$h_\mathrm{ref}$ & $t_\mathrm{cz}$ & $t_\mathrm{AIC}$ & $\Delta t$ & $\Delta h$"
    jednostki = r"[mm] & [$\mu$s] & [$\mu$s] & [$\mu$s] & [mm]"
    linie = [
        r"\begin{tabular}{ccccc ccccc}",
        r"\toprule",
        r"\multicolumn{5}{c}{Zbiornik pionowy} & \multicolumn{5}{c}{Zbiornik poziomy} \\",
        r"\cmidrule(lr){1-5}\cmidrule(lr){6-10}",
        " & ".join([naglowek] * 2) + r" \\",
        "{}" + " & ".join([jednostki] * 2) + r" \\",
        r"\midrule",
    ]
    for lewy, prawy in zip_longest(wiersze["pionowy"], wiersze["poziomy"], fillvalue=" & & & &"):
        linie.append(f"{lewy} & {prawy}" + r" \\")
    linie.extend([r"\bottomrule", r"\end{tabular}"])
    (OUT / "aic.tex").write_text("\n".join(linie) + "\n", encoding="utf-8")


def zapisz_wykresy(t, u, a1, t_aic, t_cz):
    for wartosci, etykieta, nazwa in [(u, "Napięcie [V]", "u"), (a1, "AIC", "aic")]:
        fig, ax = plt.subplots(figsize=(7, 2.4))
        fig.subplots_adjust(left=0.15, right=0.98, bottom=0.22, top=0.96)
        ax.plot(t, wartosci, linewidth=1.2)
        ax.axvline(t_aic, color="tab:orange", label=f"AIC {liczba(t_aic)} µs")
        ax.axvline(t_cz, color="tab:green", linestyle="--", label=f"Odczyt ręczny {liczba(t_cz)} µs")
        ax.set(xlim=(45, 49), xlabel="Czas [µs]", ylabel=etykieta)
        ax.grid(alpha=0.25)
        ax.legend(loc="upper left")
        fig.savefig(OUT / f"wykres_aic_{nazwa}.png", dpi=300)
        plt.close(fig)


def main():
    wiersze = {"pionowy": [], "poziomy": []}
    wyniki = [("zbiornik", "h_ref_mm", "t_AIC_us")]
    with (HERE / "odczyty_aic.csv").open(newline="", encoding="utf-8") as plik:
        odczyty = csv.reader(plik)
        next(odczyty)
        for zb, h, t_cz, temperatura in odczyty:
            h, t_cz = int(h), float(t_cz)
            nazwa = f"{h // 10}cm.txt" if zb == "pionowy" else f"{h}mm.txt"
            u, fs = wczytaj(HERE / zb / nazwa)
            i, (w1, k, a1) = poczatek_echa(u, fs, h)
            t_aic = i / fs * 1e6
            dt = t_cz - t_aic
            c = np.polynomial.polynomial.polyval(float(temperatura), MARCZAK)
            dh = c * dt / 2000
            wiersze[zb].append(" & ".join([str(h), *(liczba(x) for x in (t_cz, t_aic, dt, dh))]))
            wyniki.append((zb, h, f"{t_aic:.2f}"))
            if (zb, h) == ("poziomy", 35):
                n = w1 + k
                t = n / fs * 1e6
                zapisz_wykresy(t, u[n], a1, t_aic, t_cz)
                with (HERE / "aic_przebieg.csv").open("w", newline="", encoding="utf-8") as przebieg:
                    zapis = csv.writer(przebieg, lineterminator="\n")
                    zapis.writerow(["t_us", "u_V", "AIC"])
                    zapis.writerows((f"{czas:.2f}", f"{napiecie:.4f}", f"{aic:.1f}")
                                    for czas, napiecie, aic in zip(t, u[n], a1))
    with (HERE / "wyniki_aic.csv").open("w", newline="", encoding="utf-8") as plik:
        csv.writer(plik, lineterminator="\n").writerows(wyniki)
    zapisz_tabele(wiersze)


if __name__ == "__main__":
    main()
