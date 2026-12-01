import numpy as np

C_WODA = 1490.0
BRAMKA_US = 10.0
STREFA_MARTWA_US = 8.0
OKNO1_US = 25.0
OKNO2_US = 4.0


def aic(x):
    n = len(x)
    k = np.arange(2, n - 1)
    s1, s2 = np.cumsum(x), np.cumsum(x * x)
    var1 = s2[k - 1] / k - (s1[k - 1] / k) ** 2
    var2 = (s2[-1] - s2[k - 1]) / (n - k) - ((s1[-1] - s1[k - 1]) / (n - k)) ** 2
    return k, k * np.log(var1 + 1e-12) + (n - k - 1) * np.log(var2 + 1e-12)


def poczatek_echa(u, fs, h_mm):
    """Zwróć indeks początku echa dla próbek u, fs w Hz i h_mm w mm."""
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
    return w2 + k2[np.argmin(a2)]
