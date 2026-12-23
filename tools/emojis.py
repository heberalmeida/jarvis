#!/usr/bin/env python3
"""Troca os emojis do pacote de assets por GIFs animados.

    python tools/emojis.py --xiaozhi C:/esp/xiaozhi-esp32 --gifs PASTA_DOS_GIFS --carinhas carinhas

--gifs troca o estilo "classico"; --carinhas acrescenta os estilos gerados por
tools/carinhas.py. Os dois sao opcionais.

Os GIFs sao escolhidos pelo nome do arquivo (precisa conter, em ingles, o nome
da emocao listada em MAPA). Requer Pillow: pip install pillow
"""
import argparse
import io
import json
import sys
from pathlib import Path

from PIL import Image, ImageSequence

# nome procurado no arquivo -> emocoes que usam a animacao
MAPA = {
    "neutral": ["neutral"],
    "laughing": ["happy", "laughing", "relaxed"],
    "funny": ["funny"],
    "sad": ["sad", "crying"],
    "angry": ["angry"],
    "loving": ["loving", "kissy"],
    "embarrassed": ["embarrassed"],
    "surprised": ["surprised", "shocked"],
    "thinking": ["thinking"],
    "confused": ["confused"],
    "winking": ["winking", "silly"],
    "cool": ["cool", "confident"],
    "delicious": ["delicious"],
    "sleepy": ["sleepy"],
}


def animacao(path, lado):
    im = Image.open(path)
    frames, duracoes = [], []
    for frame in ImageSequence.Iterator(im):
        duracoes.append(frame.info.get("duration", 100) or 100)
        frames.append(frame.convert("RGB").resize((lado, lado), Image.LANCZOS).convert("L"))
    out = io.BytesIO()
    frames[0].save(out, "GIF", save_all=True, append_images=frames[1:], duration=duracoes, loop=0, optimize=False)
    return out.getvalue()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--xiaozhi", required=True, help="pasta do xiaozhi-esp32 ja compilado")
    p.add_argument("--gifs", help="pasta com os GIFs do estilo classico")
    p.add_argument("--carinhas", help="pasta gerada por tools/carinhas.py")
    p.add_argument("--saida", default="assets-emojis.bin")
    p.add_argument("--lado", type=int, default=180)
    args = p.parse_args()

    raiz = Path(args.xiaozhi)
    sys.path.insert(0, str(raiz / "scripts"))
    from build_default_assets import pack_assets_entries, read_assets_entries

    files = read_assets_entries(raiz / "build" / "generated_assets.bin")
    index = json.loads(files["index.json"][0])
    if args.gifs:
        antigos = {e["file"] for e in index["emoji_collection"]}
        for nome in antigos:
            files.pop(nome, None)

        colecao = []
        for chave, emocoes in MAPA.items():
            achados = [f for f in Path(args.gifs).iterdir() if f.is_file() and chave in f.name.lower()]
            if len(achados) != 1:
                raise SystemExit(f"Esperava 1 arquivo com '{chave}' no nome, achei {len(achados)}.")
            files[f"{chave}.gif"] = (animacao(achados[0], args.lado), 0, 0)
            colecao += [{"name": e, "file": f"{chave}.gif"} for e in emocoes]

        faltam = {e["name"] for e in index["emoji_collection"]} - {e["name"] for e in colecao}
        if faltam:
            raise SystemExit(f"Emocoes sem animacao: {sorted(faltam)}")
        index["emoji_collection"] = colecao

    if args.carinhas:
        for gif in sorted(Path(args.carinhas).glob("*_*.gif")):
            files[gif.name] = (gif.read_bytes(), 0, 0)
            index["emoji_collection"].append({"name": gif.stem, "file": gif.name})
    files["index.json"] = (json.dumps(index).encode(), 0, 0)
    pacote = pack_assets_entries(files)
    if len(pacote) > 0x800000:
        raise SystemExit("Pacote maior que a particao de assets (8 MB).")
    Path(args.saida).write_bytes(pacote)
    print(f"{args.saida}: {len(pacote)} bytes, {len(index['emoji_collection'])} emocoes")


if __name__ == "__main__":
    main()
