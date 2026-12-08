// SmartTable AI — firmware da ESP32-CAM (AI-Thinker)
// Tarefa 1.3: câmara + Wi-Fi + WebServer com /, /capture e /status.
// Próximas tarefas: EEPROM (1.4), página /config (1.5), MQTT (Fase 2).

#include "esp_camera.h"
#include <WiFi.h>
#include <WebServer.h>
#include "config.h"    // configuração na EEPROM (usa o secrets.h para os valores por defeito)

WebServer server(80);
unsigned long ultimaTelemetria = 0;

// Pinos da placa AI-Thinker ESP32-CAM
bool iniciarCamera() {
  camera_config_t c = {};
  c.ledc_channel = LEDC_CHANNEL_0;
  c.ledc_timer   = LEDC_TIMER_0;
  c.pin_d0 = 5;  c.pin_d1 = 18; c.pin_d2 = 19; c.pin_d3 = 21;
  c.pin_d4 = 36; c.pin_d5 = 39; c.pin_d6 = 34; c.pin_d7 = 35;
  c.pin_xclk = 0;  c.pin_pclk = 22; c.pin_vsync = 25; c.pin_href = 23;
  c.pin_sccb_sda = 26; c.pin_sccb_scl = 27;
  c.pin_pwdn = 32; c.pin_reset = -1;
  c.xclk_freq_hz = 20000000;
  c.pixel_format = PIXFORMAT_JPEG;
  c.frame_size   = FRAMESIZE_VGA;       // 640x480
  c.jpeg_quality = 12;                  // 10-63: menor = melhor qualidade
  c.fb_count     = 2;
  c.fb_location  = CAMERA_FB_IN_PSRAM;
  c.grab_mode    = CAMERA_GRAB_LATEST;  // entrega sempre a imagem mais recente
  esp_err_t err = esp_camera_init(&c);
  if (err != ESP_OK) {
    Serial.printf("Erro ao iniciar a camera: 0x%x\n", err);
    return false;
  }

  // Orientação confirmada em 2026-11-29 (teste com texto)
  sensor_t* s = esp_camera_sensor_get();
  s->set_vflip(s, cfg.vflip);       // orientação guardada na EEPROM
  s->set_hmirror(s, cfg.hmirror);

  return true;
}

void handleCapture() {
  camera_fb_t* fb = esp_camera_fb_get();
  if (!fb) {
    server.send(503, "text/plain", "Falha na captura");
    return;
  }
  server.setContentLength(fb->len);
  server.send(200, "image/jpeg", "");
  server.sendContent((const char*)fb->buf, fb->len);
  esp_camera_fb_return(fb);
}

void handleStatus() {
  String json = "{\"cam_id\":"  + String(cfg.camId) +
                ",\"uptime_s\":" + String(millis() / 1000) +
                ",\"rssi\":"     + String(WiFi.RSSI()) +
                ",\"heap\":"     + String(ESP.getFreeHeap()) +
                ",\"psram\":"    + String(ESP.getFreePsram()) + "}";
  server.send(200, "application/json", json);
}

void setup() {
  Serial.begin(115200);
  delay(500);

  configCarregar();      // lê a EEPROM (ou grava os valores por defeito na 1.ª vez)
  configMostrar();

  if (!iniciarCamera()) {
    delay(5000);
    ESP.restart();
  }

  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  WiFi.begin(cfg.ssid, cfg.pass);
  Serial.printf("A ligar ao Wi-Fi \"%s\"", cfg.ssid);
  unsigned long t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < 30000) {   // máximo 30 s
    delay(500);
    Serial.print(".");
  }
  if (WiFi.status() == WL_CONNECTED) {
    Serial.printf("\nLigado. IP: %s\n", WiFi.localIP().toString().c_str());
  } else {
    // Não bloqueia: os comandos série continuam a funcionar para corrigir a rede
    Serial.println("\nSem Wi-Fi ao fim de 30 s. Corrige com: set ssid ... | set pass ... | save | reset");
  }

  server.on("/", []() {
    server.send(200, "text/plain", "SmartTable CAM\n/capture -> foto\n/status  -> estado");
  });
  server.on("/capture", handleCapture);
  server.on("/status", handleStatus);
  server.begin();
}

void loop() {
  configComandoSerie();   // show | set | save | reset | defaults
  server.handleClient();

  if (millis() - ultimaTelemetria > 30000) {
    ultimaTelemetria = millis();
    Serial.printf("[%lu s] RSSI: %d dBm | heap: %u | PSRAM: %u\n",
                  millis() / 1000, WiFi.RSSI(), ESP.getFreeHeap(), ESP.getFreePsram());
  }
}
