# Interfaces entre as partes

Contrato entre a câmara, a visão, as regras e o dashboard. **Proposta inicial, a combinar pelo grupo na primeira semana.** Qualquer alteração é feita por Pull Request e avisada às outras pessoas.

## Regras gerais

- Todas as mensagens MQTT são JSON, em UTF-8.
- Tempos em segundos desde 1970 (Unix), no campo `ts`.
- Identificadores: câmara `1`, mesa `1` (o protótipo tem uma de cada).
- Broker: Mosquitto no PC, porta 1883 (dispositivos) e porta WebSockets para o dashboard (a definir pela Pessoa B), com utilizador e password.

## Tópicos MQTT

| Tópico | Publica | Consome | Frequência | Mensagem |
| --- | --- | --- | --- | --- |
| `smarttable/cam/1/status` | Firmware da câmara (A + B) | Regras (B), dashboard (A) | A cada 10 s | `{"uptime_s":120,"rssi":-55,"heap":180000}` |
| `smarttable/mesa/1/atendido` | Botão (B) | Regras (B) | Em cada toque | `{"ts":1731770000}` |
| `smarttable/mesa/1/ocupacao` | Visão (C) | Regras (B) | Quando o estado muda | `{"ts":1731770000,"pessoas":2,"ocupada":true}` |
| `smarttable/mesa/1/estado` | Regras (B) | Dashboard (A) | Quando o estado muda | `{"ts":1731770000,"estado":"a_espera","desde":1731769700}` |
| `smarttable/alertas` | Regras (B) | Dashboard (A) | Quando ocorre | `{"ts":1731770000,"mesa":1,"tipo":"sem_atendimento"}` |

Valores possíveis de `estado`: `livre`, `a_espera`, `atendida`.

Valores possíveis de `tipo` de alerta: `sem_atendimento`, `camara_offline`.

## HTTP da câmara

| Pedido | Resposta |
| --- | --- |
| `GET /` | Texto com a lista de endereços |
| `GET /capture` | Imagem JPEG 640x480 tirada no momento |
| `GET /status` | `{"uptime_s":42,"rssi":-55,"heap":180000,"psram":4000000}` |
| `GET /config` | Página de configuração (Tarefa 1.5, por fazer) |
