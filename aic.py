"""Wyznaczanie początku pierwszego echa algorytmem AIC (ćw. 2, zadanie c.iii).

Dla każdego zapisu z defektoskopu cyfrowego (pionowy/*.txt, poziomy/*.txt):
  1. próbki 0..255 -> napięcie u = kod/255 - 0,5 V, czas t = n / f_s,
  2. bramka wokół spodziewanego echa: t_exp = 2 h / c +- BRAMKA_US
     (h z nazwy pliku, c = 1490 m/s - tak jak bramka ustawiana w defektoskopie),
  3. maksimum |u| w bramce, okno 1 = [max - 25 us, max] (nie wcześniej niż
     początek bramki) -> minimum AIC(k),
  4. okno 2 = [k1 - 4 us, k1 + 4 us] -> minimum AIC(k) = początek echa,
gdzie (Pruchnicki, Opieliński, VPS 32(1) 2021115, 2021):
  AIC(k) = k ln var(x[1..k]) + (N - k - 1) ln var(x[k+1..N]).

Wynik: wyniki_aic.csv (czasy wszystkich zapisów) i aic_przebieg.csv (sygnał i AIC
w oknie 1 dla przykładowego zapisu). Oba pliki wkleja się do arkusz.ods.
Uruchomienie: python aic.py
"""

import csv
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
C_WODA = 1490.0  # m/s, tylko do ustawienia bramki
BRAMKA_US = 10.0
STREFA_MARTWA_US = 8.0  # impuls nadawczy i jego wybrzmiewanie
OKNO1_US = 25.0
OKNO2_US = 4.0
PRZYKLAD = ("poziomy", 35)


def wczytaj(path):
    lines = path.read_text(encoding="latin-1").splitlines()
    kreski = [i for i, l in enumerate(lines) if l.startswith("---")]
    naglowek = dict(l.split(":", 1) for l in lines[kreski[0] + 1 : kreski[1]])
    fs = float(naglowek["Sampling "].split()[0]) * 1e6
    kody = np.array([int(l) for l in lines[kreski[1] + 1 :] if l.strip()])
    u = kody[:-1] / 255 - 0.5  # ostatnia próbka to artefakt zapisu
    return u, fs


def aic(x):
    """AIC(k) dla k = 2..N-2; k to liczba próbek pierwszego odcinka okna."""
    n = len(x)
    k = np.arange(2, n - 1)
    s1, s2 = np.cumsum(x), np.cumsum(x * x)
    var1 = s2[k - 1] / k - (s1[k - 1] / k) ** 2
    var2 = (s2[-1] - s2[k - 1]) / (n - k) - ((s1[-1] - s1[k - 1]) / (n - k)) ** 2
    return k, k * np.log(var1 + 1e-12) + (n - k - 1) * np.log(var2 + 1e-12)


def poczatek_echa(u, fs, h_mm):
    us = fs * 1e-6  # próbek na mikrosekundę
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


def main():
    wyniki = []
    for zb, jedn, mnoznik in (("pionowy", "cm", 10), ("poziomy", "mm", 1)):
        pliki = sorted(HERE.glob(f"{zb}/*{jedn}.txt"), key=lambda p: int(p.stem[: -len(jedn)]))
        for p in pliki:
            h = int(p.stem[: -len(jedn)]) * mnoznik
            u, fs = wczytaj(p)
            i, (w1, k, a1) = poczatek_echa(u, fs, h)
            wyniki.append((zb, h, i / fs * 1e6))
            print(f"{zb:8s} {h:4d} mm  t_AIC = {i / fs * 1e6:8.2f} us")
            if (zb, h) == PRZYKLAD:
                with open(HERE / "aic_przebieg.csv", "w", newline="", encoding="utf-8") as f:
                    out = csv.writer(f)
                    out.writerow(["t_us", "u_V", "AIC"])
                    for kk, v in zip(k, a1):
                        n = w1 + kk
                        out.writerow([f"{n / fs * 1e6:.2f}", f"{u[n]:.4f}", f"{v:.1f}"])
    with open(HERE / "wyniki_aic.csv", "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        out.writerow(["zbiornik", "h_ref_mm", "t_AIC_us"])
        out.writerows((zb, h, f"{t:.2f}") for zb, h, t in wyniki)


if __name__ == "__main__":
    main()
