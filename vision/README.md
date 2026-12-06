# Visão (Pessoa C)

Deteção de pessoas com YOLO nano e ocupação da mesa. Ver `docs/PLANO.md`, Fases 3 e 4.

As imagens de teste ficam em `vision/dados/`, que não vai para o GitHub (RGPD).

## Instalar

```
cd vision
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Na primeira execução, o Ultralytics descarrega o modelo `yolo26n.pt` (o `.gitignore` não o deixa entrar no repositório).

## 1. Marcar as zonas

Com a câmara já fixa na posição final:

```
python zonas.py <IP_DA_CAMARA>
```

- O primeiro polígono é a **mesa**: clicar nos cantos e carregar em **N**.
- Os seguintes são zonas a **ignorar** (espelhos, vidros, cartazes): clicar nos cantos e carregar em **N** para cada uma.
- **S** grava `zonas.json`; **R** apaga o polígono atual; **Q** sai sem gravar.

O `zonas.json` só tem coordenadas, sem imagens. Se a câmara mudar de posição ou de zoom, é preciso marcar as zonas de novo.

## 2. Ocupação

```
python ocupacao.py <IP_DA_CAMARA> --mostrar
```

Pede uma captura por segundo a `/capture`, conta as pessoas dentro da zona da mesa (com uma margem à volta, porque quem está sentado fica ao lado da mesa) e aplica histerese:

- **ocupada** após 3 capturas seguidas com pessoas;
- **livre** após 5 capturas seguidas sem pessoas;
- as capturas falhadas não contam.

Quando o estado muda, escreve no terminal o evento no formato de `smarttable/mesa/1/ocupacao` (`docs/interfaces.md`). O envio por MQTT entra quando o broker da Pessoa B estiver pronto.

`--mostrar` abre uma janela com as deteções (amarelo: na mesa; azul: fora; cinzento: ignorada). Nada é gravado em disco.

Para testar com imagens gravadas (por exemplo, os cenários da Fase 3):

```
python ocupacao.py --imagens dados/cenario_2pessoas
```

Os parâmetros (confiança, número de capturas da histerese, margem) estão no topo de `ocupacao.py`.

