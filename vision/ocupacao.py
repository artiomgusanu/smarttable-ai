"""Ocupação da mesa (Fase 4): pessoas na zona da mesa, com histerese.

Ciclo: GET /capture -> YOLO nano (só a classe pessoa) -> conta as pessoas
dentro da zona da mesa -> histerese -> evento quando o estado muda.
As imagens só existem em memória; nada é gravado em disco.

Uso:
  python ocupacao.py <IP_DA_CAMARA> [--mostrar]
  python ocupacao.py --imagens <pasta> [--mostrar]     (teste com imagens gravadas)

Precisa de vision/zonas.json (criado com zonas.py).
O evento sai no formato de smarttable/mesa/1/ocupacao (docs/interfaces.md).
Por agora só é escrito no terminal; o envio por MQTT entra na integração com a Pessoa B.

"""
import argparse
import json
import sys
import time
import urllib.request
from collections import deque
from pathlib import Path

import cv2
import numpy as np
from ultralytics import YOLO

# ---------------- Configuração ----------------
MODELO = "yolo26n.pt"          # YOLO nano; o Ultralytics descarrega-o na 1.ª vez
CONFIANCA = 0.40               # deteções abaixo disto são ignoradas
TAMANHO_IMAGEM = 640           # a câmara já envia 640x480
INTERVALO_S = 1.0              # 1 captura por segundo (decisão do plano)

# Histerese: nunca decidir com uma única imagem
CAPTURAS_PARA_OCUPAR = 3       # capturas seguidas COM pessoas para passar a ocupada
CAPTURAS_PARA_LIBERTAR = 5     # capturas seguidas SEM pessoas para passar a livre

# Margem à volta da mesa: quem está sentado fica ao lado, não em cima dela
MARGEM_RACIO = 0.45            # fração da raiz da área do polígono
MARGEM_MIN = 0.04              # limites em fração da largura da imagem
MARGEM_MAX = 0.10

FALHAS_AVISO = 5               # capturas falhadas seguidas antes de avisar
# ----------------------------------------------


class Histerese:
    """Só muda de estado depois de várias capturas seguidas a apontar no mesmo sentido."""

    def __init__(self, para_ocupar, para_libertar):
        self.para_ocupar = para_ocupar
        self.para_libertar = para_libertar
        self.ocupada = False
        self.seguidas = 0
        self.recentes = deque(maxlen=para_ocupar)

    def atualizar(self, pessoas):
        """Recebe as pessoas na zona; devolve True se o estado mudou."""
        self.recentes.append(pessoas)
        contraria = (pessoas > 0) != self.ocupada
        self.seguidas = self.seguidas + 1 if contraria else 0
        limite = self.para_libertar if self.ocupada else self.para_ocupar
        if self.seguidas >= limite:
            self.ocupada = not self.ocupada
            self.seguidas = 0
            return True
        return False

    def pessoas(self):
        """Contagem suavizada (mediana das últimas capturas); 0 se livre."""
        if not self.ocupada:
            return 0
        return max(1, int(round(float(np.median(self.recentes)))))


def carregar_zonas(caminho, largura, altura):
    """Lê zonas.json e ajusta as coordenadas ao tamanho da imagem."""
    dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
    sx, sy = largura / dados["largura"], altura / dados["altura"]

    def escalar(poly):
        return np.array([[x * sx, y * sy] for x, y in poly], np.float32).reshape(-1, 1, 2)

    mesa = escalar(dados["mesa"])
    margem = MARGEM_RACIO * np.sqrt(max(cv2.contourArea(mesa), 1.0))
    margem = float(np.clip(margem, MARGEM_MIN * largura, MARGEM_MAX * largura))
    ignorar = [escalar(p) for p in dados.get("ignorar", [])]
    return mesa, margem, ignorar


def dentro(poly, ponto, margem=0.0):
    """True se o ponto está dentro do polígono ou a menos de `margem` píxeis dele."""
    return cv2.pointPolygonTest(poly, (float(ponto[0]), float(ponto[1])), True) >= -margem


def fonte_camara(ip):
    """Gera (nome, imagem) a partir de /capture, ao ritmo de INTERVALO_S."""
    url = f"http://{ip}/capture"
    falhas = 0
    while True:
        t0 = time.time()
        try:
            dados = urllib.request.urlopen(url, timeout=5).read()
            img = cv2.imdecode(np.frombuffer(dados, np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                raise ValueError("JPEG inválido")
            falhas = 0
            yield time.strftime("%H:%M:%S"), img
        except Exception as erro:
            # Uma captura falhada não conta para a histerese
            falhas += 1
            print(f"{time.strftime('%H:%M:%S')}  captura falhou ({type(erro).__name__})")
            if falhas == FALHAS_AVISO:
                print(f"AVISO: {FALHAS_AVISO} capturas falhadas seguidas. A câmara está ligada?")
        time.sleep(max(0.0, INTERVALO_S - (time.time() - t0)))


def fonte_pasta(pasta):
    """Gera (nome, imagem) a partir das imagens de uma pasta, por ordem do nome."""
    ficheiros = sorted(p for p in Path(pasta).iterdir()
                       if p.suffix.lower() in (".jpg", ".jpeg", ".png"))
    if not ficheiros:
        sys.exit(f"Não há imagens em {pasta}")
    for f in ficheiros:
        img = cv2.imread(str(f))
        if img is not None:
            yield f.name, img


def main():
    parser = argparse.ArgumentParser(description="Ocupação da mesa")
    parser.add_argument("ip", nargs="?", help="IP da ESP32-CAM")
    parser.add_argument("--imagens", help="pasta com imagens gravadas, em vez da câmara")
    parser.add_argument("--zonas", default=str(Path(__file__).with_name("zonas.json")))
    parser.add_argument("--mostrar", action="store_true",
                        help="mostra uma janela com as deteções (não grava nada)")
    args = parser.parse_args()
    if not args.ip and not args.imagens:
        parser.error("indica o IP da câmara ou --imagens")

    modelo = YOLO(MODELO)
    histerese = Histerese(CAPTURAS_PARA_OCUPAR, CAPTURAS_PARA_LIBERTAR)
    fonte = fonte_pasta(args.imagens) if args.imagens else fonte_camara(args.ip)
    zonas = None

    for nome, img in fonte:
        altura, largura = img.shape[:2]
        if zonas is None:
            zonas = carregar_zonas(args.zonas, largura, altura)
        mesa, margem, ignorar = zonas

        resultado = modelo.predict(img, classes=[0], conf=CONFIANCA,
                                   imgsz=TAMANHO_IMAGEM, verbose=False)[0]

        na_mesa = 0
        caixas = []   # (caixa, cor) para a janela de debug
        for x1, y1, x2, y2 in resultado.boxes.xyxy.cpu().numpy():
            centro = ((x1 + x2) / 2, (y1 + y2) / 2)
            base = ((x1 + x2) / 2, y2)
            if any(dentro(z, centro) or dentro(z, base) for z in ignorar):
                caixas.append(((x1, y1, x2, y2), (160, 160, 160)))   # reflexo, cartaz...
                continue
            if dentro(mesa, centro, margem):
                na_mesa += 1
                caixas.append(((x1, y1, x2, y2), (0, 255, 255)))
            else:
                caixas.append(((x1, y1, x2, y2), (255, 255, 0)))

        mudou = histerese.atualizar(na_mesa)
        estado = "ocupada" if histerese.ocupada else "livre"
        print(f"{nome}  pessoas na zona: {na_mesa}  -> {estado}")

        if mudou:
            evento = {"ts": int(time.time()), "pessoas": histerese.pessoas(),
                      "ocupada": histerese.ocupada}
            print(f"EVENTO smarttable/mesa/1/ocupacao {json.dumps(evento)}")

        if args.mostrar:
            cor_mesa = (0, 0, 255) if histerese.ocupada else (0, 255, 0)
            cv2.polylines(img, [mesa.astype(np.int32)], True, cor_mesa, 2)
            for z in ignorar:
                cv2.polylines(img, [z.astype(np.int32)], True, (160, 160, 160), 1)
            for (x1, y1, x2, y2), cor in caixas:
                cv2.rectangle(img, (int(x1), int(y1)), (int(x2), int(y2)), cor, 2)
            cv2.putText(img, f"{estado.upper()}  ({na_mesa} na zona)", (10, 25),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, cor_mesa, 2)
            cv2.imshow("Ocupacao SmartTable", img)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break

    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
