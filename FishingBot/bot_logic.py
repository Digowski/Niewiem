# bot_logic.py - v5.0 (shared Arduino + lock dla 2 kont)

import time
import threading
import winsound
import random
import numpy as np
import os
import json
from enum import Enum
from PIL import ImageGrab
from detection import FishDetector
from mouse_control import MouseController
from config import DELAYS, FISHING_TIMEOUT, TRASH_CHECK_INTERVAL

class BotState(Enum):
    IDLE = "Bezczynny"
    SCANNING_SLOTS = "Szukam robaków"
    EQUIPPING_BAIT = "Zakładanie robaka"
    CASTING = "Zarzucanie wędki"
    WAITING_WINDOW = "Czekam na okno"
    FISHING = "Łowienie ryby"
    CLICKING_FISH = "Klikanie w rybę"
    SKIPPING_ANIMATION = "Pomijanie animacji"
    CLEANING_EQ = "Czyszczenie EQ"
    NO_BAIT = "Brak robaków!"
    PAUSED = "Pauza"
    STOPPED = "Zatrzymany"
    GM_DETECTED = "GM WYKRYTY!"

class FishingBot:
    def __init__(self, calibration_data, status_callback=None, 
                 shared_arduino=None, shared_lock=None):
        self.cal = calibration_data
        self.detector = FishDetector(calibration_data)
        self.status_callback = status_callback
        
        # Tryb myszy
        mouse_mode_setting = self.cal.get('mouse_mode', 'system_mouse')
        if mouse_mode_setting == 'arduino':
            self.mouse_mode = 'arduino'
        else:
            self.mouse_mode = 'system'
        
        self.arduino_port = self.cal.get('arduino_port', None)
        
        # Utwórz MouseController z shared resources
        self.mouse = MouseController(
            calibration_data, 
            mode=self.mouse_mode, 
            arduino=shared_arduino,
            arduino_port=self.arduino_port,
            shared_lock=shared_lock
        )
        
        # Zapamiętaj shared resources
        self._shared_arduino = shared_arduino or (self.mouse.arduino if self.mouse_mode == 'arduino' else None)
        self._shared_lock = shared_lock
        
        self.state = BotState.IDLE
        self.is_running = False
        self.is_paused = False
        
        self.fish_click_delay = self.cal.get('fish_click_speed', 0.075)
        self.after_armor_delay = self.cal.get('after_armor_delay', 0.15)
        self.window_timeout = self.cal.get('window_timeout', 5.0)
        self.no_armor_wait = self.cal.get('no_armor_wait', 4.0)
        
        self.trash_enabled = self.cal.get('trash_enabled', False)
        self.kill_fish_enabled = self.cal.get('kill_fish_enabled', False)
        self.gm_detection = self.cal.get('gm_detection', False)
        
        self.account = self.cal.get('account', 1)
        
        print(f"[Bot K{self.account}] mode={self.mouse_mode}, trash={self.trash_enabled}, kill={self.kill_fish_enabled}, gm={self.gm_detection}")
        
        # GM
        self.gm_clean_area = None
        suffix = "" if self.account == 1 else "_2"
        gm_file = f'gm_clean_area{suffix}.npy'
        if self.gm_detection and os.path.exists(gm_file):
            try:
                self.gm_clean_area = np.load(gm_file)
            except:
                pass
        
        # Trash handler
        self.trash_handler = None
        eq_file = f'calibration_eq{suffix}.json'
        empty_file = f'empty_eq{suffix}.png'
        if (self.trash_enabled or self.kill_fish_enabled) and os.path.exists(eq_file):
            try:
                with open(eq_file, 'r') as f:
                    eq_cal = json.load(f)
                from trash_handler import TrashHandler
                self.trash_handler = TrashHandler(eq_cal, self.mouse)
                if os.path.exists(empty_file):
                    import cv2
                    self.trash_handler.empty_eq = cv2.imread(empty_file)
                print(f"[Bot K{self.account}] ✓ TrashHandler OK")
            except Exception as e:
                print(f"[Bot K{self.account}] ⚠️ TrashHandler: {e}")
                self.trash_enabled = False
                self.kill_fish_enabled = False
        
        self.all_slots = ['f1', 'f2', 'f3', 'f4']
        self.current_slot = None
        self.current_slot_index = 0
        self.saved_slot = None
        self.saved_slot_index = 0
        self.WINDOW_OPEN_TIMEOUT = self.window_timeout
        
        self.stats = {
            'fish_caught': 0, 'fish_clicks': 0, 'baits_used': 0,
            'trash_discarded': 0, 'fish_killed': 0, 'session_start': None
        }
        
        print(f"[Bot K{self.account}] v5.0 ready (shared lock)")
    
    def _ensure_arduino_connected(self):
        if self.mouse_mode != 'arduino':
            return True
        if self.mouse.arduino and self.mouse.arduino.connected:
            if self.mouse.arduino.ping():
                return True
        try:
            if self.mouse.arduino:
                self.mouse.arduino.reconnect()
                return self.mouse.arduino.connected
        except:
            pass
        return False
    
    def update_settings(self, fish_click, armor_delay, timeout, no_armor, 
                        trash_enabled=None, kill_fish_enabled=None):
        self.fish_click_delay = fish_click
        self.after_armor_delay = armor_delay
        self.window_timeout = timeout
        self.no_armor_wait = no_armor
        self.WINDOW_OPEN_TIMEOUT = timeout
        if trash_enabled is not None:
            self.trash_enabled = trash_enabled
        if kill_fish_enabled is not None:
            self.kill_fish_enabled = kill_fish_enabled
        
        suffix = "" if self.account == 1 else "_2"
        eq_file = f'calibration_eq{suffix}.json'
        if (self.trash_enabled or self.kill_fish_enabled) and self.trash_handler is None:
            if os.path.exists(eq_file):
                try:
                    with open(eq_file, 'r') as f:
                        eq_cal = json.load(f)
                    from trash_handler import TrashHandler
                    self.trash_handler = TrashHandler(eq_cal, self.mouse)
                except:
                    pass
    
    def _micro_delay(self, base_ms, variance_ms):
        delay = (base_ms + random.uniform(-variance_ms, variance_ms)) / 1000.0
        if delay > 0:
            time.sleep(delay)
    
    def _micro_jitter(self):
        return random.randint(-2, 2), random.randint(-2, 2)
    
    def play_alert(self, count=6):
        for i in range(count):
            winsound.MessageBeep(winsound.MB_ICONHAND)
            time.sleep(0.25)
    
    def _check_gm_area(self):
        if not self.gm_detection or self.gm_clean_area is None:
            return False
        try:
            suffix = "" if self.account == 1 else "_2"
            with open(f'calibration_gm{suffix}.json', 'r') as f:
                gm_cal = json.load(f)
            if not gm_cal.get('gm_enabled', False):
                return False
            left = gm_cal.get('gm_area_left', 0)
            top = gm_cal.get('gm_area_top', 0)
            right = gm_cal.get('gm_area_right', 0)
            bottom = gm_cal.get('gm_area_bottom', 0)
            if left == 0:
                return False
            current = np.array(ImageGrab.grab((left, top, right, bottom)))
            if current.shape != self.gm_clean_area.shape:
                return False
            diff = np.abs(current.astype(int) - self.gm_clean_area.astype(int))
            return np.sum(diff) > 50000
        except:
            return False
    
    def _handle_gm_detected(self):
        self.is_running = False
        self.update_status(BotState.GM_DETECTED, "GM WYKRYTY!")
        self.play_alert(6)
        time.sleep(2.0)
        self.mouse.press_key('enter')
        time.sleep(0.1)
        for char in "halo co jest":
            self.mouse.press_key(char)
            time.sleep(0.05)
        time.sleep(0.1)
        self.mouse.press_key('enter')
    
    def update_status(self, state, message=""):
        self.state = state
        status_text = f"[K{self.account}][{state.value}] {message}"
        print(status_text)
        if self.status_callback:
            self.status_callback(status_text, self.stats)
    
    def start(self):
        if self.is_running:
            return
        self.is_running = True
        self.is_paused = False
        self.stats['session_start'] = time.time()
        self.current_slot = None
        self.current_slot_index = 0
        threading.Thread(target=self._main_loop, daemon=True).start()
        if self.gm_detection:
            threading.Thread(target=self._gm_monitor_loop, daemon=True).start()
        self.update_status(BotState.IDLE, "Bot uruchomiony")
    
    def pause(self):
        self.is_paused = True
        self.saved_slot = self.current_slot
        self.saved_slot_index = self.current_slot_index
        self.update_status(BotState.PAUSED, "Pauza")
    
    def resume(self):
        self.is_paused = False
        if self.mouse_mode == 'arduino':
            self._ensure_arduino_connected()
        if self.saved_slot is not None and self.saved_slot_index < 4:
            self.current_slot = self.saved_slot
            self.current_slot_index = self.saved_slot_index
            self.update_status(BotState.IDLE, f"Wznowiono ({self.current_slot.upper()})")
        else:
            self.current_slot = None
            self.current_slot_index = 0
            self.update_status(BotState.IDLE, "Wznowiono (od F1)")
    
    def stop(self):
        self.is_running = False
        self.is_paused = False
        self.current_slot = None
        self.current_slot_index = 0
        self.saved_slot = None
        self.saved_slot_index = 0
        # NIE rozłączaj Arduino jeśli jest shared!
        if self._shared_arduino is None and self.mouse.arduino:
            self.mouse.disconnect_arduino()
        self.update_status(BotState.STOPPED, "Zatrzymany")
    
    def _gm_monitor_loop(self):
        while self.is_running:
            if not self.is_paused and self.gm_detection:
                if self._check_gm_area():
                    self._handle_gm_detected()
                    break
            time.sleep(1.5)
    
    def _is_fishing_window_open(self):
        try:
            img, _, _ = self.detector.capture_circle_area()
            import cv2
            hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
            bright_lower = np.array([0, 0, 200])
            bright_upper = np.array([180, 255, 255])
            mask = cv2.inRange(hsv, bright_lower, bright_upper)
            return cv2.countNonZero(mask) > 1000
        except:
            return False
    
    def _wait_for_window_open(self, timeout=None):
        if timeout is None:
            timeout = self.WINDOW_OPEN_TIMEOUT
        start = time.time()
        while time.time() - start < timeout:
            if self._is_fishing_window_open():
                return True
            if self.is_paused or not self.is_running:
                return False
            time.sleep(0.15)
        return False
    
    def _try_slot(self, slot):
        x = self.cal[f'bait_{slot}_x']
        y = self.cal[f'bait_{slot}_y']
        
        jx, jy = self._micro_jitter()
        
        # ATOMOWE: PPM na robaka + SPACE (pod jednym lockiem!)
        self.mouse.equip_and_cast(x + jx, y + jy, delay=0.08)
        
        self.update_status(BotState.WAITING_WINDOW, f"({slot.upper()})...")
        
        if self._wait_for_window_open():
            self.stats['baits_used'] += 1
            return True
        return False
    
    def _scan_for_bait(self):
        if self.current_slot_index >= 4:
            self.current_slot_index = 0
        self.update_status(BotState.SCANNING_SLOTS, f"Od {self.all_slots[self.current_slot_index].upper()}...")
        while self.current_slot_index < 4:
            if self.is_paused or not self.is_running:
                return False
            slot = self.all_slots[self.current_slot_index]
            if self._try_slot(slot):
                self.current_slot = slot
                return True
            else:
                self.current_slot_index += 1
        return False
    
    def _process_trash_if_needed(self):
        if not self.trash_enabled and not self.kill_fish_enabled:
            return
        if self.trash_handler is None:
            return
        if self.stats['fish_caught'] > 0 and self.stats['fish_caught'] % TRASH_CHECK_INTERVAL == 0:
            self.update_status(BotState.CLEANING_EQ, "Czyszczenie EQ...")
            try:
                discarded, killed = self.trash_handler.process_trash_and_fish()
                self.stats['trash_discarded'] += discarded
                self.stats['fish_killed'] += killed
            except Exception as e:
                print(f"[Bot K{self.account}] ❌ Trash: {e}")
    
    def _main_loop(self):
        while self.is_running:
            if self.is_paused:
                time.sleep(0.5)
                continue
            try:
                if self.current_slot is None:
                    if not self._scan_for_bait():
                        self.play_alert()
                        self.update_status(BotState.NO_BAIT, "Brak robaków!")
                        self.is_paused = True
                        continue
                else:
                    self.update_status(BotState.EQUIPPING_BAIT, f"({self.current_slot.upper()})")
                    
                    x = self.cal[f'bait_{self.current_slot}_x']
                    y = self.cal[f'bait_{self.current_slot}_y']
                    jx, jy = self._micro_jitter()
                    
                    # ATOMOWE: PPM + SPACE pod jednym lockiem
                    self.update_status(BotState.CASTING, "Zarzucam...")
                    self.mouse.equip_and_cast(x + jx, y + jy, delay=0.08)
                    
                    self.update_status(BotState.WAITING_WINDOW, "Czekam...")
                    if not self._wait_for_window_open():
                        self.current_slot_index = self.all_slots.index(self.current_slot) + 1
                        self.current_slot = None
                        if self.current_slot_index >= 4:
                            self.play_alert()
                            self.update_status(BotState.NO_BAIT, "Brak robaków!")
                            self.is_paused = True
                        continue
                    else:
                        self.stats['baits_used'] += 1
                
                if self._is_fishing_window_open():
                    self.update_status(BotState.FISHING, "Łowię...")
                    fish_result = self._catch_fish()
                    if fish_result:
                        self.stats['fish_caught'] += 1
                        print(f"[Bot K{self.account}] 🐟 #{self.stats['fish_caught']}")
                        self._process_trash_if_needed()
                
                self._micro_delay(100, 50)
                
                if not self._is_fishing_window_open():
                    if self.cal.get('armor_enabled', True):
                        self.update_status(BotState.SKIPPING_ANIMATION, "Pomijam...")
                        self.mouse.skip_animation()
                        time.sleep(self.after_armor_delay)
                    else:
                        self.update_status(BotState.SKIPPING_ANIMATION, "Czekam...")
                        time.sleep(self.no_armor_wait)
                
                self._micro_delay(80, 40)
            except Exception as e:
                print(f"[Bot K{self.account}] ❌ {e}")
                time.sleep(1.0)
    
    def _catch_fish(self):
        clicks_done = 0
        start_time = time.time()
        last_click_time = 0
        first_click = True
        
        self.update_status(BotState.CLICKING_FISH, "Śledzę...")
        
        while True:
            if time.time() - start_time > FISHING_TIMEOUT:
                return False
            if self.is_paused or not self.is_running:
                return False
            if not self._is_fishing_window_open():
                return True if clicks_done > 0 else False
            
            fish_pos = self.detector.get_fish_if_clickable()
            
            if fish_pos:
                current_time = time.time()
                
                if first_click:
                    fish_x, fish_y = fish_pos
                    jx, jy = self._micro_jitter()
                    self.mouse.click_fish(fish_x + jx, fish_y + jy)
                    clicks_done += 1
                    last_click_time = current_time
                    first_click = False
                    self.stats['fish_clicks'] += 1
                    self.update_status(BotState.CLICKING_FISH, f"Klik #{clicks_done}")
                    if not self._is_fishing_window_open():
                        return True
                
                elif current_time - last_click_time >= self.fish_click_delay:
                    fish_x, fish_y = fish_pos
                    jx, jy = self._micro_jitter()
                    self.mouse.click_fish(fish_x + jx, fish_y + jy)
                    clicks_done += 1
                    last_click_time = current_time
                    self.stats['fish_clicks'] += 1
                    self.update_status(BotState.CLICKING_FISH, f"Klik #{clicks_done}")
                    if not self._is_fishing_window_open():
                        return True
            
            time.sleep(0.005)