# Interfaces entre as partes

Contrato entre a câmara, a visão, as regras e o dashboard. **Proposta inicial, a combinar pelo grupo na primeira semana.** Qualquer alteração é feita por Pull Request e avisada às outras pessoas.

## Regras gerais

- Todas as mensagens MQTT são JSON, em UTF-8.
- Tempos em segundos desde 1970 (Unix), no campo `ts`.
- Identificadores: câmara `1`; mesas `1`, `2`, `3`… conforme o `vision/zonas.json` (decisão de 2026-12-07: várias mesas por câmara).
- Nos tópicos, `{id}` é o número da mesa: `smarttable/mesa/{id}/ocupacao`, etc.
- Broker: Mosquitto no PC, porta 1883 (dispositivos) e porta 9001 por WebSockets (dashboard). Sem acesso anónimo: utilizador `smarttable`, password partilhada em privado (nunca no repositório). Configuração e instruções em `backend/README.md`.

## Tópicos MQTT

| Tópico | Publica | Consome | Frequência | Mensagem |
| --- | --- | --- | --- | --- |
| `smarttable/cam/1/status` | Firmware da câmara (A + B) | Regras (B), dashboard (A) | A cada 10 s | `{"uptime_s":120,"rssi":-55,"heap":180000}` |
| `smarttable/mesa/{id}/ocupacao` | Visão (C) | Regras (B) | Quando o estado dessa mesa muda | `{"ts":1731770000,"pessoas":2,"ocupada":true}` |
| `smarttable/mesa/{id}/estado` | Regras (B) | Dashboard (A) | Quando o estado dessa mesa muda; **com retain** | `{"ts":1731770000,"estado":"ocupada","desde":1731770000}` |
| `smarttable/alertas` | Regras (B) | Dashboard (A) | Quando ocorre | `{"ts":1731770030,"tipo":"camara_offline","cam":1}` |

Sem atendimento (decisão de 2026-12-09): o botão "atendido" e o tópico `smarttable/mesa/{id}/atendido` foram retirados.

**Retain no estado:** o broker guarda a última mensagem de cada `smarttable/mesa/{id}/estado` e entrega-a logo a quem subscreve. O dashboard, ao abrir ou recarregar, recebe o estado atual de todas as mesas sem esperar pela próxima mudança. Se o broker reiniciar, as regras voltam a publicar os estados quando religam.

`desde` é o instante em que a mesa entrou no estado atual: o tempo de ocupação é `agora - desde`.

## Ficheiro de zonas (`vision/zonas.json`)

Criado com `vision/zonas.py`. Só coordenadas, em píxeis da imagem da câmara:

```json
{
  "largura": 640, "altura": 480,
  "mesas": [
    {"id": 1, "poligono": [[120,95], [360,90], [360,105], [125,100]]},
    {"id": 2, "poligono": [[60,125], [360,150], [375,205], [30,165]]}
  ],
  "ignorar": [[[475,25], [500,25], [500,180], [475,180]]]
}
```

O `ocupacao.py` ainda aceita o formato antigo de uma mesa (`"mesa": [...]`), lido como mesa 1.

Valores possíveis de `estado`: `livre`, `ocupada`.

Valores possíveis de `tipo` de alerta (com o campo `cam`, o ID da câmara):

- `camara_offline`: a câmara não envia heartbeat há 30 s (ou nunca chegou a ligar desde que as regras arrancaram). Enviado uma vez.
- `camara_online`: a câmara voltou a enviar heartbeat depois de um `camara_offline`.

## HTTP da câmara

| Pedido | Resposta |
| --- | --- |
| `GET /` | Texto com a lista de endereços |
| `GET /capture` | Imagem JPEG 640x480 tirada no momento |
| `GET /status` | `{"cam_id":1,"uptime_s":42,"rssi":-55,"heap":180000,"psram":4000000}` |
| `GET /config` | Página de configuração (Tarefa 1.5, por fazer) |

## HTTP do histórico (backend, Pessoa B)

API só de leitura no PC, porta **8000** (`http://<IP_DO_PC>:8000`), com CORS aberto para o dashboard. Detalhes e erros em `backend/README.md`; documentação interativa em `/docs`.

| Pedido | Resposta |
| --- | --- |
| `GET /mesas` | `[{"mesa":1,"estado":"ocupada","desde":1731770000}]` |
| `GET /eventos?mesa=1&limite=50` | `[{"id":5,"ts":1731770600,"tipo":"estado","mesa":1,"cam":null,"valor":"livre"}]` (`tipo`: `estado` ou `alerta`; nos alertas vem `cam` e `valor` é `camara_offline`/`camara_online`) |
| `GET /mesas/{id}/ocupacoes?limite=50` | `[{"inicio":1731770000,"fim":1731770600,"duracao_s":600}]` (período em curso: `"fim": null`) |

O estado em tempo real continua a vir por MQTT (`smarttable/mesa/{id}/estado`); a API serve para o histórico e as durações.
