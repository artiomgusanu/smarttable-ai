# Visão (Pessoa C)

Deteção de pessoas com YOLO nano e ocupação das mesas. Ver `docs/PLANO.md`, Fases 3 e 4.

As imagens de teste ficam em `vision/dados/`, que não vai para o GitHub (RGPD).

A margem à volta da mesa e as zonas a ignorar seguem a abordagem do projeto [TableVision](https://github.com/ahmaddii/TableVision) (ahmaddii), simplificada: sem pose, sem tracking e sem gravação de vídeo. O TableVision não tem licença publicada: a origem tem de ser citada também no relatório.

## Instalar (Windows, cmd)

```
cd vision
python -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements.txt
```

Na primeira execução, o Ultralytics descarrega o modelo `yolo26n.pt` (o `.gitignore` não o deixa entrar no repositório). Se o download falhar: `pip install -U ultralytics`.

## 1. Marcar as zonas

Com a câmara já fixa na posição final:

```
python zonas.py <IP_DA_CAMARA> --escala 2
```

| Tecla | Ação |
| --- | --- |
| clique | acrescenta um ponto ao polígono atual |
| **M** | fecha o polígono como **mesa** (ID automático: 1, 2, 3…, mostrado no centro) |
| **I** | fecha o polígono como zona a **ignorar** (espelhos, vidros, cartazes) |
| **Z** | desfaz o último polígono fechado |
| **R** | apaga o polígono que está a meio |
| **S** | grava `zonas.json` e sai |
| **Q** | sai sem gravar |

`--escala 2` amplia a janela para clicar com mais precisão (as coordenadas gravadas continuam em píxeis da imagem).

**Nunca marcar uma mesa como zona a ignorar:** as pessoas sentadas nela, e as das mesas atrás, deixariam de ser contadas.

O `zonas.json` só tem coordenadas, sem imagens. Se a câmara mudar de posição ou de zoom, é preciso marcar as zonas de novo.

## 2. Ocupação

```
python ocupacao.py <IP_DA_CAMARA> --mostrar
```

Pede uma captura por segundo a `/capture` e deteta as pessoas. Cada pessoa é atribuída a **uma só mesa**, a mais próxima dentro da margem, para não ser contada em duas mesas vizinhas. Para isso usa a **base da caixa** (o meio do lado de baixo): quem está sentado atrás de uma mesa, de frente para a câmara, tem as pernas tapadas e a caixa acaba no tampo dessa mesa. Por isso, a câmara deve ficar **à frente da sala, virada para as pessoas sentadas** (ver `PONTO_MESA` no topo de `ocupacao.py`). Cada mesa tem a sua histerese:

- **ocupada** após 3 capturas seguidas com pessoas;
- **livre** após 5 capturas seguidas sem pessoas;
- as capturas falhadas não contam.

Uma pessoa cujo **centro** cai numa zona a ignorar é descartada.

Quando o estado de uma mesa muda, escreve no terminal o evento no formato de `smarttable/mesa/{id}/ocupacao` (`docs/interfaces.md`). O envio por MQTT entra quando o broker da Pessoa B estiver pronto.

`--mostrar` abre uma janela com as deteções: mesas a verde (livre) ou vermelho (ocupada) com o ID; pessoas a amarelo com a mesa atribuída (`M3`), a azul se estão fora das mesas, a cinzento se foram ignoradas. Nada é gravado em disco.

Para testar com imagens gravadas (por exemplo, os cenários da Fase 3):

```
python ocupacao.py --imagens dados/cenario_2pessoas
```

Os parâmetros (confiança, número de capturas da histerese, margem) estão no topo de `ocupacao.py`.
