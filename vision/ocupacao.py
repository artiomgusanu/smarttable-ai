"""Ocupação das mesas (Fase 4): pessoas na zona de cada mesa, com histerese.

Ciclo: GET /capture -> YOLO nano (só a classe pessoa) -> cada pessoa é
atribuída a UMA mesa (a mais próxima) -> histerese por mesa -> evento quando
o estado de uma mesa muda.
As imagens só existem em memória; nada é gravado em disco.

Uso:
  python ocupacao.py <IP_DA_CAMARA> [--mostrar]
  python ocupacao.py --imagens <pasta> [--mostrar]     (teste com imagens gravadas)

Precisa de vision/zonas.json (criado com zonas.py).
O evento sai no formato de smarttable/mesa/{id}/ocupacao (docs/interfaces.md).
Por agora só é escrito no terminal; o envio por MQTT entra na integração com a Pessoa B.

A margem à volta da mesa e as zonas a ignorar seguem a abordagem do projeto
TableVision (github.com/ahmaddii/TableVision), simplificada: sem pose e sem tracking.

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

# Ponto da pessoa usado para escolher a mesa:
#   "base"   = meio do lado de baixo da caixa. Para quem está sentado atrás da mesa,
#              de frente para a câmara, a mesa tapa as pernas e a caixa acaba no
#              tampo: a base cai na mesa certa. (O centro caía na mesa de trás.)
#   "centro" = centro da caixa (comportamento anterior).
PONTO_MESA = "base"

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
    """Lê zonas.json e ajusta as coordenadas ao tamanho da imagem.

    Devolve (mesas, ignorar). Cada mesa é {"id", "poly", "margem"}.
    Aceita também o formato antigo de uma só mesa ({"mesa": [...]}), como mesa 1.
    """
    caminho = Path(caminho)
    if not caminho.exists():
        sys.exit(f"Não encontrei {caminho}. Corre primeiro: python zonas.py <IP_DA_CAMARA>")
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    sx, sy = largura / dados["largura"], altura / dados["altura"]

    def escalar(poly):
        return np.array([[x * sx, y * sy] for x, y in poly], np.float32).reshape(-1, 1, 2)

    lista = dados.get("mesas")
    if lista is None:                                   # formato antigo
        lista = [{"id": 1, "poligono": dados["mesa"]}]

    mesas = []
    for m in lista:
        poly = escalar(m["poligono"])
        margem = MARGEM_RACIO * np.sqrt(max(cv2.contourArea(poly), 1.0))
        margem = float(np.clip(margem, MARGEM_MIN * largura, MARGEM_MAX * largura))
        mesas.append({"id": int(m["id"]), "poly": poly, "margem": margem})

    ignorar = [escalar(p) for p in dados.get("ignorar", [])]
    return mesas, ignorar


def distancia(poly, ponto):
    """Distância com sinal ao polígono: > 0 dentro, < 0 fora (em píxeis)."""
    return cv2.pointPolygonTest(poly, (float(ponto[0]), float(ponto[1])), True)


def mesa_da_pessoa(mesas, ponto):
    """Atribui a pessoa a UMA mesa: a mais próxima entre as que a apanham na margem.

    Evita contar a mesma pessoa em duas mesas vizinhas cujas margens se sobrepõem.
    Devolve o ID da mesa ou None.
    """
    melhor_id, melhor_d = None, None
    for m in mesas:
        d = distancia(m["poly"], ponto)
        if d >= -m["margem"] and (melhor_d is None or d > melhor_d):
            melhor_id, melhor_d = m["id"], d
    return melhor_id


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


def desenhar(img, mesas, ignorar, estados, caixas, ocupadas, total):
    """Janela de debug: mesas com o ID (verde livre, vermelho ocupada)."""
    for m in mesas:
        cor = (0, 0, 255) if estados[m["id"]].ocupada else (0, 255, 0)
        cv2.polylines(img, [m["poly"].astype(np.int32)], True, cor, 2)
        pts = m["poly"].reshape(-1, 2)
        cx, cy = int(pts[:, 0].mean()), int(pts[:, 1].mean())
        cv2.putText(img, str(m["id"]), (cx - 6, cy + 6),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, cor, 2)
    for z in ignorar:
        cv2.polylines(img, [z.astype(np.int32)], True, (160, 160, 160), 1)
    for (x1, y1, x2, y2), cor, rotulo, ponto in caixas:
        cv2.rectangle(img, (int(x1), int(y1)), (int(x2), int(y2)), cor, 2)
        cv2.circle(img, (int(ponto[0]), int(ponto[1])), 4, cor, -1)   # ponto usado
        if rotulo:
            cv2.putText(img, rotulo, (int(x1) + 2, int(y1) + 16),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, cor, 2)
    cv2.putText(img, f"Ocupadas: {ocupadas}/{total}", (10, 25),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)


def main():
    parser = argparse.ArgumentParser(description="Ocupação das mesas")
    parser.add_argument("ip", nargs="?", help="IP da ESP32-CAM")
    parser.add_argument("--imagens", help="pasta com imagens gravadas, em vez da câmara")
    parser.add_argument("--zonas", default=str(Path(__file__).with_name("zonas.json")))
    parser.add_argument("--mostrar", action="store_true",
                        help="mostra uma janela com as deteções (não grava nada)")
    args = parser.parse_args()
    if not args.ip and not args.imagens:
        parser.error("indica o IP da câmara ou --imagens")

    modelo = YOLO(MODELO)
    fonte = fonte_pasta(args.imagens) if args.imagens else fonte_camara(args.ip)
    mesas = ignorar = estados = None

    for nome, img in fonte:
        altura, largura = img.shape[:2]
        if mesas is None:
            mesas, ignorar = carregar_zonas(args.zonas, largura, altura)
            estados = {m["id"]: Histerese(CAPTURAS_PARA_OCUPAR, CAPTURAS_PARA_LIBERTAR)
                       for m in mesas}
            print(f"{len(mesas)} mesas carregadas: {[m['id'] for m in mesas]}")

        resultado = modelo.predict(img, classes=[0], conf=CONFIANCA,
                                   imgsz=TAMANHO_IMAGEM, verbose=False)[0]

        contagem = {m["id"]: 0 for m in mesas}
        caixas = []   # (caixa, cor, rótulo, ponto) para a janela de debug
        for x1, y1, x2, y2 in resultado.boxes.xyxy.cpu().numpy():
            centro = ((x1 + x2) / 2, (y1 + y2) / 2)
            base = ((x1 + x2) / 2, y2)
            # Zonas a ignorar: só o CENTRO da caixa conta. Com a base (os pés),
            # quem está sentado atrás de uma zona a ignorar desaparecia.
            if any(distancia(z, centro) >= 0 for z in ignorar):
                caixas.append(((x1, y1, x2, y2), (160, 160, 160), "", centro))   # reflexo...
                continue
            ponto = base if PONTO_MESA == "base" else centro
            mid = mesa_da_pessoa(mesas, ponto)
            if mid is not None:
                contagem[mid] += 1
                caixas.append(((x1, y1, x2, y2), (0, 255, 255), f"M{mid}", ponto))
            else:
                caixas.append(((x1, y1, x2, y2), (255, 255, 0), "", ponto))

        eventos = []
        for mid, n in contagem.items():
            if estados[mid].atualizar(n):
                eventos.append(mid)

        ocupadas = [mid for mid, h in estados.items() if h.ocupada]
        com_pessoas = " ".join(f"{mid}:{n}" for mid, n in contagem.items() if n)
        print(f"{nome}  ocupadas {len(ocupadas)}/{len(mesas)} {ocupadas}"
              f"  | pessoas por mesa: {com_pessoas or '-'}")

        for mid in eventos:
            h = estados[mid]
            evento = {"ts": int(time.time()), "pessoas": h.pessoas(), "ocupada": h.ocupada}
            print(f"EVENTO smarttable/mesa/{mid}/ocupacao {json.dumps(evento)}")

        if args.mostrar:
            desenhar(img, mesas, ignorar, estados, caixas, len(ocupadas), len(mesas))
            cv2.imshow("Ocupacao SmartTable", img)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break

    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
