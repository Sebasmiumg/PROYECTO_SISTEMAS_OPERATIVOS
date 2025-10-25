#include <Servo.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>

// =============== CONFIG LCD ===============
#define LCD_ADDR 0x27
const bool LCD_USE_BACKLIGHT = true;

// =============== PINES SERVOS ===============
const int SERVO_ORG_PIN  = 8;   // Orgánico
const int SERVO_REC_PIN  = 9;   // Reciclable
const int SERVO_NREC_PIN = 10;  // No reciclable

// =============== ÁNGULOS ====================
// Ajusta estos si abren al revés o no alcanzan.
const int CLOSE_ORG  = 90;
const int OPEN_ORG   = 40;   // te funcionaba bien, lo dejamos

const int CLOSE_REC  = 90;
const int OPEN_REC   = 120;  // antes 140: rango más suave

const int CLOSE_NREC = 90;
const int OPEN_NREC  = 60;   // antes 40: rango más suave

// =============== TIEMPOS ====================
const unsigned long OPEN_TIME_MS = 600;
const unsigned long BETWEEN_MS   = 400;
const unsigned long COOLDOWN_MS  = 900;
// ===========================================

LiquidCrystal_I2C lcd(LCD_ADDR, 16, 2);
Servo sOrg, sRec, sNrec;

String rx = "";
bool nueva = false;
String lastCmd = "";
unsigned long lastMs = 0;

// ---------- Utilidades ----------
void lcdTitle(const char* a, const char* b = "") {
  lcd.clear();
  lcd.setCursor(0, 0); lcd.print(a);
  lcd.setCursor(0, 1); lcd.print(b);
}

void centerAll() {
  sOrg.write(CLOSE_ORG);
  sRec.write(CLOSE_REC);
  sNrec.write(CLOSE_NREC);
}

void moveOne(Servo &sv, int openAng, int closeAng, const char* name, int pin) {
  lcdTitle("CLASIFICADOR", name);
  Serial.print("MOVE -> "); Serial.print(name);
  Serial.print("  PIN="); Serial.print(pin);
  Serial.print("  OPEN="); Serial.print(openAng);
  Serial.print("  CLOSE="); Serial.println(closeAng);

  sv.write(openAng);
  delay(OPEN_TIME_MS);
  sv.write(closeAng);
  delay(BETWEEN_MS);
}

String norm(String s) {
  s.trim(); s.toUpperCase();
  s.replace("_", " ");
  s.replace("-", " ");
  while (s.indexOf("  ") != -1) s.replace("  ", " ");
  return s;
}

void doCmd(String cmd) {
  cmd = norm(cmd);
  unsigned long now = millis();

  // antirebote temporal
  if (cmd == lastCmd && (now - lastMs) < COOLDOWN_MS) {
    Serial.print("SKIP: "); Serial.println(cmd);
    return;
  }

  if (cmd == "ORGANICO" || cmd == "O") {
    moveOne(sOrg, OPEN_ORG, CLOSE_ORG, "-> ORGANICO", SERVO_ORG_PIN);
  } else if (cmd == "RECICLABLE" || cmd == "R") {
    moveOne(sRec, OPEN_REC, CLOSE_REC, "-> RECICLABLE", SERVO_REC_PIN);
  } else if (cmd == "NO RECICLABLE" || cmd == "N") {
    moveOne(sNrec, OPEN_NREC, CLOSE_NREC, "-> NO RECICLABLE", SERVO_NREC_PIN);
  } else if (cmd == "CENTER") {
    centerAll();
    lcdTitle("CLASIFICADOR", "CENTRADO");
    Serial.println("OK:CENTER");
  } else if (cmd == "TEST") {
    // ciclo de prueba
    moveOne(sOrg, OPEN_ORG, CLOSE_ORG, "TEST ORGANICO", SERVO_ORG_PIN);
    moveOne(sRec, OPEN_REC, CLOSE_REC, "TEST RECICLABLE", SERVO_REC_PIN);
    moveOne(sNrec, OPEN_NREC, CLOSE_NREC, "TEST NO RECIC.", SERVO_NREC_PIN);
    Serial.println("OK:TEST");
  } else if (cmd == "PING") {
    Serial.println("PONG");
    return;
  } else {
    lcdTitle("CMD desconocido", cmd.c_str());
    Serial.print("ERR: "); Serial.println(cmd);
    return;
  }

  centerAll();
  lcdTitle("Esperando orden");
  lastCmd = cmd;
  lastMs  = now;
}

// ---------- Setup / Loop ----------
void setup() {
  Wire.begin();
  lcd.init();
  if (LCD_USE_BACKLIGHT) lcd.backlight(); else lcd.noBacklight();
  lcdTitle("CLASIFICADOR", "Iniciando...");

  Serial.begin(9600); // Debe coincidir con Python

  // Adjunta con rango extendido en microsegundos (mejor compatibilidad)
  sOrg.attach(SERVO_ORG_PIN, 500, 2500);
  sRec.attach(SERVO_REC_PIN, 500, 2500);
  sNrec.attach(SERVO_NREC_PIN, 500, 2500);

  centerAll();
  delay(800);
  lcdTitle("Listo", "Esperando orden");
  Serial.println("READY");

  // Autotest al iniciar: ayuda a verificar cableado y ángulos
  doCmd("TEST");
}

void loop() {
  // Lee línea terminada en '\n'
  while (Serial.available() > 0) {
    char c = Serial.read();
    if (c == '\n') {        // fin de comando
      nueva = true;
      break;
    } else if (c != '\r') {
      rx += c;
      if (rx.length() > 64) {   // seguridad si no llega '\n'
        nueva = true;
        break;
      }
    }
  }

  if (nueva) {
    rx.trim();
    if (rx.length() > 0) {
      Serial.print("RX: "); Serial.println(rx);
      doCmd(rx);
    }
    rx = "";
    nueva = false;
  }
}