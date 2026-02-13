# mouse_control.py - v5.0 (shared lock dla 2 kont)

import time
import ctypes
import threading
from ctypes import windll, Structure, c_long, c_ulong, sizeof, byref
import win32con
import win32api
from config import DELAYS

class MOUSEINPUT(Structure):
    _fields_ = [
        ('dx', c_long), ('dy', c_long), ('mouseData', c_ulong),
        ('dwFlags', c_ulong), ('time', c_ulong),
        ('dwExtraInfo', ctypes.POINTER(c_ulong))
    ]

class INPUT(Structure):
    _fields_ = [
        ('type', c_ulong),
        ('mi', MOUSEINPUT)
    ]

INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_ABSOLUTE = 0x8000
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010

class MouseController:
    def __init__(self, calibration_data, mode='system', arduino=None, 
                 arduino_port=None, shared_lock=None):
        self.cal = calibration_data
        self.mode = mode
        self.arduino = arduino
        self.shared_lock = shared_lock or threading.Lock()
        self.screen_width = windll.user32.GetSystemMetrics(0)
        self.screen_height = windll.user32.GetSystemMetrics(1)
        
        # Arduino mode - użyj istniejącego lub utwórz nowy
        if mode == 'arduino':
            if self.arduino is not None and self.arduino.connected:
                print(f"[Mouse] v5.0 Arduino SHARED ({self.arduino.port})")
            elif arduino_port:
                try:
                    from arduino_controller import ArduinoController
                    self.arduino = ArduinoController(port=arduino_port)
                    if self.arduino.connected:
                        print(f"[Mouse] v5.0 Arduino NEW ({self.arduino.port})")
                    else:
                        print("[Mouse] ⚠️ Arduino fail! Fallback: system")
                        self.mode = 'system'
                        self.arduino = None
                except Exception as e:
                    print(f"[Mouse] ⚠️ Arduino error: {e}")
                    self.mode = 'system'
                    self.arduino = None
            else:
                print("[Mouse] ⚠️ Brak Arduino! Fallback: system")
                self.mode = 'system'
        
        if self.mode == 'system':
            print("[Mouse] v5.0 - system mouse")
    
    def _to_absolute(self, x, y):
        return int(x * 65535 / self.screen_width), int(y * 65535 / self.screen_height)
    
    # === METODY WEWNĘTRZNE (bez lock) ===
    
    def _raw_move(self, x, y):
        if self.mode == 'arduino' and self.arduino:
            self.arduino.move_to(x, y)
        else:
            abs_x, abs_y = self._to_absolute(x, y)
            mi = MOUSEINPUT()
            mi.dx, mi.dy = abs_x, abs_y
            mi.dwFlags = MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE
            inp = INPUT()
            inp.type = INPUT_MOUSE
            inp.mi = mi
            windll.user32.SendInput(1, byref(inp), sizeof(inp))
    
    def _raw_click(self, button='left'):
        if self.mode == 'arduino' and self.arduino:
            self.arduino.click(button)
        else:
            down_flag = MOUSEEVENTF_LEFTDOWN if button == 'left' else MOUSEEVENTF_RIGHTDOWN
            up_flag = MOUSEEVENTF_LEFTUP if button == 'left' else MOUSEEVENTF_RIGHTUP
            
            mi_down = MOUSEINPUT()
            mi_down.dwFlags = down_flag
            inp_down = INPUT()
            inp_down.type = INPUT_MOUSE
            inp_down.mi = mi_down
            
            mi_up = MOUSEINPUT()
            mi_up.dwFlags = up_flag
            inp_up = INPUT()
            inp_up.type = INPUT_MOUSE
            inp_up.mi = mi_up
            
            windll.user32.SendInput(1, byref(inp_down), sizeof(inp_down))
            time.sleep(0.03)
            windll.user32.SendInput(1, byref(inp_up), sizeof(inp_up))
    
    def _raw_mouse_down(self, button='left'):
        if self.mode == 'arduino' and self.arduino:
            self.arduino.mouse_down(button)
        else:
            flag = MOUSEEVENTF_LEFTDOWN if button == 'left' else MOUSEEVENTF_RIGHTDOWN
            mi = MOUSEINPUT()
            mi.dwFlags = flag
            inp = INPUT()
            inp.type = INPUT_MOUSE
            inp.mi = mi
            windll.user32.SendInput(1, byref(inp), sizeof(inp))
    
    def _raw_mouse_up(self, button='left'):
        if self.mode == 'arduino' and self.arduino:
            self.arduino.mouse_up(button)
        else:
            flag = MOUSEEVENTF_LEFTUP if button == 'left' else MOUSEEVENTF_RIGHTUP
            mi = MOUSEINPUT()
            mi.dwFlags = flag
            inp = INPUT()
            inp.type = INPUT_MOUSE
            inp.mi = mi
            windll.user32.SendInput(1, byref(inp), sizeof(inp))
    
    def _raw_key(self, key_name):
        if self.mode == 'arduino' and self.arduino:
            self.arduino.press_key(key_name)
        else:
            if key_name == 'space':
                vk_code = win32con.VK_SPACE
                scan_code = 0x39
            elif key_name == 'enter':
                vk_code = win32con.VK_RETURN
                scan_code = 0x1C
            else:
                vk_code = ord(key_name.upper())
                scan_code = 0
            
            win32api.keybd_event(vk_code, scan_code, 0, 0)
            time.sleep(0.1)
            win32api.keybd_event(vk_code, scan_code, win32con.KEYEVENTF_KEYUP, 0)
            time.sleep(0.05)
    
    # === METODY PUBLICZNE (z lock!) ===
    
    def move_to(self, x, y):
        with self.shared_lock:
            self._raw_move(x, y)
    
    def mouse_down(self, button='left'):
        with self.shared_lock:
            self._raw_mouse_down(button)
    
    def mouse_up(self, button='left'):
        with self.shared_lock:
            self._raw_mouse_up(button)
    
    def click_at(self, x, y, button='left'):
        """ATOMOWE: move + click (pod lockiem)"""
        with self.shared_lock:
            self._raw_move(x, y)
            time.sleep(0.015)
            self._raw_click(button)
    
    def right_click_at(self, x, y):
        self.click_at(x, y, button='right')
    
    def press_key(self, key_name):
        with self.shared_lock:
            self._raw_key(key_name)
    
    def equip_and_cast(self, x, y, delay=0.08):
        """
        ATOMOWE: PPM na robaka + delay + SPACE
        Gwarantuje że SPACE idzie do TEGO SAMEGO okna co klik!
        """
        with self.shared_lock:
            self._raw_move(x, y)
            time.sleep(0.015)
            self._raw_click('right')
            time.sleep(delay)
            self._raw_key('space')
    
    def click_fish(self, fish_x, fish_y):
        """ATOMOWE: move + click na rybę"""
        self.click_at(fish_x, fish_y, button='left')
        time.sleep(DELAYS['after_click_fish'])
    
    def skip_animation(self):
        armor_x = self.cal.get('armor_slot_x', 0)
        armor_y = self.cal.get('armor_slot_y', 0)
        if armor_x > 0 and armor_y > 0:
            self.right_click_at(armor_x, armor_y)
            time.sleep(DELAYS['skip_animation'])
    
    def drag_and_drop(self, from_x, from_y, to_x, to_y):
        """ATOMOWE: całe przeciągnięcie pod lockiem"""
        with self.shared_lock:
            self._raw_move(from_x, from_y)
            time.sleep(0.05)
            self._raw_mouse_down('left')
            time.sleep(0.1)
            
            steps = 4
            for i in range(1, steps + 1):
                progress = i / steps
                cx = int(from_x + (to_x - from_x) * progress)
                cy = int(from_y + (to_y - from_y) * progress)
                self._raw_move(cx, cy)
                time.sleep(0.03)
            
            self._raw_move(to_x, to_y)
            time.sleep(0.1)
            self._raw_mouse_up('left')
    
    def sweep_eq(self, eq_left, eq_top, eq_right, eq_bottom):
        y = eq_top
        step = 30
        while y < eq_bottom:
            with self.shared_lock:
                self._raw_move(eq_left, y)
            time.sleep(0.02)
            with self.shared_lock:
                self._raw_move(eq_right, y)
            time.sleep(0.02)
            y += step
    
    def disconnect_arduino(self):
        if self.arduino:
            self.arduino.disconnect()
            self.arduino = None