"""Marcar as zonas das mesas e as zonas a ignorar (Fase 4).

Tira uma captura à câmara (só em memória, não grava a imagem) e deixa clicar
nos cantos dos polígonos. Grava apenas coordenadas em vision/zonas.json.

Uso:
  python zonas.py <IP_DA_CAMARA> [--escala 2]
  python zonas.py --imagem <ficheiro.jpg> [--escala 2]

Teclas:
  clique esquerdo  acrescenta um ponto ao polígono atual
  M                fecha o polígono atual como MESA (ID automático: 1, 2, 3...)
  I                fecha o polígono atual como zona a IGNORAR
  R                apaga o polígono atual (o que está a meio)
  Z                desfaz o último polígono fechado
  S                grava zonas.json e sai
  Q                sai sem gravar

Mesas a verde, com o ID no centro. Zonas a ignorar a cinzento: espelhos,
vidros, cartazes, onde o YOLO vê pessoas que não existem.
Não marcar uma mesa como zona a ignorar: as pessoas sentadas nela seriam
descartadas, e também as das mesas vizinhas cujos pés caiam lá dentro.

"""
import argparse
import json
import sys
import urllib.request
from pathlib import Path

import cv2
import numpy as np

FICHEIRO = Path(__file__).with_name("zonas.json")

VERDE = (0, 255, 0)
CINZENTO = (160, 160, 160)
AMARELO = (0, 255, 255)


def obter_imagem(args):
    """Lê a imagem da câmara (/capture) ou de um ficheiro, sempre em memória."""
    if args.imagem:
        img = cv2.imread(args.imagem)
    else:
        dados = urllib.request.urlopen(f"http://{args.ip}/capture", timeout=5).read()
        img = cv2.imdecode(np.frombuffer(dados, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        sys.exit("Erro: não foi possível obter a imagem.")
    return img


def centro(poly):
    pts = np.array(poly, np.float32)
    return int(pts[:, 0].mean()), int(pts[:, 1].mean())


def desenhar(base, mesas, ignorar, atual, escala):
    """Desenha tudo em coordenadas da imagem e depois amplia para o ecrã."""
    vista = base.copy()
    for m in mesas:
        cv2.polylines(vista, [np.array(m["poligono"], np.int32)], True, VERDE, 2)
        cx, cy = centro(m["poligono"])
        cv2.putText(vista, str(m["id"]), (cx - 6, cy + 6),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, VERDE, 2)
    for poly in ignorar:
        cv2.polylines(vista, [np.array(poly, np.int32)], True, CINZENTO, 1)
    for p in atual:
        cv2.circle(vista, tuple(p), 3, AMARELO, -1)
    if len(atual) > 1:
        cv2.polylines(vista, [np.array(atual, np.int32)], False, AMARELO, 1)
    if escala != 1:
        vista = cv2.resize(vista, None, fx=escala, fy=escala,
                           interpolation=cv2.INTER_LINEAR)
    cv2.putText(vista, f"Mesas: {len(mesas)}  Ignorar: {len(ignorar)}   "
                "M mesa | I ignorar | Z desfaz | S grava | Q sai",
                (10, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, AMARELO, 2)
    return vista


def main():
    parser = argparse.ArgumentParser(description="Marcar zonas das mesas")
    parser.add_argument("ip", nargs="?", help="IP da ESP32-CAM")
    parser.add_argument("--imagem", help="usar uma imagem em vez da câmara")
    parser.add_argument("--escala", type=float, default=1.0,
                        help="ampliar a janela (ex.: 2) para clicar com mais precisão")
    args = parser.parse_args()
    if not args.ip and not args.imagem:
        parser.error("indica o IP da câmara ou --imagem")

    base = obter_imagem(args)
    altura, largura = base.shape[:2]
    escala = max(args.escala, 0.5)

    mesas = []        # [{"id": 1, "poligono": [[x, y], ...]}, ...]
    ignorar = []      # [[[x, y], ...], ...]
    historico = []    # ordem dos polígonos fechados, para o Z
    atual = []

    def clique(evento, x, y, *_):
        if evento == cv2.EVENT_LBUTTONDOWN:
            atual.append([int(x / escala), int(y / escala)])

    janela = "Zonas SmartTable"
    cv2.namedWindow(janela)
    cv2.setMouseCallback(janela, clique)

    while True:
        cv2.imshow(janela, desenhar(base, mesas, ignorar, atual, escala))
        tecla = cv2.waitKey(30) & 0xFF

        if tecla in (ord("m"), ord("i")):
            if len(atual) < 3:
                print("Um polígono precisa de pelo menos 3 pontos.")
                continue
            if tecla == ord("m"):
                novo_id = max((m["id"] for m in mesas), default=0) + 1
                mesas.append({"id": novo_id, "poligono": atual.copy()})
                historico.append("mesa")
                print(f"Mesa {novo_id} marcada.")
            else:
                ignorar.append(atual.copy())
                historico.append("ignorar")
                print("Zona a ignorar marcada.")
            atual.clear()
        elif tecla == ord("r"):
            atual.clear()
        elif tecla == ord("z"):
            if historico:
                ultimo = historico.pop()
                (mesas if ultimo == "mesa" else ignorar).pop()
                print(f"Desfeito: última {'mesa' if ultimo == 'mesa' else 'zona a ignorar'}.")
        elif tecla == ord("s"):
            if atual:
                print("Há um polígono a meio: fecha-o com M ou I, ou apaga-o com R.")
                continue
            if not mesas:
                print("Falta marcar pelo menos uma mesa.")
                continue
            zonas = {"largura": largura, "altura": altura,
                     "mesas": mesas, "ignorar": ignorar}
            FICHEIRO.write_text(json.dumps(zonas, indent=2), encoding="utf-8")
            print(f"Gravado em {FICHEIRO} ({len(mesas)} mesas, "
                  f"{len(ignorar)} zonas a ignorar)")
            break
        elif tecla == ord("q"):
            print("Saí sem gravar.")
            break

    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
