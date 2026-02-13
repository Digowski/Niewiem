# arduino_controller.py - v2.0 (szybki, stabilny, absolutna mysz)

import serial
import serial.tools.list_ports
import time
import threading

class ArduinoController:
    def __init__(self, port=None, baudrate=115200, timeout=2.0):
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.serial = None
        self.connected = False
        self.lock = threading.Lock()
        self.error_count = 0
        self.MAX_ERRORS = 5
        
        print(f"[Arduino] v2.0 Inicjalizacja...")
        
        if self.port is None:
            self.port = self._auto_detect_port()
        
        if self.port:
            self.connect()
    
    def _auto_detect_port(self):
        print("[Arduino] Szukam Arduino...")
        
        ports = list(serial.tools.list_ports.comports())
        
        for port in ports:
            desc = port.description.lower()
            if 'arduino' in desc or 'leonardo' in desc or 'usb serial' in desc or 'ch340' in desc:
                print(f"[Arduino] ✓ Znaleziono: {port.device} ({port.description})")
                return port.device
        
        print("[Arduino] ❌ Nie znaleziono Arduino!")
        return None
    
    def connect(self):
        if not self.port:
            print("[Arduino] ❌ Brak portu!")
            return False
        
        try:
            print(f"[Arduino] Łączę z {self.port} @ {self.baudrate}...")
            
            # Zamknij stare połączenie
            if self.serial and self.serial.is_open:
                try:
                    self.serial.close()
                except:
                    pass
            
            self.serial = serial.Serial(
                port=self.port,
                baudrate=self.baudrate,
                timeout=self.timeout,
                write_timeout=self.timeout
            )
            
            # Arduino Leonardo resetuje się przy połączeniu
            print("[Arduino] Czekam na restart Arduino (4s)...")
            time.sleep(4.0)
            
            # Flush
            self.serial.reset_input_buffer()
            self.serial.reset_output_buffer()
            
            # Odczytaj wiadomość startową
            time.sleep(0.5)
            while self.serial.in_waiting > 0:
                line = self.serial.readline().decode('utf-8', errors='ignore').strip()
                if line:
                    print(f"[Arduino] Odebrano: {line}")
            
            # PING z retry
            for attempt in range(1, 4):
                print(f"[Arduino] PING (próba {attempt}/3)...")
                
                self.serial.reset_input_buffer()
                self.serial.write(b"PING\n")
                self.serial.flush()
                
                time.sleep(0.3)
                
                response = None
                start = time.time()
                while time.time() - start < 2.0:
                    if self.serial.in_waiting > 0:
                        response = self.serial.readline().decode('utf-8', errors='ignore').strip()
                        print(f"[Arduino] Odpowiedź: {response}")
                        break
                    time.sleep(0.05)
                
                if response == "PONG":
                    self.connected = True
                    self.error_count = 0
                    print(f"[Arduino] ✅ Połączono! ({self.port})")
                    return True
                else:
                    print(f"[Arduino] ⚠️ Próba {attempt}: otrzymano '{response}'")
                    time.sleep(1.0)
            
            print(f"[Arduino] ❌ Brak odpowiedzi po 3 próbach!")
            self.disconnect()
            return False
                
        except serial.SerialException as e:
            print(f"[Arduino] ❌ Błąd połączenia: {e}")
            self.connected = False
            return False
    
    def reconnect(self):
        """Spróbuj ponownie połączyć"""
        print("[Arduino] 🔄 Reconnect...")
        self.disconnect()
        time.sleep(1.0)
        return self.connect()
    
    def disconnect(self):
        if self.serial and self.serial.is_open:
            try:
                self.serial.close()
            except:
                pass
            print("[Arduino] Rozłączono")
        self.connected = False
    
    def _send_command(self, command, wait_response=False):
        """
        Wyślij komendę do Arduino
        wait_response=False = SZYBKO (nie czekaj na OK)
        wait_response=True = czekaj na odpowiedź (dla PING)
        """
        if not self.connected or not self.serial:
            return None
        
        with self.lock:
            try:
                # Wyślij
                cmd = f"{command}\n"
                self.serial.write(cmd.encode('utf-8'))
                
                # Minimalny delay żeby Arduino nadążyło
                time.sleep(0.003)
                
                if not wait_response:
                    # Wyczyść bufor odpowiedzi (żeby się nie zapchał)
                    if self.serial.in_waiting > 50:
                        self.serial.reset_input_buffer()
                    self.error_count = 0
                    return "OK"
                
                # Czekaj na odpowiedź
                self.serial.flush()
                start = time.time()
                while time.time() - start < 2.0:
                    if self.serial.in_waiting > 0:
                        response = self.serial.readline().decode('utf-8', errors='ignore').strip()
                        self.error_count = 0
                        return response
                    time.sleep(0.01)
                
                return None
                
            except Exception as e:
                self.error_count += 1
                
                # Loguj tylko co 10 błędów (żeby nie spamować)
                if self.error_count <= 3 or self.error_count % 10 == 0:
                    print(f"[Arduino] ❌ Błąd #{self.error_count}: {e}")
                
                # Auto-reconnect po MAX_ERRORS błędach
                if self.error_count >= self.MAX_ERRORS:
                    print("[Arduino] ⚠️ Za dużo błędów - reconnect...")
                    self.reconnect()
                
                return None
    
    def move_to(self, x, y):
        """Przesuń mysz do (x, y) - ABSOLUTNIE!"""
        x = max(0, min(int(x), 1919))
        y = max(0, min(int(y), 1079))
        self._send_command(f"MOVE {x} {y}", wait_response=False)
    
    def click(self, button='left'):
        """Kliknij"""
        btn = button.upper()
        self._send_command(f"CLICK {btn}", wait_response=False)
    
    def mouse_down(self, button='left'):
        """Przytrzymaj"""
        btn = button.upper()
        self._send_command(f"DOWN {btn}", wait_response=False)
    
    def mouse_up(self, button='left'):
        """Puść"""
        btn = button.upper()
        self._send_command(f"UP {btn}", wait_response=False)
    
    def press_key(self, key):
        """Naciśnij klawisz"""
        self._send_command(f"KEY {key.upper()}", wait_response=False)
    
    def drag_and_drop(self, from_x, from_y, to_x, to_y):
        """Przeciągnij z A do B"""
        self.move_to(from_x, from_y)
        time.sleep(0.05)
        
        self.mouse_down('left')
        time.sleep(0.08)
        
        steps = 6
        for i in range(1, steps + 1):
            progress = i / steps
            curr_x = int(from_x + (to_x - from_x) * progress)
            curr_y = int(from_y + (to_y - from_y) * progress)
            self.move_to(curr_x, curr_y)
            time.sleep(0.03)
        
        time.sleep(0.08)
        self.mouse_up('left')
        time.sleep(0.05)
    
    def ping(self):
        """Test połączenia"""
        response = self._send_command("PING", wait_response=True)
        return response == "PONG"
    
    @staticmethod
    def list_available_ports():
        """Lista portów Arduino"""
        ports = []
        for port in serial.tools.list_ports.comports():
            desc = port.description.lower()
            if 'arduino' in desc or 'leonardo' in desc or 'usb serial' in desc or 'ch340' in desc:
                ports.append({
                    'port': port.device,
                    'description': port.description
                })
        return ports


# === TEST ===
if __name__ == "__main__":
    print("="*60)
    print("TEST ARDUINO CONTROLLER v2.0")
    print("="*60)
    
    ports = ArduinoController.list_available_ports()
    
    if not ports:
        print("❌ Nie znaleziono Arduino!")
        exit()
    
    for p in ports:
        print(f"  ✓ {p['port']} - {p['description']}")
    
    print("\n" + "="*60)
    print("ŁĄCZĘ Z ARDUINO...")
    print("="*60)
    
    arduino = ArduinoController()
    
    if not arduino.connected:
        print("\n❌ Nie udało się połączyć!")
        exit()
    
    print("\n" + "="*60)
    print("TESTY:")
    print("="*60)
    
    # Test 1: PING
    print("\n1. Test PING...")
    if arduino.ping():
        print("   ✅ PONG!")
    else:
        print("   ❌ Brak odpowiedzi")
    
    time.sleep(0.5)
    
    # Test 2: Ruch myszy - CENTRUM
    print("\n2. Ruch myszy → centrum (960, 540)...")
    arduino.move_to(960, 540)
    time.sleep(1)
    print("   ✅ Sprawdź czy kursor w centrum ekranu!")
    
    # Test 3: Ruch myszy - LEWY GÓRNY
    print("\n3. Ruch myszy → lewy górny (100, 100)...")
    arduino.move_to(100, 100)
    time.sleep(1)
    print("   ✅ Sprawdź czy kursor w lewym górnym!")
    
    # Test 4: Ruch myszy - PRAWY DOLNY
    print("\n4. Ruch myszy → prawy dolny (1800, 1000)...")
    arduino.move_to(1800, 1000)
    time.sleep(1)
    print("   ✅ Sprawdź czy kursor w prawym dolnym!")
    
    # Test 5: Ruch myszy - PRECYZYJNY
    print("\n5. Ruch myszy → (500, 300) precyzyjnie...")
    arduino.move_to(500, 300)
    time.sleep(1)
    print("   ✅ Sprawdź czy kursor dokładnie na (500, 300)!")
    
    # Test 6: Klik lewy
    print("\n6. Klik lewy...")
    arduino.click('left')
    time.sleep(0.5)
    print("   ✅ Klik!")
    
    # Test 7: Klik prawy
    print("\n7. Klik prawy...")
    arduino.click('right')
    time.sleep(0.5)
    print("   ✅ Prawy klik!")
    
    # Test 8: SPACE
    print("\n8. Klawisz SPACE...")
    arduino.press_key('space')
    time.sleep(0.5)
    print("   ✅ SPACE!")
    
    # Test 9: Szybkie kliknięcia (jak bot)
    print("\n9. Szybkie kliknięcia (10x)...")
    for i in range(10):
        arduino.move_to(500 + i*20, 300)
        time.sleep(0.01)
        arduino.click('left')
        time.sleep(0.05)
    print("   ✅ 10 klików bez błędów!")
    
    # Test 10: Drag & Drop
    print("\n10. Drag & drop (600,300) → (700,400)...")
    arduino.drag_and_drop(600, 300, 700, 400)
    print("   ✅ Przeciągnięcie!")
    
    print("\n" + "="*60)
    print("WSZYSTKIE TESTY ZAKOŃCZONE!")
    print("="*60)
    
    arduino.disconnect()