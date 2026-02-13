# main.py - GUI v5.5 (shared Arduino + lock dla 2 kont)

import customtkinter as ctk
import threading
import time
import json
import os
import sys
import ctypes

def is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except:
        return False

if not is_admin():
    ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, " ".join(sys.argv), None, 1)
    sys.exit()

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


def check_arduino_ports():
    try:
        import serial.tools.list_ports
        ports = []
        for port in serial.tools.list_ports.comports():
            desc = port.description.lower()
            if 'arduino' in desc or 'ch340' in desc or 'usb serial' in desc or 'leonardo' in desc:
                ports.append({'port': port.device, 'description': port.description})
        return ports
    except:
        return []


class FishingBotGUI(ctk.CTk):
    def __init__(self):
        super().__init__()
        
        self.title("FishBot by Kamil")
        self.geometry("580x980")
        self.minsize(520, 700)
        self.resizable(True, True)
        
        self.bot = None
        self.bot2 = None
        self.hotkey_running = True
        self.calibration_running = False
        
        # Shared resources dla 2 kont
        self.shared_arduino = None
        self.shared_lock = threading.Lock()
        
        self.multi_window_var = ctk.BooleanVar(value=False)
        self.trash_var = ctk.BooleanVar(value=False)
        self.kill_fish_var = ctk.BooleanVar(value=False)
        self.gm_detect_var = ctk.BooleanVar(value=False)
        self.account1_mode = ctk.StringVar(value="system_mouse")
        
        self.fish_click_speed = ctk.DoubleVar(value=0.075)
        self.after_armor_delay = ctk.DoubleVar(value=0.10)
        self.window_timeout = ctk.DoubleVar(value=5.0)
        self.no_armor_wait = ctk.DoubleVar(value=4.0)
        
        self.arduino_ports = check_arduino_ports()
        self.arduino_count = len(self.arduino_ports)
        self.account2_buttons = []
        
        self._build_gui()
        self._start_hotkey_listener()
        self._load_checkbox_states()
        self._update_account2_state()
        self._update_mode_radios()
    
    def _build_gui(self):
        self.main_frame = ctk.CTkScrollableFrame(self, label_text="")
        self.main_frame.pack(fill="both", expand=True, padx=10, pady=10)
        
        ctk.CTkLabel(self.main_frame, text="<.!.> Działa xD <.!.>", 
                     font=("Arial", 28, "bold")).pack(pady=(10, 15))
        
        cal_frame = ctk.CTkFrame(self.main_frame)
        cal_frame.pack(pady=10, padx=5, fill="x")
        ctk.CTkLabel(cal_frame, text="KALIBRACJA", font=("Arial", 26, "bold")).pack(pady=8)
        
        columns_frame = ctk.CTkFrame(cal_frame, fg_color="transparent")
        columns_frame.pack(fill="x", padx=5, pady=5)
        columns_frame.grid_columnconfigure(0, weight=1)
        columns_frame.grid_columnconfigure(1, weight=1)
        
        col1 = ctk.CTkFrame(columns_frame)
        col1.grid(row=0, column=0, padx=5, pady=5, sticky="nsew")
        ctk.CTkLabel(col1, text="KONTO 1", font=("Arial", 16, "bold"), text_color="#3b82f6").pack(pady=8)
        self._create_cal_button(col1, "GŁÓWNA", lambda: self._start_calibration(1), lambda: self._reset_calibration('main', 1), "#2563eb", "#1d4ed8")
        self._create_cal_button(col1, "EQ", lambda: self._start_calibration_eq(1), lambda: self._reset_calibration('eq', 1), "#16a34a", "#15803d")
        self._create_cal_button(col1, "PUSTE EQ", lambda: self._start_empty_eq(1), lambda: self._reset_calibration('empty_eq', 1), "#7c3aed", "#6d28d9")
        self._create_cal_button(col1, "GM", lambda: self._start_calibration_gm(1), lambda: self._reset_calibration('gm', 1), "#ea580c", "#c2410c")
        ctk.CTkLabel(col1, text="").pack(pady=3)
        
        col2 = ctk.CTkFrame(columns_frame)
        col2.grid(row=0, column=1, padx=5, pady=5, sticky="nsew")
        ctk.CTkLabel(col2, text="KONTO 2", font=("Arial", 16, "bold"), text_color="#22c55e").pack(pady=8)
        btn1 = self._create_cal_button(col2, "GŁÓWNA", lambda: self._start_calibration(2), lambda: self._reset_calibration('main', 2), "#2563eb", "#1d4ed8", True)
        btn2 = self._create_cal_button(col2, "EQ", lambda: self._start_calibration_eq(2), lambda: self._reset_calibration('eq', 2), "#16a34a", "#15803d", True)
        btn3 = self._create_cal_button(col2, "PUSTE EQ", lambda: self._start_empty_eq(2), lambda: self._reset_calibration('empty_eq', 2), "#7c3aed", "#6d28d9", True)
        btn4 = self._create_cal_button(col2, "GM", lambda: self._start_calibration_gm(2), lambda: self._reset_calibration('gm', 2), "#ea580c", "#c2410c", True)
        self.account2_buttons = [btn1, btn2, btn3, btn4]
        self.account2_frame = col2
        ctk.CTkLabel(col2, text="").pack(pady=3)
        
        fi = ctk.CTkFrame(self.main_frame, fg_color="#1a1a2e")
        fi.pack(pady=8, padx=10, fill="x")
        ctk.CTkLabel(fi, text="AKTUALNIE ŁOWI", font=("Arial", 13, "bold"), text_color="#888888").pack(pady=(8, 2))
        self.fishing_info_label = ctk.CTkLabel(fi, text="Bezczynny", font=("Arial", 15, "bold"), text_color="#CCCCCC", height=45)
        self.fishing_info_label.pack(pady=(2, 8), padx=15, fill="x")
        
        self.status_label = ctk.CTkLabel(self.main_frame, text="Oczekiwanie...", font=("Arial", 14, "bold"), text_color="black", fg_color="#AAAAAA", corner_radius=8, height=50)
        self.status_label.pack(pady=8, padx=10, fill="x")
        
        cf = ctk.CTkFrame(self.main_frame)
        cf.pack(pady=8, padx=10, fill="x")
        ctk.CTkLabel(cf, text="STEROWANIE", font=("Arial", 15, "bold")).pack(pady=8)
        ctk.CTkLabel(cf, text="HOME = Start / Wznów   |   END = Pauza   |   ESC = Stop", font=("Arial", 16), text_color="lightgray").pack(pady=(0, 10))
        
        sf = ctk.CTkFrame(self.main_frame)
        sf.pack(pady=8, padx=10, fill="x")
        ctk.CTkLabel(sf, text="PRĘDKOŚĆ", font=("Arial", 15, "bold")).pack(pady=8)
        self._create_slider(sf, "Klikanie ryby:", self.fish_click_speed, 0.03, 0.6, "fish_click")
        self._create_slider(sf, "Po zbroi:", self.after_armor_delay, 0.05, 0.3, "armor")
        self._create_slider(sf, "Timeout okna:", self.window_timeout, 3.0, 15.0, "timeout")
        self._create_slider(sf, "Bez zbroi:", self.no_armor_wait, 3.0, 10.0, "no_armor")
        ctk.CTkLabel(sf, text="").pack(pady=3)
        
        of = ctk.CTkFrame(self.main_frame)
        of.pack(pady=8, padx=10, fill="x")
        ctk.CTkLabel(of, text="OPCJE", font=("Arial", 15, "bold")).pack(pady=8)
        
        ctk.CTkCheckBox(of, text="Włącz dwa konta", variable=self.multi_window_var, command=self._on_multi_window_change, font=("Arial", 16, "bold")).pack(pady=8, anchor="w", padx=25)
        
        stf = ctk.CTkFrame(of)
        stf.pack(pady=8, padx=15, fill="x")
        
        k1f = ctk.CTkFrame(stf, fg_color="transparent")
        k1f.pack(fill="x", pady=5, padx=10)
        ctk.CTkLabel(k1f, text="Konto 1:", font=("Arial", 13, "bold"), text_color="#3b82f6", width=80).pack(side="left")
        self.radio1_mouse = ctk.CTkRadioButton(k1f, text="Myszka", variable=self.account1_mode, value="system_mouse", command=self._on_mode_change, font=("Arial", 13))
        self.radio1_mouse.pack(side="left", padx=15)
        self.radio1_arduino = ctk.CTkRadioButton(k1f, text="Arduino", variable=self.account1_mode, value="arduino", command=self._on_mode_change, font=("Arial", 13), state="disabled")
        self.radio1_arduino.pack(side="left", padx=15)
        
        k2f = ctk.CTkFrame(stf, fg_color="transparent")
        k2f.pack(fill="x", pady=5, padx=10)
        ctk.CTkLabel(k2f, text="Konto 2:", font=("Arial", 11), text_color="#22c55e").pack(side="left")
        ctk.CTkLabel(k2f, text="  automatycznie (shared z K1)", font=("Arial", 11), text_color="gray").pack(side="left")
        
        aif = ctk.CTkFrame(stf, fg_color="transparent")
        aif.pack(fill="x", pady=5, padx=10)
        at = "Nie wykryte"
        if self.arduino_count > 0:
            at = ", ".join([p['port'] for p in self.arduino_ports]) + f" ({self.arduino_count})"
        self.arduino_status_label = ctk.CTkLabel(aif, text=f"Arduino: {at}", font=("Arial", 11), text_color="gray")
        self.arduino_status_label.pack(side="left", padx=5)
        ctk.CTkButton(aif, text="🔄", command=self._refresh_arduino, width=35, height=28, font=("Arial", 12)).pack(side="right", padx=5)
        
        ctk.CTkCheckBox(of, text="Wyrzucanie śmieci (co 10 ryb)", variable=self.trash_var, command=self._on_checkbox_change, font=("Arial", 16)).pack(pady=5, anchor="w", padx=25)
        ctk.CTkCheckBox(of, text="Zabijanie ryb (co 10 ryb)", variable=self.kill_fish_var, command=self._on_checkbox_change, font=("Arial", 16)).pack(pady=5, anchor="w", padx=25)
        ctk.CTkCheckBox(of, text="Wykrywanie GM", variable=self.gm_detect_var, command=self._on_checkbox_change, font=("Arial", 16)).pack(pady=5, anchor="w", padx=25)
        ctk.CTkLabel(of, text="").pack(pady=5)
        
        ctk.CTkLabel(self, text="Lepiej nie bedzie :)", font=("Arial", 16), text_color="gray50").pack(side="bottom", pady=8)
    
    def _create_cal_button(self, parent, text, cmd_main, cmd_reset, color, hover, return_buttons=False):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(pady=3, padx=8, fill="x")
        b1 = ctk.CTkButton(row, text=text, command=cmd_main, height=36, fg_color=color, hover_color=hover, font=("Arial", 11, "bold"))
        b1.pack(side="left", fill="x", expand=True, padx=(0, 5))
        b2 = ctk.CTkButton(row, text="🗑️", command=cmd_reset, width=40, height=36, fg_color="#dc2626", hover_color="#b91c1c", font=("Arial", 11))
        b2.pack(side="right")
        if return_buttons:
            return (b1, b2)
    
    def _create_slider(self, parent, label, variable, min_val, max_val, name):
        frame = ctk.CTkFrame(parent, fg_color="transparent")
        frame.pack(fill="x", pady=4, padx=20)
        ctk.CTkLabel(frame, text=label, font=("Arial", 12), width=140, anchor="w").pack(side="left")
        ctk.CTkSlider(frame, from_=min_val, to=max_val, variable=variable, command=lambda v: self._on_slider_change(name, v)).pack(side="left", fill="x", expand=True, padx=10)
        vl = ctk.CTkLabel(frame, text=f"{variable.get():.3f}", font=("Arial", 12, "bold"), width=60)
        vl.pack(side="right")
        setattr(self, f"{name}_value_label", vl)
    
    def _on_mode_change(self):
        self._save_checkbox_states()
    
    def _update_mode_radios(self):
        if self.arduino_count >= 1:
            self.radio1_arduino.configure(state="normal")
        else:
            self.radio1_arduino.configure(state="disabled")
            if self.account1_mode.get() == "arduino":
                self.account1_mode.set("system_mouse")
    
    def _on_multi_window_change(self):
        self._update_account2_state()
        self._save_checkbox_states()
    
    def _update_account2_state(self):
        enabled = self.multi_window_var.get()
        for bt in self.account2_buttons:
            if bt:
                b1, b2 = bt
                s = "normal" if enabled else "disabled"
                b1.configure(state=s)
                b2.configure(state=s)
        if hasattr(self, 'account2_frame'):
            self.account2_frame.configure(fg_color=("#2b2b2b" if enabled else "#1a1a1a",)*2)
    
    def _refresh_arduino(self):
        self.arduino_ports = check_arduino_ports()
        self.arduino_count = len(self.arduino_ports)
        if self.arduino_count > 0:
            n = ", ".join([p['port'] for p in self.arduino_ports])
            self.arduino_status_label.configure(text=f"Arduino: {n} ({self.arduino_count})")
            self._update_status(f"✅ Arduino: {n}", "green")
        else:
            self.arduino_status_label.configure(text="Arduino: Nie wykryte")
            self.account1_mode.set("system_mouse")
            self._update_status("⚠️ Arduino nie wykryte", "yellow")
        self._update_mode_radios()
    
    def _update_fishing_info(self, text):
        self.fishing_info_label.configure(text=text)
    
    def _get_file_suffix(self, account):
        return "" if account == 1 else "_2"
    
    def _on_slider_change(self, name, value):
        label = getattr(self, f"{name}_value_label", None)
        if label:
            label.configure(text=f"{value:.3f}")
        if self.bot and self.bot.is_running:
            self.bot.update_settings(self.fish_click_speed.get(), self.after_armor_delay.get(), self.window_timeout.get(), self.no_armor_wait.get())
    
    def _on_checkbox_change(self):
        self._save_checkbox_states()
        if self.bot and self.bot.is_running:
            self.bot.trash_enabled = self.trash_var.get()
            self.bot.kill_fish_enabled = self.kill_fish_var.get()
            self.bot.gm_detection = self.gm_detect_var.get()
    
    def _save_checkbox_states(self):
        try:
            with open('gui_settings.json', 'w') as f:
                json.dump({'trash_enabled': self.trash_var.get(), 'kill_fish_enabled': self.kill_fish_var.get(), 'gm_detection': self.gm_detect_var.get(), 'multi_window': self.multi_window_var.get(), 'account1_mode': self.account1_mode.get()}, f, indent=4)
        except:
            pass
    
    def _load_checkbox_states(self):
        try:
            if os.path.exists('gui_settings.json'):
                with open('gui_settings.json', 'r') as f:
                    s = json.load(f)
                self.trash_var.set(s.get('trash_enabled', False))
                self.kill_fish_var.set(s.get('kill_fish_enabled', False))
                self.gm_detect_var.set(s.get('gm_detection', False))
                self.multi_window_var.set(s.get('multi_window', False))
                m = s.get('account1_mode', 'system_mouse')
                if m == 'arduino' and self.arduino_count < 1:
                    m = 'system_mouse'
                self.account1_mode.set(m)
        except:
            pass
    
    def _reset_calibration(self, cal_type, account=1):
        suffix = self._get_file_suffix(account)
        try:
            files = {'main': [f'calibration{suffix}.json'], 'eq': [f'calibration_eq{suffix}.json'], 'empty_eq': [f'empty_eq{suffix}.png'], 'gm': [f'calibration_gm{suffix}.json', f'gm_clean_area{suffix}.npy']}
            for f in files.get(cal_type, []):
                if os.path.exists(f):
                    os.remove(f)
            self._update_status(f"🗑️ K{account}: {cal_type} zresetowane!", "yellow")
        except Exception as e:
            self._update_status(f"❌ {e}", "red")
    
    def _start_hotkey_listener(self):
        def loop():
            import win32api
            ph, pe, ps = False, False, False
            while self.hotkey_running:
                try:
                    h = (win32api.GetAsyncKeyState(0x24) & 0x8000) != 0
                    e = (win32api.GetAsyncKeyState(0x23) & 0x8000) != 0
                    s = (win32api.GetAsyncKeyState(0x1B) & 0x8000) != 0
                    if h and not ph: self.after(0, self._on_home)
                    if e and not pe: self.after(0, self._on_end)
                    if s and not ps: self.after(0, self._on_escape)
                    ph, pe, ps = h, e, s
                    time.sleep(0.03)
                except:
                    time.sleep(0.1)
        threading.Thread(target=loop, daemon=True).start()
    
    def _on_home(self):
        print("[GUI] HOME pressed")
        if self.calibration_running:
            self._update_status("⚠️ Kalibracja trwa!", "yellow")
            return
        if not os.path.exists('calibration.json'):
            self._update_status("❌ K1: Najpierw KALIBRACJA!", "red")
            return
        if (self.trash_var.get() or self.kill_fish_var.get()):
            if not os.path.exists('calibration_eq.json'):
                self._update_status("❌ K1: Najpierw KALIBRACJA EQ!", "red")
                return
            if not os.path.exists('empty_eq.png'):
                self._update_status("❌ K1: Najpierw PUSTE EQ!", "red")
                return
        mode1 = self.account1_mode.get()
        if mode1 == "arduino":
            self.arduino_ports = check_arduino_ports()
            if not self.arduino_ports:
                self._update_status("❌ Arduino nie podłączone!", "red")
                return
        multi = self.multi_window_var.get()
        if multi:
            if not os.path.exists('calibration_2.json'):
                self._update_status("❌ K2: Najpierw KALIBRACJA!", "red")
                return
            if (self.trash_var.get() or self.kill_fish_var.get()):
                if not os.path.exists('calibration_eq_2.json'):
                    self._update_status("❌ K2: Najpierw KALIBRACJA EQ!", "red")
                    return
                if not os.path.exists('empty_eq_2.png'):
                    self._update_status("❌ K2: Najpierw PUSTE EQ!", "red")
                    return
        
        if self.bot and self.bot.is_running and self.bot.is_paused:
            self.bot.update_settings(self.fish_click_speed.get(), self.after_armor_delay.get(), self.window_timeout.get(), self.no_armor_wait.get(), self.trash_var.get(), self.kill_fish_var.get())
            self.bot.resume()
            if self.bot2 and self.bot2.is_paused:
                self.bot2.update_settings(self.fish_click_speed.get(), self.after_armor_delay.get(), self.window_timeout.get(), self.no_armor_wait.get(), self.trash_var.get(), self.kill_fish_var.get())
                self.bot2.resume()
            self._update_status("▶️ Wznowiono!", "green")
        elif not self.bot or not self.bot.is_running:
            self._start_bot()
        else:
            self._update_status("⚠️ Bot już działa!", "yellow")
    
    def _on_end(self):
        if self.bot: self.bot.pause()
        if self.bot2: self.bot2.pause()
        self._update_status("⏸️ PAUZA", "yellow")
        self._update_fishing_info("⏸️ PAUZA")
    
    def _on_escape(self):
        if self.bot:
            self.bot.stop()
            self.bot = None
        if self.bot2:
            self.bot2.stop()
            self.bot2 = None
        # Rozłącz shared Arduino
        if self.shared_arduino:
            self.shared_arduino.disconnect()
            self.shared_arduino = None
        self._update_status("⏹️ ZATRZYMANO", "gray")
        self._update_fishing_info("Bezczynny")
    
    def _start_bot(self):
        from bot_logic import FishingBot
        
        try:
            mode1 = self.account1_mode.get()
            multi = self.multi_window_var.get()
            
            # Utwórz SHARED Arduino (jeśli potrzebne)
            self.shared_arduino = None
            self.shared_lock = threading.Lock()
            
            port1 = None
            if mode1 == 'arduino' and self.arduino_ports:
                from arduino_controller import ArduinoController
                port1 = self.arduino_ports[0]['port']
                self.shared_arduino = ArduinoController(port=port1)
                if not self.shared_arduino.connected:
                    self._update_status("❌ Arduino nie połączone!", "red")
                    return
            
            # === KONTO 1 ===
            with open('calibration.json', 'r') as f:
                cal = json.load(f)
            cal.update({
                'fish_click_speed': self.fish_click_speed.get(),
                'after_armor_delay': self.after_armor_delay.get(),
                'window_timeout': self.window_timeout.get(),
                'no_armor_wait': self.no_armor_wait.get(),
                'trash_enabled': self.trash_var.get(),
                'kill_fish_enabled': self.kill_fish_var.get(),
                'gm_detection': self.gm_detect_var.get(),
                'account': 1,
                'mouse_mode': mode1,
                'arduino_port': port1
            })
            
            self.bot = FishingBot(cal, 
                                  status_callback=self._bot_status_callback,
                                  shared_arduino=self.shared_arduino,
                                  shared_lock=self.shared_lock)
            self.bot.start()
            
            mode_txt = f"Arduino ({port1})" if mode1 == 'arduino' else "Myszka"
            fishing_text = f"🎣 K1: {mode_txt}"
            
            # === KONTO 2 (SHARED!) ===
            if multi:
                with open('calibration_2.json', 'r') as f:
                    cal2 = json.load(f)
                cal2.update({
                    'fish_click_speed': self.fish_click_speed.get(),
                    'after_armor_delay': self.after_armor_delay.get(),
                    'window_timeout': self.window_timeout.get(),
                    'no_armor_wait': self.no_armor_wait.get(),
                    'trash_enabled': self.trash_var.get(),
                    'kill_fish_enabled': self.kill_fish_var.get(),
                    'gm_detection': self.gm_detect_var.get(),
                    'account': 2,
                    'mouse_mode': mode1,
                    'arduino_port': port1
                })
                
                # K2 używa TEGO SAMEGO Arduino + lock!
                self.bot2 = FishingBot(cal2, 
                                        status_callback=self._bot_status_callback,
                                        shared_arduino=self.shared_arduino,
                                        shared_lock=self.shared_lock)
                self.bot2.start()
                
                fishing_text = f"🎣 K1: {mode_txt}\n🎣 K2: {mode_txt} (shared)"
            
            self._update_status("🎣 Uruchomiono!", "green")
            self._update_fishing_info(fishing_text)
            
        except Exception as e:
            self._update_status(f"❌ {e}", "red")
            import traceback
            traceback.print_exc()
    
    def _bot_status_callback(self, status, stats):
        self.after(0, lambda: self._update_from_bot(status, stats))
    
    def _update_from_bot(self, status, stats):
        if "Klik" in status: self._update_status(f"🎯 {status}", "green")
        elif "Pauza" in status: self._update_status(f"⏸️ {status}", "yellow")
        elif "Brak" in status or "GM" in status: self._update_status(f"❌ {status}", "red")
        elif "Czekam" in status or "Łowię" in status: self._update_status(f"🎣 {status}", "blue")
        elif "Czyszczenie" in status: self._update_status(f"📦 {status}", "yellow")
        else: self._update_status(f"📌 {status}", "gray")
    
    def _update_status(self, text, color="gray"):
        bg = {"gray": "#AAAAAA", "green": "#90EE90", "yellow": "#FFD700", "red": "#FF6B6B", "blue": "#87CEEB"}
        self.status_label.configure(text=text, fg_color=bg.get(color, "#AAAAAA"), text_color="black")
    
    def _check_calibration_lock(self, account):
        if self.calibration_running:
            self._update_status("⚠️ Kalibracja trwa!", "yellow")
            return False
        return True
    
    def _start_calibration(self, account=1):
        if not self._check_calibration_lock(account): return
        suffix = self._get_file_suffix(account)
        self.calibration_running = True
        def run():
            try:
                from calibration import FishingCalibration
                c = FishingCalibration()
                c.output_file = f'calibration{suffix}.json'
                c.gui_callback = lambda m: self.after(0, lambda: self._update_status(f"K{account}: {m}", "yellow"))
                s = c.start()
                self.after(0, lambda: self._update_status(f"✅ K{account}: OK!" if s else f"❌ K{account}: Anulowano", "green" if s else "red"))
            finally:
                self.calibration_running = False
        threading.Thread(target=run, daemon=True).start()
    
    def _start_calibration_eq(self, account=1):
        if not self._check_calibration_lock(account): return
        suffix = self._get_file_suffix(account)
        self.calibration_running = True
        def run():
            try:
                from calibration import EQCalibration
                c = EQCalibration()
                c.output_file = f'calibration_eq{suffix}.json'
                c.gui_callback = lambda m: self.after(0, lambda: self._update_status(f"K{account}: {m}", "yellow"))
                s = c.start()
                self.after(0, lambda: self._update_status(f"✅ K{account}: EQ OK!" if s else f"❌ K{account}: Anulowano", "green" if s else "red"))
            finally:
                self.calibration_running = False
        threading.Thread(target=run, daemon=True).start()
    
    def _start_empty_eq(self, account=1):
        if not self._check_calibration_lock(account): return
        suffix = self._get_file_suffix(account)
        self.calibration_running = True
        def run():
            try:
                from calibration import EmptyEQCalibration
                c = EmptyEQCalibration()
                c.eq_file = f'calibration_eq{suffix}.json'
                c.output_file = f'empty_eq{suffix}.png'
                c.gui_callback = lambda m: self.after(0, lambda: self._update_status(f"K{account}: {m}", "yellow"))
                s = c.start()
                self.after(0, lambda: self._update_status(f"✅ K{account}: Puste EQ OK!" if s else f"❌ K{account}: Anulowano", "green" if s else "red"))
            finally:
                self.calibration_running = False
        threading.Thread(target=run, daemon=True).start()
    
    def _start_calibration_gm(self, account=1):
        if not self._check_calibration_lock(account): return
        suffix = self._get_file_suffix(account)
        self.calibration_running = True
        def run():
            try:
                from calibration import GMCalibration
                c = GMCalibration()
                c.output_file = f'calibration_gm{suffix}.json'
                c.gm_area_file = f'gm_clean_area{suffix}.npy'
                c.gui_callback = lambda m: self.after(0, lambda: self._update_status(f"K{account}: {m}", "yellow"))
                s = c.start()
                self.after(0, lambda: self._update_status(f"✅ K{account}: GM OK!" if s else f"❌ K{account}: Anulowano", "green" if s else "red"))
            finally:
                self.calibration_running = False
        threading.Thread(target=run, daemon=True).start()
    
    def on_closing(self):
        self.hotkey_running = False
        self._save_checkbox_states()
        if self.bot: self.bot.stop()
        if self.bot2: self.bot2.stop()
        if self.shared_arduino: self.shared_arduino.disconnect()
        self.destroy()

if __name__ == "__main__":
    print("="*50)
    print("FISHING BOT v5.5")
    print("="*50)
    for f in ['trash', 'fish_kill', 'fish_keep']:
        if not os.path.exists(f): os.makedirs(f)
    app = FishingBotGUI()
    app.protocol("WM_DELETE_WINDOW", app.on_closing)
    app.mainloop()