#!/usr/bin/env python3
"""Desenha os estilos de carinhas animadas (arte original deste projeto).

    python tools/carinhas.py --saida carinhas --previa previa.png

Gera <estilo>_<emocao>.gif para os estilos robo, desenho, gato, mordomo, tv, holo, alien, pirata e astronauta.
"""
import argparse
import math
from pathlib import Path

from PIL import Image, ImageDraw

LADO, ESCALA, QUADROS = 180, 3, 8
EMOCOES = ("neutral happy laughing funny sad angry crying loving embarrassed surprised shocked "
           "thinking winking cool relaxed delicious kissy confident sleepy silly confused").split()
ESTILOS = ("robo", "desenho", "gato", "mordomo", "tv", "holo", "alien", "pirata", "astronauta")

# emocao -> (olho esquerdo, olho direito, boca, enfeite)
CARAS = {
    "neutral": ("aberto", "aberto", "reta", None),
    "happy": ("arco", "arco", "sorriso", None),
    "laughing": ("arco", "arco", "gargalhada", "lagrimas_riso"),
    "funny": ("aberto", "arco", "lingua", None),
    "sad": ("aberto", "aberto", "triste", "sobrancelha_triste"),
    "angry": ("aberto", "aberto", "triste", "sobrancelha_brava"),
    "crying": ("fechado", "fechado", "choro", "lagrimas"),
    "loving": ("coracao", "coracao", "sorriso", "coracoes"),
    "embarrassed": ("aberto", "aberto", "onda", "bochechas"),
    "surprised": ("grande", "grande", "o", None),
    "shocked": ("grande", "grande", "grito", "exclamacao"),
    "thinking": ("cima", "cima", "torta", "pontos"),
    "winking": ("aberto", "arco", "sorriso", None),
    "cool": ("oculos", "oculos", "torta", None),
    "relaxed": ("fechado", "fechado", "sorriso", None),
    "delicious": ("arco", "arco", "lingua", None),
    "kissy": ("arco", "aberto", "beijo", "coracoes"),
    "confident": ("meio", "meio", "torta", "brilho"),
    "sleepy": ("fechado", "fechado", "o_pequeno", "zzz"),
    "silly": ("grande", "x", "lingua", None),
    "confused": ("grande", "aberto", "onda", "interrogacao"),
}


class Tela:
    """Desenha em coordenadas 180x180, com suavizacao por superamostragem."""

    def __init__(self, fundo=(0, 0, 0)):
        self.im = Image.new("RGB", (LADO * ESCALA, LADO * ESCALA), fundo)
        self.d = ImageDraw.Draw(self.im)

    def _e(self, pts):
        return [v * ESCALA for v in pts]

    def elipse(self, x, y, rx, ry, cor, borda=None, esp=0):
        self.d.ellipse(self._e([x - rx, y - ry, x + rx, y + ry]), fill=cor, outline=borda, width=esp * ESCALA)

    def caixa(self, x, y, rx, ry, raio, cor):
        self.d.rounded_rectangle(self._e([x - rx, y - ry, x + rx, y + ry]), raio * ESCALA, fill=cor)

    def linha(self, pts, cor, esp=6):
        flat = [(x * ESCALA, y * ESCALA) for x, y in pts]
        self.d.line(flat, fill=cor, width=esp * ESCALA, joint="curve")
        for x, y in (pts[0], pts[-1]):
            self.elipse(x, y, esp / 2, esp / 2, cor)

    def arco(self, x, y, rx, ry, ini, fim, cor, esp=7):
        pts = [(x + rx * math.cos(math.radians(a)), y + ry * math.sin(math.radians(a)))
               for a in range(ini, fim + 1, 10)]
        self.linha(pts, cor, esp)

    def poligono(self, pts, cor):
        self.d.polygon([(x * ESCALA, y * ESCALA) for x, y in pts], fill=cor)

    def coracao(self, x, y, r, cor):
        self.elipse(x - r / 2, y - r / 4, r / 2 + 1, r / 2 + 1, cor)
        self.elipse(x + r / 2, y - r / 4, r / 2 + 1, r / 2 + 1, cor)
        self.poligono([(x - r, y), (x + r, y), (x, y + r)], cor)

    def final(self):
        return self.im.resize((LADO, LADO), Image.LANCZOS)


def paleta(estilo, emocao):
    if estilo == "robo":
        cor = {"angry": (255, 60, 60), "loving": (255, 80, 180), "kissy": (255, 80, 180),
               "sad": (80, 150, 255), "crying": (80, 150, 255), "happy": (80, 255, 160),
               "laughing": (80, 255, 160), "sleepy": (130, 120, 220)}.get(emocao, (0, 230, 255))
        return {"traco": cor, "fundo_olho": cor, "pupila": (0, 0, 0)}
    if estilo == "mordomo":
        return {"traco": (30, 40, 60), "fundo_olho": (255, 255, 255), "pupila": (0, 120, 200)}
    if estilo in ("tv", "holo"):
        normal = (120, 255, 140) if estilo == "tv" else (90, 220, 255)
        cor = {"angry": (255, 90, 70), "loving": (255, 110, 190), "kissy": (255, 110, 190),
               "sad": (110, 160, 255), "crying": (110, 160, 255)}.get(emocao, normal)
        return {"traco": cor, "fundo_olho": cor, "pupila": (10, 30, 30)}
    if estilo == "alien":
        return {"traco": (20, 60, 30), "fundo_olho": (20, 20, 35), "pupila": (90, 255, 220)}
    if estilo in ("pirata", "astronauta"):
        return {"traco": (60, 30, 20), "fundo_olho": (255, 255, 255), "pupila": (30, 20, 15)}
    if estilo == "desenho":
        return {"traco": (70, 35, 10), "fundo_olho": (255, 255, 255), "pupila": (40, 20, 10)}
    return {"traco": (60, 40, 40), "fundo_olho": (250, 250, 210), "pupila": (20, 20, 20)}


def base(t, estilo, emocao, k):
    if estilo == "desenho":
        rosto = {"angry": (255, 120, 70), "embarrassed": (255, 180, 90), "shocked": (190, 210, 255),
                 "crying": (255, 215, 70), "sleepy": (240, 200, 80)}.get(emocao, (255, 210, 50))
        t.elipse(90, 92, 82, 82, rosto, borda=(150, 100, 0), esp=3)
        t.linha([(86, 14), (80 + 8 * k, 2)], (90, 50, 10), 4)
    elif estilo == "mordomo":
        metal = {"angry": (225, 150, 140), "embarrassed": (235, 180, 185), "shocked": (170, 200, 240),
                 "sad": (160, 175, 200), "crying": (160, 175, 200)}.get(emocao, (190, 205, 220))
        t.linha([(90, 22), (90, 6)], (130, 145, 165), 4)
        t.elipse(90, 7, 6, 6, (255, 80, 80) if k > 0.5 else (120, 40, 40))
        t.caixa(14, 92, 8, 20, 5, (130, 145, 165))
        t.caixa(166, 92, 8, 20, 5, (130, 145, 165))
        t.caixa(90, 90, 70, 70, 34, metal)
    elif estilo == "tv":
        inclina = 8 * k
        t.linha([(72, 34), (46 - inclina, 6)], (170, 170, 180), 4)
        t.linha([(108, 34), (134 + inclina, 6)], (170, 170, 180), 4)
        t.elipse(46 - inclina, 6, 5, 5, (255, 200, 60))
        t.elipse(134 + inclina, 6, 5, 5, (255, 200, 60))
        t.caixa(90, 104, 84, 72, 22, (200, 110, 50))
        t.caixa(90, 98, 72, 56, 18, (12, 40, 34))
        for y in range(48, 150, 9):
            t.linha([(28, y), (152, y)], (18, 52, 44), 1)
        t.elipse(62, 165, 6, 6, (90, 50, 25))
        t.elipse(118, 165, 6, 6, (90, 50, 25))
    elif estilo == "holo":
        cor = paleta(estilo, emocao)["traco"]
        fraca = tuple(v // 3 for v in cor)
        giro = int(360 * k / 4)
        t.arco(90, 90, 87, 87, 0, 360, fraca, 1)
        for ini in (0, 120, 240):
            t.arco(90, 90, 87, 87, ini + giro, ini + giro + 50, cor, 4)
            t.arco(90, 90, 79, 79, ini - giro + 60, ini - giro + 85, fraca, 3)
    elif estilo == "alien":
        pele = {"angry": (230, 120, 90), "sad": (130, 190, 180), "crying": (130, 190, 180),
                "embarrassed": (210, 190, 120)}.get(emocao, (130, 225, 110))
        for lado in (-1, 1):
            ponta = 90 + lado * (48 + 8 * k)
            t.linha([(90 + lado * 30, 34), (ponta, 10)], pele, 5)
            t.elipse(ponta, 10, 8, 8, (255, 120, 220) if k > 0.5 else (180, 90, 255))
        t.elipse(90, 86, 82, 66, pele)
        t.elipse(90, 128, 48, 44, pele)
    elif estilo == "pirata":
        pele = {"angry": (235, 130, 90), "shocked": (200, 210, 235)}.get(emocao, (240, 190, 140))
        t.elipse(90, 102, 68, 70, pele)
        t.poligono([(14, 56), (40, 14), (90, 2), (140, 14), (166, 56), (90, 44)], (30, 30, 40))
        t.linha([(16, 55), (90, 43), (164, 55)], (230, 185, 60), 5)
        t.elipse(90, 24, 9, 8, (240, 240, 230))
        t.linha([(76, 34), (104, 16)], (240, 240, 230), 3)
        t.linha([(76, 16), (104, 34)], (240, 240, 230), 3)
        t.arco(22, 126 + 3 * k, 9, 11, 0, 360, (230, 185, 60), 4)
    elif estilo == "astronauta":
        for i in range(9):
            x, y = (23 * i + 7) % 180, (67 * i + 11) % 180
            r = 1 + 2 * ((i % 3) / 2) * k
            t.elipse(x, y, r, r, (255, 255, 255))
        t.caixa(90, 170, 60, 14, 8, (220, 225, 235))
        t.elipse(90, 90, 82, 80, (230, 235, 245))
        t.caixa(10, 92, 7, 18, 4, (255, 120, 50))
        t.caixa(170, 92, 7, 18, 4, (255, 120, 50))
        t.caixa(90, 94, 66, 62, 44, (40, 70, 130))
        t.elipse(90, 100, 54, 54, (240, 190, 140))
    elif estilo == "gato":
        pelo = {"angry": (210, 90, 50), "sad": (150, 150, 170), "crying": (150, 150, 170)}.get(emocao, (245, 160, 70))
        ponta = 6 * k
        t.poligono([(16, 80), (24 - ponta, 6), (78, 36)], pelo)
        t.poligono([(164, 80), (156 + ponta, 6), (102, 36)], pelo)
        t.poligono([(28, 58), (32 - ponta / 2, 22), (60, 40)], (250, 170, 180))
        t.poligono([(152, 58), (148 + ponta / 2, 22), (120, 40)], (250, 170, 180))
        t.elipse(90, 100, 80, 70, pelo)
        t.elipse(90, 124, 40, 28, (255, 225, 190))
        for dy in (-8, 4, 16):
            t.linha([(52, 122 + dy / 2), (6, 116 + dy + 3 * k)], (240, 240, 240), 2)
            t.linha([(128, 122 + dy / 2), (174, 116 + dy + 3 * k)], (240, 240, 240), 2)
        t.poligono([(83, 107), (97, 107), (90, 116)], (230, 90, 110))


def olho(t, estilo, tipo, x, y, p, pisca, olhar):
    traco, branco, pupila = p["traco"], p["fundo_olho"], p["pupila"]
    robo = estilo in ("robo", "tv", "holo")
    if tipo in ("aberto", "grande", "cima", "meio") and pisca:
        tipo = "fechado"
    if tipo in ("aberto", "grande", "cima", "meio"):
        rx, ry = (21, 26) if tipo == "grande" else (16, 21)
        if robo:
            t.caixa(x + olhar, y, rx, ry - (8 if tipo == "meio" else 0), 10, branco)
            if tipo == "cima":
                t.caixa(x + olhar, y + 12, rx + 2, 9, 2, (12, 40, 34) if estilo == "tv" else (0, 0, 0))
        else:
            t.elipse(x, y, rx, ry, branco, borda=traco, esp=2)
            py = y - 9 if tipo == "cima" else y + 3
            r = 6 if tipo == "grande" else 9
            t.elipse(x + olhar, py, r, r if estilo != "gato" else r + 5, pupila)
            t.elipse(x + olhar + 3, py - 4, 3, 3, (255, 255, 255))
            if tipo == "meio":
                t.linha([(x - rx, y - 6), (x + rx, y - 6)], traco, 7)
    elif tipo == "fechado":
        t.arco(x, y - 4, 17, 10, 20, 160, traco)
    elif tipo == "arco":
        t.arco(x, y + 6, 17, 15, 200, 340, traco)
    elif tipo == "x":
        t.linha([(x - 13, y - 13), (x + 13, y + 13)], traco, 7)
        t.linha([(x + 13, y - 13), (x - 13, y + 13)], traco, 7)
    elif tipo == "coracao":
        t.coracao(x, y - 3, 19 + (3 if olhar > 0 else 0), (255, 50, 110))
    elif tipo == "oculos":
        lente = (20, 20, 20) if not robo else traco
        t.caixa(x, y, 26, 17, 9, lente)
        t.linha([(x - 14 + olhar, y - 8), (x - 2 + olhar, y - 8)], (255, 255, 255), 3)
        t.linha([(x - 26, y - 12), (x + 26, y - 12)], lente, 5)
        t.linha([(64, y - 12), (116, y - 12)], lente, 5)


def boca(t, estilo, tipo, p, k):
    traco = p["traco"]
    y = {"gato": 138, "mordomo": 143, "tv": 122, "holo": 128, "alien": 128, "pirata": 126, "astronauta": 126}.get(estilo, 130)
    escuro, lingua = (90, 20, 30), (255, 100, 130)
    if estilo in ("robo", "tv", "holo"):
        escuro = (0, 60, 70)
    if tipo == "reta":
        t.linha([(72, y), (108, y)], traco)
    elif tipo == "sorriso":
        t.arco(90, y - 12, 30, 20 + 2 * k, 30, 150, traco)
    elif tipo == "triste":
        t.arco(90, y + 16, 26, 18, 215, 325, traco)
    elif tipo in ("gargalhada", "lingua"):
        fundo = y + 22 + (6 * k if tipo == "gargalhada" else 0)
        t.poligono([(58, y - 6), (122, y - 6), (108, fundo - 4), (90, fundo + 2), (72, fundo - 4)], escuro)
        if tipo == "lingua":
            t.caixa(98, y + 16 + 3 * k, 13, 17, 12, lingua)
            t.linha([(98, y + 10), (98, y + 24 + 3 * k)], (200, 60, 90), 2)
        else:
            t.elipse(90, fundo - 8, 16, 7, lingua)
        t.linha([(58, y - 6), (122, y - 6)], traco, 5)
    elif tipo in ("o", "grito", "o_pequeno", "choro"):
        rx, ry = {"o": (13, 16), "grito": (20, 28), "o_pequeno": (7, 8), "choro": (22, 14)}[tipo]
        t.elipse(90, y + 4, rx, ry + 3 * k, escuro, borda=traco, esp=4)
    elif tipo == "onda":
        t.linha([(64 + 8 * i, y + (6 if (i + int(k > 0.5)) % 2 else -6)) for i in range(7)], traco, 5)
    elif tipo == "torta":
        t.linha([(70, y + 4), (92, y + 4), (114, y - 10 - 3 * k)], traco)
    elif tipo == "beijo":
        t.arco(92, y - 6, 9, 7, -90, 90, traco, 5)
        t.arco(92, y + 8, 9, 7, -90, 90, traco, 5)


def acessorios(t, k):
    """Monoculo, bigode e gravata do mordomo."""
    ouro, preto = (235, 190, 60), (50, 35, 30)
    t.arco(126, 76, 25, 27, 0, 360, ouro, 4)
    t.linha([(148, 88), (158, 122), (150, 160)], ouro, 2)
    sobe = 5 * k
    for lado in (-1, 1):
        t.elipse(90 + lado * 17, 116, 18, 8, preto)
        t.linha([(90 + lado * 30, 118), (90 + lado * 44, 114 - sobe), (90 + lado * 46, 106 - sobe)], preto, 5)
        t.poligono([(90, 170), (90 + lado * 30, 158), (90 + lado * 30, 180)], (200, 30, 50))
    t.elipse(90, 170, 7, 7, (150, 15, 35))


def letra_z(t, x, y, s, cor):
    t.linha([(x, y), (x + s, y), (x, y + s), (x + s, y + s)], cor, 3)


def enfeite(t, nome, p, k, fase):
    traco = p["traco"]
    azul, rosa, amarelo = (90, 180, 255), (255, 60, 120), (255, 230, 80)
    if nome == "sobrancelha_brava":
        t.linha([(34, 38), (72, 54 + 4 * k)], traco, 8)
        t.linha([(146, 38), (108, 54 + 4 * k)], traco, 8)
    elif nome == "sobrancelha_triste":
        t.linha([(36, 52), (68, 40 - 3 * k)], traco, 6)
        t.linha([(144, 52), (112, 40 - 3 * k)], traco, 6)
    elif nome in ("lagrimas", "lagrimas_riso"):
        for x in (38, 142) if nome == "lagrimas" else (24, 156):
            for n in range(2 if nome == "lagrimas" else 1):
                py = 92 + ((fase + n * 0.5) % 1) * 62
                t.elipse(x, py, 7, 9, azul)
                t.poligono([(x - 6, py - 4), (x + 6, py - 4), (x, py - 18)], azul)
    elif nome == "coracoes":
        for x, atraso in ((20, 0.0), (162, 0.5)):
            t.coracao(x, 130 - ((fase + atraso) % 1) * 100, 9, rosa)
    elif nome == "bochechas":
        for x in (30, 150):
            t.elipse(x, 114, 14 + 2 * k, 9 + k, (255, 90, 110))
    elif nome == "exclamacao":
        t.linha([(163, 14 - 6 * k), (161, 44 - 6 * k)], amarelo, 8)
        t.elipse(160, 58 - 6 * k, 5, 5, amarelo)
    elif nome == "pontos":
        for i in range(int(fase * 4) % 4):
            t.elipse(130 + i * 17, 26 - i * 7, 5 + i, 5 + i, amarelo)
    elif nome == "brilho":
        x, y, r = 154, 36, 8 + 10 * k
        t.poligono([(x, y - r), (x + 3, y - 3), (x + r, y), (x + 3, y + 3), (x, y + r),
                    (x - 3, y + 3), (x - r, y), (x - 3, y - 3)], amarelo)
    elif nome == "zzz":
        for i in range(3):
            f = (fase + i / 3) % 1
            letra_z(t, 126 + f * 36, 56 - f * 48, 6 + f * 12, (170, 190, 255))
    elif nome == "interrogacao":
        dy = -6 * k
        t.arco(156, 26 + dy, 11, 11, 180, 420, amarelo, 6)
        t.linha([(162, 36 + dy), (156, 42 + dy), (156, 48 + dy)], amarelo, 6)
        t.elipse(156, 60 + dy, 4, 4, amarelo)


def quadro(estilo, emocao, i):
    fase = i / QUADROS
    k = (1 - math.cos(2 * math.pi * fase)) / 2  # vai de 0 a 1 e volta
    esq, dirt, tipo_boca, extra = CARAS[emocao]
    p = paleta(estilo, emocao)
    t = Tela()
    base(t, estilo, emocao, k)
    pisca = i == QUADROS - 2
    olhar = 5 * math.sin(2 * math.pi * fase)
    y = 82 if estilo == "gato" else 76
    olho(t, estilo, esq, 54, y, p, pisca, olhar)
    if estilo == "pirata":
        t.linha([(24, 58), (156, 96)], (20, 20, 20), 4)
        t.elipse(126, y + 2, 21, 19, (20, 20, 20))
    else:
        olho(t, estilo, dirt, 126, y, p, pisca, olhar)
    boca(t, estilo, tipo_boca, p, k)
    if estilo == "mordomo":
        acessorios(t, k)
    if estilo == "pirata":
        barba = (90, 50, 25)
        t.poligono([(40, 146), (64, 156), (90, 152), (116, 156), (140, 146), (118, 176 + 3 * k), (90, 179), (62, 176 + 3 * k)], barba)
    if extra:
        enfeite(t, extra, p, k, fase)
    return t.final()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--saida", default="carinhas")
    ap.add_argument("--previa")
    args = ap.parse_args()
    out = Path(args.saida)
    out.mkdir(parents=True, exist_ok=True)
    total = 0
    for estilo in ESTILOS:
        for emocao in EMOCOES:
            qs = [quadro(estilo, emocao, i) for i in range(QUADROS)]
            pal = qs[2].quantize(64, dither=Image.Dither.NONE)
            qs = [q.quantize(palette=pal, dither=Image.Dither.NONE) for q in qs]
            destino = out / f"{estilo}_{emocao}.gif"
            qs[0].save(destino, save_all=True, append_images=qs[1:], duration=140, loop=0, optimize=False)
            total += destino.stat().st_size
    print(f"{len(ESTILOS) * len(EMOCOES)} animacoes, {total} bytes")
    if args.previa:
        nomes = ["happy", "laughing", "angry", "crying", "loving", "shocked", "cool", "silly", "sleepy", "confused"]
        linhas = len(ESTILOS)
        folha = Image.new("RGB", (len(nomes) * 180, linhas * 180), "white")
        for j, estilo in enumerate(ESTILOS):
            for i, emocao in enumerate(nomes):
                folha.paste(quadro(estilo, emocao, 2), (i * 180, j * 180))
        folha.resize((len(nomes) * 120, linhas * 120), Image.LANCZOS).save(args.previa)


if __name__ == "__main__":
    main()
