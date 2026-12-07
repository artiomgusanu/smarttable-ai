"""Marcar a zona da mesa e as zonas a ignorar (Fase 4).

Tira uma captura à câmara (só em memória, não grava a imagem) e deixa clicar
nos cantos dos polígonos. Grava apenas coordenadas em vision/zonas.json.

Uso:
  python zonas.py <IP_DA_CAMARA>
  python zonas.py --imagem <ficheiro.jpg>

Teclas:
  clique esquerdo  acrescenta um ponto ao polígono atual
  N                fecha o polígono atual e começa o seguinte
  R                apaga o polígono atual
  S                grava zonas.json e sai
  Q                sai sem gravar

O primeiro polígono é a MESA (verde). Os seguintes são zonas a IGNORAR
(cinzento): espelhos, vidros, cartazes, onde o YOLO vê pessoas que não existem.

"""
import argparse
import json
import sys
import urllib.request
from pathlib import Path

import cv2
import numpy as np

FICHEIRO = Path(__file__).with_name("zonas.json")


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


def desenhar(base, fechados, atual):
    vista = base.copy()
    for i, poly in enumerate(fechados):
        cor = (0, 255, 0) if i == 0 else (160, 160, 160)
        cv2.polylines(vista, [np.array(poly, np.int32)], True, cor, 2)
    for p in atual:
        cv2.circle(vista, tuple(p), 4, (0, 255, 255), -1)
    if len(atual) > 1:
        cv2.polylines(vista, [np.array(atual, np.int32)], False, (0, 255, 255), 2)
    texto = "MESA" if not fechados else f"IGNORAR {len(fechados)}"
    cv2.putText(vista, f"A marcar: {texto}  (N fecha, S grava, Q sai)",
                (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
    return vista


def main():
    parser = argparse.ArgumentParser(description="Marcar zonas da mesa")
    parser.add_argument("ip", nargs="?", help="IP da ESP32-CAM")
    parser.add_argument("--imagem", help="usar uma imagem em vez da câmara")
    args = parser.parse_args()
    if not args.ip and not args.imagem:
        parser.error("indica o IP da câmara ou --imagem")

    base = obter_imagem(args)
    altura, largura = base.shape[:2]

    fechados = []   # [mesa, ignorar1, ignorar2, ...]
    atual = []

    def clique(evento, x, y, *_):
        if evento == cv2.EVENT_LBUTTONDOWN:
            atual.append([x, y])

    janela = "Zonas SmartTable"
    cv2.namedWindow(janela)
    cv2.setMouseCallback(janela, clique)

    while True:
        cv2.imshow(janela, desenhar(base, fechados, atual))
        tecla = cv2.waitKey(30) & 0xFF

        if tecla == ord("n"):
            if len(atual) < 3:
                print("Um polígono precisa de pelo menos 3 pontos.")
            else:
                fechados.append(atual.copy())
                atual.clear()
        elif tecla == ord("r"):
            atual.clear()
        elif tecla == ord("s"):
            if len(atual) >= 3:          # fecha o polígono que estava a meio
                fechados.append(atual.copy())
            if not fechados:
                print("Falta marcar a mesa.")
                continue
            zonas = {
                "largura": largura,
                "altura": altura,
                "mesa": fechados[0],
                "ignorar": fechados[1:],
            }
            FICHEIRO.write_text(json.dumps(zonas, indent=2), encoding="utf-8")
            print(f"Gravado em {FICHEIRO} (1 mesa, {len(fechados) - 1} zonas a ignorar)")
            break
        elif tecla == ord("q"):
            print("Saí sem gravar.")
            break

    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
