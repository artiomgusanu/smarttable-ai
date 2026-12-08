// SmartTable AI — configuração persistente na EEPROM (Tarefa 1.4)
//
// O ESP32 não tem EEPROM física: a biblioteca EEPROM.h emula-a na memória
// flash. A flash aguenta um número limitado de escritas, por isso só se
// escreve quando a configuração muda (configGravar compara antes de gravar).
//
// Comandos pelo Monitor Série (115200, fim de linha "Nova linha"):
//   show                    mostra a configuração atual
//   set <campo> <valor>     altera um campo em memória (ainda não grava)
//   save                    grava na EEPROM (só se houver alterações)
//   reset                   reinicia a placa
//   defaults                repõe os valores por defeito e grava
// Campos: ssid, pass, broker, porta, camid, vflip, hmirror
#pragma once
#include <EEPROM.h>
#include "secrets.h"

// Identifica uma EEPROM já configurada. Mudar o número se a struct mudar,
// para a placa não ler dados com o formato antigo.
#define CONFIG_MAGIC 0x53543031UL   // "ST01"

struct Config {
  uint32_t magic;
  char     ssid[33];       // até 32 caracteres
  char     pass[65];       // até 64 caracteres
  char     broker[40];     // IP do broker MQTT (Pessoa B); vazio = por definir
  uint16_t brokerPorta;
  uint8_t  camId;
  uint8_t  vflip;          // orientação da câmara (confirmada: vflip=1, hmirror=0)
  uint8_t  hmirror;
};

Config cfg;

void configPorDefeito() {
  memset(&cfg, 0, sizeof(cfg));
  cfg.magic = CONFIG_MAGIC;
  strncpy(cfg.ssid, WIFI_SSID, sizeof(cfg.ssid) - 1);
  strncpy(cfg.pass, WIFI_PASS, sizeof(cfg.pass) - 1);
  cfg.brokerPorta = 1883;
  cfg.camId   = 1;
  cfg.vflip   = 1;
  cfg.hmirror = 0;
}

bool configGravar() {
  Config gravada;
  EEPROM.get(0, gravada);
  if (memcmp(&gravada, &cfg, sizeof(Config)) == 0) {
    Serial.println("[EEPROM] Sem alterações: nada escrito.");
    return false;
  }
  EEPROM.put(0, cfg);
  bool ok = EEPROM.commit();
  Serial.println(ok ? "[EEPROM] Configuração gravada." : "[EEPROM] ERRO ao gravar.");
  return ok;
}

void configCarregar() {
  EEPROM.begin(sizeof(Config));
  EEPROM.get(0, cfg);
  if (cfg.magic != CONFIG_MAGIC) {
    Serial.println("[EEPROM] Vazia ou com formato antigo: a usar os valores por defeito.");
    configPorDefeito();
    configGravar();
  } else {
    // Garante que os textos terminam, mesmo que a EEPROM esteja corrompida
    cfg.ssid[sizeof(cfg.ssid) - 1]     = '\0';
    cfg.pass[sizeof(cfg.pass) - 1]     = '\0';
    cfg.broker[sizeof(cfg.broker) - 1] = '\0';
    Serial.println("[EEPROM] Configuração carregada.");
  }
}

void configMostrar() {
  Serial.printf("[CONFIG] ssid=%s | pass=%s | broker=%s:%u | cam_id=%u | vflip=%u | hmirror=%u\n",
                cfg.ssid, strlen(cfg.pass) ? "****" : "(vazia)",
                strlen(cfg.broker) ? cfg.broker : "(por definir)", cfg.brokerPorta,
                cfg.camId, cfg.vflip, cfg.hmirror);
}

void configComandoSerie() {
  if (!Serial.available()) return;
  String linha = Serial.readStringUntil('\n');
  linha.trim();
  if (linha.length() == 0) return;

  if (linha == "show")     { configMostrar(); return; }
  if (linha == "save")     { configGravar();  return; }
  if (linha == "defaults") { configPorDefeito(); configGravar(); configMostrar(); return; }
  if (linha == "reset")    { Serial.println("A reiniciar..."); delay(200); ESP.restart(); }

  if (linha.startsWith("set ")) {
    int espaco = linha.indexOf(' ', 4);
    if (espaco < 0) { Serial.println("Uso: set <campo> <valor>"); return; }
    String campo = linha.substring(4, espaco);
    String valor = linha.substring(espaco + 1);   // pode ter espaços (ex.: SSID)

    if      (campo == "ssid")    valor.toCharArray(cfg.ssid, sizeof(cfg.ssid));
    else if (campo == "pass")    valor.toCharArray(cfg.pass, sizeof(cfg.pass));
    else if (campo == "broker")  valor.toCharArray(cfg.broker, sizeof(cfg.broker));
    else if (campo == "porta")   cfg.brokerPorta = valor.toInt();
    else if (campo == "camid")   cfg.camId   = valor.toInt();
    else if (campo == "vflip")   cfg.vflip   = valor.toInt() ? 1 : 0;
    else if (campo == "hmirror") cfg.hmirror = valor.toInt() ? 1 : 0;
    else {
      Serial.println("Campo desconhecido. Campos: ssid, pass, broker, porta, camid, vflip, hmirror");
      return;
    }
    Serial.println("Alterado em memória. Escreve 'save' para gravar na EEPROM.");
    configMostrar();
    return;
  }
  Serial.println("Comandos: show | set <campo> <valor> | save | reset | defaults");
}
