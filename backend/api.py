"""API do histórico (Fase 6): FastAPI, só leitura.

Lê a base de dados que as regras (regras.py) vão preenchendo. Nenhuma imagem
é guardada nem devolvida.

Uso (a partir da pasta backend, com o .venv ativo):
  python api.py [--porta 8000] [--bd smarttable.db]

Documentação interativa em http://<IP_DO_PC>:8000/docs

Pedidos:
  GET /mesas                          estado atual de cada mesa
  GET /eventos?mesa=1&limite=50       últimos eventos (mais recentes primeiro)
  GET /mesas/{id}/ocupacoes?limite=50 períodos em que a mesa esteve ocupada

Erros: 404 se a mesa não tiver eventos; 422 se um parâmetro for inválido
(ex.: mesa 0 ou "abc", limite fora de 1..1000).
"""
import argparse
import time
from contextlib import closing

from fastapi import FastAPI, HTTPException, Path, Query
from fastapi.middleware.cors import CORSMiddleware

import historico

app = FastAPI(title="SmartTable AI — histórico",
              description="Eventos das mesas e da câmara. Só leitura; sem imagens.")

# O dashboard (Pessoa A) corre noutra origem (ficheiro ou outro servidor):
# sem isto o browser bloqueia os pedidos. Só há pedidos GET e a API só está
# acessível na rede local.
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"])

app.state.bd = historico.BD_POR_DEFEITO


def ligacao():
    """Uma ligação por pedido: simples e seguro com vários pedidos ao mesmo tempo."""
    return closing(historico.abrir(app.state.bd))


@app.get("/mesas")
def listar_mesas():
    """Estado atual de cada mesa (livre/ocupada) e desde quando."""
    with ligacao() as con:
        return historico.mesas(con)


@app.get("/eventos")
def listar_eventos(mesa: int | None = Query(None, ge=1),
                   limite: int = Query(50, ge=1, le=1000)):
    """Últimos eventos: mudanças de estado das mesas e alertas da câmara."""
    with ligacao() as con:
        return historico.eventos(con, mesa, limite)


@app.get("/mesas/{mesa}/ocupacoes")
def listar_ocupacoes(mesa: int = Path(ge=1), limite: int = Query(50, ge=1, le=1000)):
    """Períodos em que a mesa esteve ocupada (o período em curso tem fim null)."""
    with ligacao() as con:
        if not historico.existe_mesa(con, mesa):
            raise HTTPException(404, f"Não há eventos da mesa {mesa}")
        return historico.ocupacoes(con, mesa, time.time(), limite)


def main():
    import uvicorn
    parser = argparse.ArgumentParser(description="API do histórico do SmartTable")
    parser.add_argument("--porta", type=int, default=8000)
    parser.add_argument("--bd", default=str(historico.BD_POR_DEFEITO))
    args = parser.parse_args()
    app.state.bd = args.bd
    # 0.0.0.0: aceita pedidos do tablet no hotspot (com a porta aberta na firewall)
    uvicorn.run(app, host="0.0.0.0", port=args.porta)


if __name__ == "__main__":
    main()
