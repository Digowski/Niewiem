/*
 * FISHBOT ARDUINO FIRMWARE v1.0
 * Pro Micro ATmega32U4 (Arduino Leonardo)
 * 
 * Emuluje mysz + klawiaturę przez USB (HID)
 * Komunikacja Serial: 9600 baud
 * 
 * KOMENDY (przez Serial):
 * - MOVE x y          → Przesuń mysz do (x, y)
 * - CLICK LEFT        → Klik lewy
 * - CLICK RIGHT       → Klik prawy
 * - DOWN LEFT         → Przytrzymaj lewy
 * - UP LEFT           → Puść lewy
 * - DOWN RIGHT        → Przytrzymaj prawy
 * - UP RIGHT          → Puść prawy
 * - KEY SPACE         → Naciśnij SPACJĘ
 * - KEY ENTER         → Naciśnij ENTER
 * - KEY x             → Naciśnij znak 'x'
 * - PING              → Odpowiedź PONG (test połączenia)
 */

#include <Mouse.h>
#include <Keyboard.h>

// Rozdzielczość ekranu (domyślnie Full HD)
const int SCREEN_WIDTH = 1920;
const int SCREEN_HEIGHT = 1080;

// Obecna pozycja myszy (śledzona programowo)
int currentX = SCREEN_WIDTH / 2;
int currentY = SCREEN_HEIGHT / 2;

// Buffer dla komend Serial
String inputBuffer = "";

void setup() {
  // Inicjalizacja Serial
  Serial.begin(9600);
  
  // Inicjalizacja USB HID (mysz + klawiatura)
  Mouse.begin();
  Keyboard.begin();
  
  // Centrum ekranu na start
  currentX = SCREEN_WIDTH / 2;
  currentY = SCREEN_HEIGHT / 2;
  
  // Sygnał gotowości
  delay(1000);
  Serial.println("FISHBOT_READY");
}

void loop() {
  // Odczytuj komendy z Serial
  while (Serial.available() > 0) {
    char inChar = (char)Serial.read();
    
    if (inChar == '\n') {
      // Koniec komendy - wykonaj
      processCommand(inputBuffer);
      inputBuffer = "";
    } else {
      // Buduj komendę
      inputBuffer += inChar;
    }
  }
}

void processCommand(String cmd) {
  cmd.trim(); // Usuń białe znaki
  
  if (cmd.length() == 0) return;
  
  // === PING (test połączenia) ===
  if (cmd == "PING") {
    Serial.println("PONG");
    return;
  }
  
  // === MOVE x y (ruch myszy) ===
  if (cmd.startsWith("MOVE ")) {
    int spacePos = cmd.indexOf(' ', 5);
    if (spacePos > 0) {
      int targetX = cmd.substring(5, spacePos).toInt();
      int targetY = cmd.substring(spacePos + 1).toInt();
      
      moveMouse(targetX, targetY);
      Serial.println("OK");
    }
    return;
  }
  
  // === CLICK LEFT/RIGHT (klik) ===
  if (cmd == "CLICK LEFT") {
    Mouse.click(MOUSE_LEFT);
    Serial.println("OK");
    return;
  }
  
  if (cmd == "CLICK RIGHT") {
    Mouse.click(MOUSE_RIGHT);
    Serial.println("OK");
    return;
  }
  
  // === DOWN LEFT/RIGHT (przytrzymaj) ===
  if (cmd == "DOWN LEFT") {
    Mouse.press(MOUSE_LEFT);
    Serial.println("OK");
    return;
  }
  
  if (cmd == "DOWN RIGHT") {
    Mouse.press(MOUSE_RIGHT);
    Serial.println("OK");
    return;
  }
  
  // === UP LEFT/RIGHT (puść) ===
  if (cmd == "UP LEFT") {
    Mouse.release(MOUSE_LEFT);
    Serial.println("OK");
    return;
  }
  
  if (cmd == "UP RIGHT") {
    Mouse.release(MOUSE_RIGHT);
    Serial.println("OK");
    return;
  }
  
  // === KEY (naciśnij klawisz) ===
  if (cmd.startsWith("KEY ")) {
    String key = cmd.substring(4);
    key.trim();
    
    if (key == "SPACE") {
      Keyboard.press(' ');
      delay(100);
      Keyboard.release(' ');
      Serial.println("OK");
    } 
    else if (key == "ENTER") {
      Keyboard.press(KEY_RETURN);
      delay(100);
      Keyboard.release(KEY_RETURN);
      Serial.println("OK");
    }
    else if (key.length() == 1) {
      // Pojedynczy znak
      char c = key.charAt(0);
      Keyboard.press(c);
      delay(100);
      Keyboard.release(c);
      Serial.println("OK");
    }
    return;
  }
  
  // Nieznana komenda
  Serial.println("ERROR");
}

void moveMouse(int targetX, int targetY) {
  // Ogranicz do rozdzielczości ekranu
  targetX = constrain(targetX, 0, SCREEN_WIDTH - 1);
  targetY = constrain(targetY, 0, SCREEN_HEIGHT - 1);
  
  // Oblicz deltę (ruch względny)
  int deltaX = targetX - currentX;
  int deltaY = targetY - currentY;
  
  // Podziel na kroki (max ±127 na raz - limit Mouse.move())
  int steps = max(abs(deltaX), abs(deltaY)) / 127 + 1;
  
  for (int i = 0; i < steps; i++) {
    int moveX = deltaX / steps;
    int moveY = deltaY / steps;
    
    // Ogranicz do ±127 (zakres int8_t)
    moveX = constrain(moveX, -127, 127);
    moveY = constrain(moveY, -127, 127);
    
    Mouse.move(moveX, moveY);
    
    // Aktualizuj śledzoną pozycję
    currentX += moveX;
    currentY += moveY;
    
    delay(1); // Mikro-delay dla płynności
  }
  
  // Korekta końcowa (na wypadek zaokrągleń)
  currentX = targetX;
  currentY = targetY;
}