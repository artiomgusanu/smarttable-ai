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
| `smarttable/mesa/{id}/atendido` | Botão (B) | Regras (B) | Em cada toque | `{"ts":1731770000}` |
| `smarttable/mesa/{id}/ocupacao` | Visão (C) | Regras (B) | Quando o estado dessa mesa muda | `{"ts":1731770000,"pessoas":2,"ocupada":true}` |
| `smarttable/mesa/{id}/estado` | Regras (B) | Dashboard (A) | Quando o estado dessa mesa muda | `{"ts":1731770000,"estado":"a_espera","desde":1731769700}` |
| `smarttable/alertas` | Regras (B) | Dashboard (A) | Quando ocorre | `{"ts":1731770000,"mesa":1,"tipo":"sem_atendimento"}` |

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

Valores possíveis de `estado`: `livre`, `a_espera`, `atendida`.

Valores possíveis de `tipo` de alerta: `sem_atendimento`, `camara_offline`.

## HTTP da câmara

| Pedido | Resposta |
| --- | --- |
| `GET /` | Texto com a lista de endereços |
| `GET /capture` | Imagem JPEG 640x480 tirada no momento |
| `GET /status` | `{"cam_id":1,"uptime_s":42,"rssi":-55,"heap":180000,"psram":4000000}` |
| `GET /config` | Página de configuração (Tarefa 1.5, por fazer) |
