import customtkinter as ctk
from tkinter import messagebox
from PIL import Image
import json
import os
import threading
from datetime import datetime
from functools import partial
import bot_core
import license_manager

DATA_FILE = "data.json"

# Theme setup
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

class LicenseDialog(ctk.CTkToplevel):
    """Dialog nhập license"""
    def __init__(self, parent, machine_id, days_left=0, is_expired=False):
        super().__init__(parent)
        
        self.title("Kích hoạt License")
        self.geometry("500x450")
        self.resizable(False, False)
        
        # Set icon
        try:
            ico_path = os.path.join(os.getcwd(), "logo.ico")
            if os.path.exists(ico_path):
                self.after(200, lambda: self.iconbitmap(ico_path))
        except:
            pass
        
        # Đặt ở giữa màn hình
        self.update_idletasks()
        x = (self.winfo_screenwidth() - 500) // 2
        y = (self.winfo_screenheight() - 450) // 2
        self.geometry(f"500x450+{x}+{y}")
        
        # Không cho đóng bằng nút X
        self.protocol("WM_DELETE_WINDOW", self.on_cancel)
        
        self.result = None
        self.machine_id = machine_id
        
        # UI
        ctk.CTkLabel(self, text="🔐 Kích Hoạt Panda Bot", 
                     font=ctk.CTkFont(size=20, weight="bold")).pack(pady=(25, 5))
        
        if is_expired:
            ctk.CTkLabel(self, text="⚠️ License đã hết hạn! Vui lòng gia hạn.", 
                         text_color="#FF9800", font=ctk.CTkFont(size=13)).pack(pady=(0, 10))
        elif days_left > 0 and days_left <= 7:
            ctk.CTkLabel(self, text=f"⚠️ License sắp hết hạn! Còn {days_left} ngày.", 
                         text_color="#FF9800", font=ctk.CTkFont(size=13)).pack(pady=(0, 10))
        
        # Machine ID
        id_frame = ctk.CTkFrame(self, fg_color="#1e1e2e", corner_radius=10)
        id_frame.pack(fill="x", padx=40, pady=10)
        
        ctk.CTkLabel(id_frame, text="Machine ID của bạn:", 
                     font=ctk.CTkFont(size=12)).pack(anchor="w", padx=15, pady=(10, 5))
        
        id_entry = ctk.CTkEntry(id_frame, height=35, font=ctk.CTkFont(size=14, weight="bold"))
        id_entry.insert(0, machine_id)
        id_entry.configure(state="readonly")
        id_entry.pack(fill="x", padx=15, pady=(0, 5))
        
        ctk.CTkButton(id_frame, text="📋 Copy", width=80, height=28,
                      command=lambda: self.copy_to_clipboard(machine_id)).pack(pady=(0, 10))
        
        # License input
        ctk.CTkLabel(self, text="Nhập License Key:", 
                     font=ctk.CTkFont(size=12)).pack(anchor="w", padx=40, pady=(10, 5))
        
        self.license_entry = ctk.CTkEntry(self, height=40, placeholder_text="PANDA-XXXX-XXXX-XXXX-XXXX",
                                          font=ctk.CTkFont(size=13))
        self.license_entry.pack(fill="x", padx=40)
        
        # Buttons
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(pady=20)
        
        ctk.CTkButton(btn_frame, text="✅ Kích hoạt", width=120, height=40,
                      fg_color="#4CAF50", hover_color="#45a049",
                      command=self.on_activate).pack(side="left", padx=10)
        
        ctk.CTkButton(btn_frame, text="❌ Thoát", width=120, height=40,
                      fg_color="#f44336", hover_color="#d32f2f",
                      command=self.on_cancel).pack(side="left", padx=10)
        
        # Focus
        self.license_entry.focus()
        self.grab_set()
    
    def copy_to_clipboard(self, text):
        self.clipboard_clear()
        self.clipboard_append(text)
        messagebox.showinfo("Đã copy", "Machine ID đã được copy!")
    
    def on_activate(self):
        license_key = self.license_entry.get().strip().upper()
        if not license_key:
            messagebox.showwarning("Lỗi", "Vui lòng nhập License Key!")
            return
        
        # Verify
        is_valid, msg, days_left = license_manager.verify_license(license_key, self.machine_id)
        
        if is_valid:
            license_manager.save_license(license_key)
            self.result = True
            messagebox.showinfo("Thành công", f"✅ Kích hoạt thành công!\n{msg}")
            self.destroy()
        else:
            messagebox.showerror("Lỗi", f"❌ {msg}")
    
    def on_cancel(self):
        self.result = False
        self.destroy()

class BotApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        
        self.title("Panda Bot By Lam Van Truc - Chăm sóc khách hàng")
        self.geometry("900x700")
        self.minsize(800, 600)
        
        # Kiểm tra license trước
        if not self.check_and_activate_license():
            self.destroy()
            return
        
        # Load logo
        self.load_logo()
        
        self.threads = {}
        self.profile_logs = {}  # Lưu log riêng cho từng profile
        self.load_data()
        
        # Main container
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        
        # Sidebar
        self.create_sidebar()
        
        # Main content area
        self.main_frame = ctk.CTkFrame(self, corner_radius=0, fg_color="transparent")
        self.main_frame.grid(row=0, column=1, sticky="nsew", padx=20, pady=20)
        self.main_frame.grid_columnconfigure(0, weight=1)
        self.main_frame.grid_rowconfigure(0, weight=1)
        
        # Frames for each tab
        self.frames = {}
        self.create_profile_frame()
        self.create_api_frame()
        self.create_prompt_frame()
        self.create_product_frame()
        self.create_settings_frame()
        self.create_logs_frame()
        self.create_stats_frame()
        
        # Show default frame
        self.show_frame("profile")
        
        # Auto refresh
        self.auto_refresh_stats()
        self.auto_refresh_api()
        self.auto_refresh_logs()

    def check_and_activate_license(self):
        """Kiểm tra và kích hoạt license"""
        machine_id = license_manager.get_machine_id()
        is_valid, msg, days_left = license_manager.check_license()
        
        if is_valid:
            # License hợp lệ - cập nhật title
            if days_left == -1:
                self.title("Panda Bot By Lam Van Truc - License: Vĩnh viễn ✓")
            else:
                self.title(f"Panda Bot By Lam Van Truc - License: Còn {days_left} ngày")
                if days_left <= 7:
                    # Sắp hết hạn - cảnh báo
                    messagebox.showwarning("Cảnh báo", f"⚠️ License sắp hết hạn!\nCòn {days_left} ngày.")
            return True
        else:
            # License không hợp lệ hoặc hết hạn - hiện dialog
            is_expired = "hết hạn" in msg
            dialog = LicenseDialog(self, machine_id, days_left, is_expired)
            self.wait_window(dialog)
            
            if dialog.result == True:
                # Kích hoạt thành công - cập nhật title
                _, msg2, days2 = license_manager.check_license()
                if days2 == -1:
                    self.title("Panda Bot By Lam Van Truc - License: Vĩnh viễn ✓")
                else:
                    self.title(f"Panda Bot By Lam Van Truc - License: Còn {days2} ngày")
            
            return dialog.result == True

    def load_logo(self):
        """Load và xử lý logo PNG - loại bỏ nền đen"""
        try:
            logo_path = os.path.join(os.getcwd(), "logo.png")
            ico_path = os.path.join(os.getcwd(), "logo.ico")
            
            if os.path.exists(logo_path):
                img = Image.open(logo_path).convert("RGBA")
                
                # Loại bỏ nền đen (hoặc gần đen)
                img = self._remove_black_background(img)
                
                # Crop bỏ vùng trong suốt xung quanh
                img = self._crop_transparent(img)
                
                self.logo_image = ctk.CTkImage(
                    light_image=img,
                    dark_image=img,
                    size=(45, 45)
                )
                
                # Set icon cho title bar - ưu tiên .ico trên Windows
                if os.path.exists(ico_path):
                    self.iconbitmap(ico_path)
                else:
                    self.iconphoto(False, self._load_icon(img))
            else:
                self.logo_image = None
        except Exception as e:
            print(f"Lỗi load logo: {e}")
            self.logo_image = None
    
    def _remove_black_background(self, img):
        """Loại bỏ nền đen khỏi ảnh, chuyển thành trong suốt"""
        data = img.getdata()
        new_data = []
        
        for item in data:
            # Nếu pixel gần đen (R, G, B đều < 30), chuyển thành trong suốt
            if item[0] < 30 and item[1] < 30 and item[2] < 30:
                new_data.append((0, 0, 0, 0))  # Trong suốt
            else:
                new_data.append(item)
        
        img.putdata(new_data)
        return img
    
    def _crop_transparent(self, img):
        """Crop bỏ vùng trong suốt xung quanh ảnh PNG"""
        bbox = img.getbbox()
        if bbox:
            padding = 3
            left = max(0, bbox[0] - padding)
            top = max(0, bbox[1] - padding)
            right = min(img.width, bbox[2] + padding)
            bottom = min(img.height, bbox[3] + padding)
            img = img.crop((left, top, right, bottom))
        return img
    
    def _load_icon(self, img):
        """Load icon cho window từ PIL Image"""
        from PIL import ImageTk
        if isinstance(img, str):
            img = Image.open(img).convert("RGBA")
            img = self._remove_black_background(img)
            img = self._crop_transparent(img)
        img = img.resize((32, 32), Image.Resampling.LANCZOS)
        return ImageTk.PhotoImage(img)

    def create_sidebar(self):
        """Tạo sidebar navigation"""
        self.sidebar = ctk.CTkFrame(self, width=200, corner_radius=0, fg_color="#1a1a2e")
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_rowconfigure(9, weight=1)
        
        # Logo và title
        logo_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        logo_frame.grid(row=0, column=0, padx=20, pady=(20, 10))
        
        if self.logo_image:
            logo_label = ctk.CTkLabel(logo_frame, image=self.logo_image, text="")
            logo_label.pack(side="left", padx=(0, 10))
        
        title_label = ctk.CTkLabel(logo_frame, text="Panda Bot",
            font=ctk.CTkFont(size=20, weight="bold"), text_color="#ffffff")
        title_label.pack(side="left")

        subtitle = ctk.CTkLabel(self.sidebar, text="Chăm sóc khách hàng tự động",
            font=ctk.CTkFont(size=11), text_color="#888888")
        subtitle.grid(row=1, column=0, padx=20, pady=(0, 20))
        
        # Navigation buttons
        self.nav_buttons = {}
        nav_items = [
            ("profile", "👤 Profile", 2),
            ("api", "🔑 API Keys", 3),
            ("prompt", "💬 Nhân Cách", 4),
            ("product", "🛒 Sản Phẩm", 5),
            ("settings", "⚙️ Cài Đặt", 6),
            ("logs", "📋 Nhật Ký", 7),
            ("stats", "📊 Thống Kê", 8),
        ]
        
        for name, text, row in nav_items:
            btn = ctk.CTkButton(self.sidebar, text=text, font=ctk.CTkFont(size=14),
                fg_color="transparent", text_color="#cccccc", hover_color="#16213e",
                anchor="w", height=45, corner_radius=8,
                command=lambda n=name: self.show_frame(n))
            btn.grid(row=row, column=0, padx=10, pady=3, sticky="ew")
            self.nav_buttons[name] = btn
        
        version_label = ctk.CTkLabel(self.sidebar, text="• Lam Van Truc •",
            font=ctk.CTkFont(size=10), text_color="#555555")
        version_label.grid(row=10, column=0, padx=20, pady=20)

    def show_frame(self, name):
        for btn_name, btn in self.nav_buttons.items():
            if btn_name == name:
                btn.configure(fg_color="#0f3460", text_color="#ffffff")
            else:
                btn.configure(fg_color="transparent", text_color="#cccccc")
        
        for frame in self.frames.values():
            frame.grid_forget()
        
        if name in self.frames:
            self.frames[name].grid(row=0, column=0, sticky="nsew")

    # --- DATA MANAGEMENT ---
    def load_data(self):
        if not os.path.exists(DATA_FILE):
            self.data = {"api_keys": [], "profiles": [],
                "nhan_cach": bot_core.DEFAULT_NHAN_CACH, "luu_y": bot_core.DEFAULT_LUU_Y,
                "context_settings": bot_core.get_context_settings(),
                "api_status": {},
                "product_settings": {
                    "enabled": False,
                    "send_link": False,
                    "mode": "consult_sell",
                    "active_products": []
                }}
        else:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                self.data = json.load(f)
            if "nhan_cach" not in self.data:
                self.data["nhan_cach"] = bot_core.DEFAULT_NHAN_CACH
            if "luu_y" not in self.data:
                self.data["luu_y"] = bot_core.DEFAULT_LUU_Y
            if "context_settings" not in self.data:
                self.data["context_settings"] = bot_core.get_context_settings()
            if "api_status" not in self.data:
                self.data["api_status"] = {}
            if "product_settings" not in self.data:
                self.data["product_settings"] = {
                    "enabled": False,
                    "send_link": False,
                    "mode": "consult_sell",
                    "active_products": []
                }
            # Migrate từ random_suggest sang mode (nếu có)
            if "random_suggest" in self.data["product_settings"]:
                del self.data["product_settings"]["random_suggest"]
            if "mode" not in self.data["product_settings"]:
                self.data["product_settings"]["mode"] = "consult_sell"
        
        # Tạo thư mục san_pham nếu chưa có
        if not os.path.exists("san_pham"):
            os.makedirs("san_pham")
        
        # Khôi phục trạng thái API từ data
        for key, status in self.data.get("api_status", {}).items():
            bot_core.API_STATUS_MAP[key] = {
                "active": status.get("active", True),
                "cooldown_until": None,
                "error_count": 0,
                "usage_count": status.get("usage_count", 0)
            }
        
        bot_core.set_prompts(self.data["nhan_cach"], self.data["luu_y"])
        ctx = self.data.get("context_settings", bot_core.get_context_settings())
        bot_core.set_context_settings(ctx["max_chars"], ctx["min_messages"], ctx["max_messages"])
        
        # Sync product settings
        ps = self.data.get("product_settings", {})
        bot_core.set_product_settings(
            ps.get("enabled", False),
            ps.get("send_link", False),
            ps.get("active_products", []),
            ps.get("mode", "consult_sell")
        )
        
        # Sync appointment settings
        bot_core.set_appointment_settings(ps.get("appointment_enabled", False))
        
        # Sync customer field descriptions
        if "customer_field_descriptions" in self.data:
            bot_core.set_customer_field_descriptions(self.data["customer_field_descriptions"])
        
        # Sync temperature settings
        if "temperature_settings" in self.data:
            ts = self.data["temperature_settings"]
            bot_core.set_temperature_settings(ts.get("chat", 0.9), ts.get("extract", 0.1))
        
        # Sync error messages
        if "error_messages" in self.data:
            em = self.data["error_messages"]
            bot_core.set_error_messages(em.get("no_api", ""), em.get("api_fail", ""))

    def save_data(self):
        # Lưu trạng thái API trước khi save
        self.data["api_status"] = {}
        for key in self.data["api_keys"]:
            if key in bot_core.API_STATUS_MAP:
                info = bot_core.API_STATUS_MAP[key]
                self.data["api_status"][key] = {
                    "active": info.get("active", True),
                    "usage_count": info.get("usage_count", 0)
                }
        
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=4, ensure_ascii=False)

    def log(self, msg, profile_name=None):
        """Log message - nếu có profile_name thì log vào tab riêng của profile đó"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        full_msg = f"[{timestamp}] {msg}"
        
        # Tìm profile từ message nếu không được chỉ định
        if profile_name is None:
            for pname in self.threads.keys():
                if pname in msg:
                    profile_name = pname
                    break
        
        self.after(0, lambda: self._write_log(full_msg, profile_name))

    def _write_log(self, msg, profile_name=None):
        # Log vào tab chung
        if hasattr(self, 'log_all_textbox'):
            self.log_all_textbox.configure(state="normal")
            self.log_all_textbox.insert("end", msg + "\n")
            self.log_all_textbox.see("end")
            self.log_all_textbox.configure(state="disabled")
        
        # Log vào tab riêng của profile
        if profile_name and profile_name in self.profile_log_textboxes:
            textbox = self.profile_log_textboxes[profile_name]
            textbox.configure(state="normal")
            textbox.insert("end", msg + "\n")
            textbox.see("end")
            textbox.configure(state="disabled")

    # --- PROFILE FRAME ---
    def create_profile_frame(self):
        frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        self.frames["profile"] = frame
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(1, weight=1)
        
        header = ctk.CTkLabel(frame, text="👤 Quản Lý Profile", font=ctk.CTkFont(size=24, weight="bold"))
        header.grid(row=0, column=0, sticky="w", pady=(0, 20))
        
        # Add profile section
        add_frame = ctk.CTkFrame(frame, fg_color="#1e1e2e", corner_radius=12)
        add_frame.grid(row=0, column=0, sticky="ew", pady=(40, 15))
        add_frame.grid_columnconfigure(1, weight=1)
        
        ctk.CTkLabel(add_frame, text="Tên Profile:", font=ctk.CTkFont(size=13)).grid(row=0, column=0, padx=15, pady=15)
        self.ent_profile = ctk.CTkEntry(add_frame, placeholder_text="Nhập tên profile mới...", height=38)
        self.ent_profile.grid(row=0, column=1, padx=10, pady=15, sticky="ew")
        ctk.CTkButton(add_frame, text="➕ Tạo Mới", command=self.add_profile, width=120, height=38,
                      fg_color="#4CAF50", hover_color="#45a049").grid(row=0, column=2, padx=15, pady=15)
        
        # Profile list
        list_frame = ctk.CTkFrame(frame, fg_color="#1e1e2e", corner_radius=12)
        list_frame.grid(row=1, column=0, sticky="nsew", pady=(0, 15))
        list_frame.grid_columnconfigure(0, weight=1)
        list_frame.grid_rowconfigure(0, weight=1)
        
        self.profile_scroll = ctk.CTkScrollableFrame(list_frame, fg_color="transparent")
        self.profile_scroll.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
        self.profile_scroll.grid_columnconfigure(0, weight=1)
        
        # Action buttons
        btn_frame = ctk.CTkFrame(frame, fg_color="transparent")
        btn_frame.grid(row=2, column=0, sticky="ew")
        
        ctk.CTkButton(btn_frame, text="▶️ CHẠY", command=self.run_profile, width=130, height=40,
                      fg_color="#2196F3", hover_color="#1976D2", font=ctk.CTkFont(size=13, weight="bold")).pack(side="left", padx=5)
        ctk.CTkButton(btn_frame, text="🛠️ SETUP", command=self.open_setup, width=130, height=40,
                      fg_color="#9C27B0", hover_color="#7B1FA2", font=ctk.CTkFont(size=13, weight="bold")).pack(side="left", padx=5)
        ctk.CTkButton(btn_frame, text="⏹️ DỪNG", command=self.stop_profile, width=130, height=40,
                      fg_color="#FF9800", hover_color="#F57C00", font=ctk.CTkFont(size=13, weight="bold")).pack(side="left", padx=5)
        ctk.CTkButton(btn_frame, text="🗑️ XÓA", command=self.del_profile, width=100, height=40,
                      fg_color="#f44336", hover_color="#d32f2f", font=ctk.CTkFont(size=13, weight="bold")).pack(side="right", padx=5)
        
        self.selected_profile = ctk.StringVar(value="")
        self.refresh_profiles()

    def refresh_profiles(self):
        for widget in self.profile_scroll.winfo_children():
            widget.destroy()
        
        if not self.data["profiles"]:
            ctk.CTkLabel(self.profile_scroll, text="Chưa có profile nào", text_color="#666666").pack(pady=20)
            return
        
        for idx, name in enumerate(self.data["profiles"]):
            is_running = name in self.threads
            row = ctk.CTkFrame(self.profile_scroll, fg_color="#2a2a3e" if idx % 2 == 0 else "#252535", corner_radius=8, height=50)
            row.pack(fill="x", pady=2)
            row.pack_propagate(False)
            
            radio = ctk.CTkRadioButton(row, text="", variable=self.selected_profile, value=name, width=20)
            radio.pack(side="left", padx=10)
            
            ctk.CTkLabel(row, text=f"👤 {name}", font=ctk.CTkFont(size=13), anchor="w").pack(side="left", padx=10, fill="x", expand=True)
            
            status_text = "🟢 Đang chạy" if is_running else "💤 Đang nghỉ"
            status_color = "#4CAF50" if is_running else "#666666"
            ctk.CTkLabel(row, text=status_text, font=ctk.CTkFont(size=12), text_color=status_color).pack(side="right", padx=15)

    def add_profile(self):
        name = self.ent_profile.get().strip()
        if name and name not in self.data["profiles"]:
            self.data["profiles"].append(name)
            self.save_data()
            self.ent_profile.delete(0, "end")
            self.refresh_profiles()
            self.refresh_logs_tabs()
            self.log(f"✅ Đã tạo profile: {name}")

    def del_profile(self):
        name = self.selected_profile.get()
        if not name:
            return messagebox.showwarning("Lỗi", "Chọn profile cần xóa!")
        if name in self.threads:
            return messagebox.showwarning("Lỗi", "Profile đang chạy! Hãy dừng trước.")
        if messagebox.askyesno("Xác nhận", f"Xóa profile '{name}'?"):
            self.data["profiles"].remove(name)
            self.save_data()
            self.refresh_profiles()
            self.refresh_logs_tabs()
            self.log(f"🗑️ Đã xóa profile: {name}")

    def create_profile_log_func(self, profile_name):
        """Tạo hàm log riêng cho mỗi profile"""
        def log_func(msg):
            self.log(msg, profile_name)
        return log_func

    def run_profile(self):
        name = self.selected_profile.get()
        if not name:
            return messagebox.showwarning("Lỗi", "Chọn profile cần chạy!")
        if name in self.threads:
            return messagebox.showwarning("Lỗi", "Profile này đang chạy rồi!")
        
        active_count = sum(1 for k in self.data["api_keys"] if bot_core.get_api_status(k))
        if active_count == 0:
            return messagebox.showerror("Lỗi", "Không có API Key nào hoạt động!")
        
        stop_event = threading.Event()
        log_func = self.create_profile_log_func(name)
        
        t = threading.Thread(target=bot_core.run_bot_process, args=(name, self.data["api_keys"], stop_event, log_func))
        t.daemon = True
        t.start()
        
        self.threads[name] = {"stop_event": stop_event, "thread": t}
        self.refresh_profiles()
        self.refresh_logs_tabs()
        self.log(f"🚀 Bắt đầu chạy: {name}", name)

    def open_setup(self):
        name = self.selected_profile.get()
        if not name:
            return messagebox.showwarning("Lỗi", "Chọn profile cần setup!")
        if name in self.threads:
            return messagebox.showwarning("Lỗi", "Profile đang chạy! Hãy dừng trước.")
        if messagebox.askyesno("Setup", f"Mở Chrome để đăng nhập cho '{name}'?"):
            log_func = self.create_profile_log_func(name)
            t = threading.Thread(target=bot_core.open_browser_setup, args=(name, log_func))
            t.daemon = True
            t.start()

    def stop_profile(self):
        name = self.selected_profile.get()
        if not name or name not in self.threads:
            return messagebox.showwarning("Lỗi", "Profile này không đang chạy!")
        
        self.threads[name]["stop_event"].set()
        del self.threads[name]
        self.log(f"⏹️ Đã dừng: {name}", name)
        self.after(1000, self.refresh_profiles)
        self.after(1500, self.refresh_logs_tabs)

    # --- LOGS FRAME ---
    def create_logs_frame(self):
        """Tạo frame nhật ký với tabs cho từng profile"""
        frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        self.frames["logs"] = frame
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(1, weight=1)
        
        # Header
        ctk.CTkLabel(frame, text="📋 Nhật Ký Hoạt Động", font=ctk.CTkFont(size=24, weight="bold")).grid(row=0, column=0, sticky="w", pady=(0, 20))
        
        # Tabview cho logs
        self.logs_tabview = ctk.CTkTabview(frame, fg_color="#1e1e2e", corner_radius=12,
                                            segmented_button_fg_color="#252535",
                                            segmented_button_selected_color="#0f3460",
                                            segmented_button_unselected_color="#1e1e2e")
        self.logs_tabview.grid(row=1, column=0, sticky="nsew")
        
        self.profile_log_textboxes = {}
        self.refresh_logs_tabs()
        
        # Clear buttons
        btn_frame = ctk.CTkFrame(frame, fg_color="transparent")
        btn_frame.grid(row=2, column=0, sticky="ew", pady=(15, 0))
        
        ctk.CTkButton(btn_frame, text="🗑️ Xóa log hiện tại", command=self.clear_current_log, width=150, height=38,
                      fg_color="#f44336", hover_color="#d32f2f").pack(side="left", padx=5)
        ctk.CTkButton(btn_frame, text="🗑️ Xóa tất cả log", command=self.clear_all_logs, width=150, height=38,
                      fg_color="#FF9800", hover_color="#F57C00").pack(side="left", padx=5)

    def refresh_logs_tabs(self):
        """Refresh các tab log - tạo tab cho profile đang chạy"""
        # Lưu lại nội dung log cũ
        old_logs = {}
        for name, textbox in self.profile_log_textboxes.items():
            try:
                old_logs[name] = textbox.get("1.0", "end").strip()
            except:
                pass
        
        # Lưu log tab "Tất cả"
        all_log_content = ""
        if hasattr(self, 'log_all_textbox'):
            try:
                all_log_content = self.log_all_textbox.get("1.0", "end").strip()
            except:
                pass
        
        # Xóa tất cả tabs cũ
        for tab_name in list(self.logs_tabview._tab_dict.keys()):
            self.logs_tabview.delete(tab_name)
        
        self.profile_log_textboxes = {}
        
        # Tab "Tất cả" - luôn hiển thị
        all_tab = self.logs_tabview.add("📋 Tất cả")
        all_tab.grid_columnconfigure(0, weight=1)
        all_tab.grid_rowconfigure(0, weight=1)
        
        self.log_all_textbox = ctk.CTkTextbox(all_tab, font=ctk.CTkFont(family="Consolas", size=11), 
                                               state="disabled", wrap="word")
        self.log_all_textbox.grid(row=0, column=0, sticky="nsew", padx=5, pady=5)
        
        # Khôi phục nội dung log "Tất cả"
        if all_log_content:
            self.log_all_textbox.configure(state="normal")
            self.log_all_textbox.insert("1.0", all_log_content)
            self.log_all_textbox.see("end")
            self.log_all_textbox.configure(state="disabled")
        
        # Tạo tab cho từng profile đang chạy
        for profile_name in self.threads.keys():
            tab = self.logs_tabview.add(f"👤 {profile_name}")
            tab.grid_columnconfigure(0, weight=1)
            tab.grid_rowconfigure(0, weight=1)
            
            textbox = ctk.CTkTextbox(tab, font=ctk.CTkFont(family="Consolas", size=11), 
                                      state="disabled", wrap="word")
            textbox.grid(row=0, column=0, sticky="nsew", padx=5, pady=5)
            
            # Khôi phục nội dung log cũ nếu có
            if profile_name in old_logs and old_logs[profile_name]:
                textbox.configure(state="normal")
                textbox.insert("1.0", old_logs[profile_name])
                textbox.see("end")
                textbox.configure(state="disabled")
            
            self.profile_log_textboxes[profile_name] = textbox
        
        # Nếu không có profile nào đang chạy, hiển thị thông báo
        if not self.threads:
            info_tab = self.logs_tabview.add("ℹ️ Thông tin")
            info_label = ctk.CTkLabel(info_tab, 
                text="Chưa có profile nào đang chạy.\n\nKhi bạn chạy một profile, tab log riêng sẽ xuất hiện ở đây.",
                font=ctk.CTkFont(size=13), text_color="#888888")
            info_label.pack(expand=True)

    def auto_refresh_logs(self):
        """Tự động cập nhật badge số profile đang chạy"""
        running_count = len(self.threads)
        if running_count > 0:
            self.nav_buttons["logs"].configure(text=f"📋 Nhật Ký ({running_count})")
        else:
            self.nav_buttons["logs"].configure(text="📋 Nhật Ký")
        self.after(3000, self.auto_refresh_logs)

    def clear_current_log(self):
        """Xóa log của tab hiện tại"""
        current_tab = self.logs_tabview.get()
        if "Tất cả" in current_tab:
            if messagebox.askyesno("Xác nhận", "Xóa tất cả log chung?"):
                self.log_all_textbox.configure(state="normal")
                self.log_all_textbox.delete("1.0", "end")
                self.log_all_textbox.configure(state="disabled")
        else:
            # Tìm profile name từ tab name
            for name, textbox in self.profile_log_textboxes.items():
                if name in current_tab:
                    if messagebox.askyesno("Xác nhận", f"Xóa log của {name}?"):
                        textbox.configure(state="normal")
                        textbox.delete("1.0", "end")
                        textbox.configure(state="disabled")
                    break

    def clear_all_logs(self):
        """Xóa tất cả logs"""
        if messagebox.askyesno("Xác nhận", "Xóa TẤT CẢ log?"):
            self.log_all_textbox.configure(state="normal")
            self.log_all_textbox.delete("1.0", "end")
            self.log_all_textbox.configure(state="disabled")
            
            for textbox in self.profile_log_textboxes.values():
                textbox.configure(state="normal")
                textbox.delete("1.0", "end")
                textbox.configure(state="disabled")

    # --- API FRAME ---
    def create_api_frame(self):
        frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        self.frames["api"] = frame
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(1, weight=1)
        
        ctk.CTkLabel(frame, text="🔑 Quản Lý API Keys", font=ctk.CTkFont(size=24, weight="bold")).grid(row=0, column=0, sticky="w", pady=(0, 20))
        
        add_frame = ctk.CTkFrame(frame, fg_color="#1e1e2e", corner_radius=12)
        add_frame.grid(row=0, column=0, sticky="ew", pady=(40, 15))
        add_frame.grid_columnconfigure(1, weight=1)
        
        ctk.CTkLabel(add_frame, text="API Key:", font=ctk.CTkFont(size=13)).grid(row=0, column=0, padx=15, pady=15)
        self.ent_api = ctk.CTkEntry(add_frame, placeholder_text="sk-...", height=38, show="•")
        self.ent_api.grid(row=0, column=1, padx=10, pady=15, sticky="ew")
        ctk.CTkButton(add_frame, text="➕ Thêm", command=self.add_api, width=100, height=38,
                      fg_color="#4CAF50", hover_color="#45a049").grid(row=0, column=2, padx=15, pady=15)
        
        list_frame = ctk.CTkFrame(frame, fg_color="#1e1e2e", corner_radius=12)
        list_frame.grid(row=1, column=0, sticky="nsew", pady=(0, 15))
        list_frame.grid_columnconfigure(0, weight=1)
        list_frame.grid_rowconfigure(0, weight=1)
        
        self.api_scroll = ctk.CTkScrollableFrame(list_frame, fg_color="transparent")
        self.api_scroll.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
        self.api_scroll.grid_columnconfigure(0, weight=1)
        
        btn_frame = ctk.CTkFrame(frame, fg_color="transparent")
        btn_frame.grid(row=2, column=0, sticky="ew")
        
        ctk.CTkButton(btn_frame, text="🔄 Kích hoạt lại tất cả", command=self.reactivate_all_keys, width=180, height=38,
                      fg_color="#4CAF50", hover_color="#45a049").pack(side="left", padx=5)
        ctk.CTkButton(btn_frame, text="🗑️ Xóa keys chết", command=self.clean_dead_keys, width=150, height=38,
                      fg_color="#f44336", hover_color="#d32f2f").pack(side="left", padx=5)
        
        self.refresh_api_ui()

    def refresh_api_ui(self):
        for widget in self.api_scroll.winfo_children():
            widget.destroy()
        
        if not self.data["api_keys"]:
            ctk.CTkLabel(self.api_scroll, text="Chưa có API key nào", text_color="#666666").pack(pady=20)
            return
        
        for idx, key in enumerate(self.data["api_keys"]):
            if key not in bot_core.API_STATUS_MAP:
                bot_core.API_STATUS_MAP[key] = {"active": True, "cooldown_until": None, "error_count": 0, "usage_count": 0}
            
            info = bot_core.API_STATUS_MAP[key]
            row = ctk.CTkFrame(self.api_scroll, fg_color="#2a2a3e" if idx % 2 == 0 else "#252535", corner_radius=8, height=50)
            row.pack(fill="x", pady=2)
            row.pack_propagate(False)
            
            ctk.CTkLabel(row, text=f"🔑 ...{key[-12:]}", font=ctk.CTkFont(family="Consolas", size=12)).pack(side="left", padx=15)
            ctk.CTkLabel(row, text=f"({info.get('usage_count', 0)} lần)", font=ctk.CTkFont(size=11), text_color="#888888").pack(side="left", padx=10)
            
            ctk.CTkButton(row, text="❌", width=35, height=30, fg_color="#f44336", hover_color="#d32f2f",
                          command=partial(self.del_api, key)).pack(side="right", padx=10)
            
            if info.get("cooldown_until") and datetime.now() < info["cooldown_until"]:
                remaining = (info["cooldown_until"] - datetime.now()).seconds // 60
                status_btn = ctk.CTkButton(row, text=f"⏳ COOLDOWN ({remaining}p)", width=140, height=30,
                                           fg_color="#FF9800", hover_color="#F57C00", command=partial(self.toggle_api, key))
            elif info.get("active", True):
                status_btn = ctk.CTkButton(row, text="✅ SẴN SÀNG", width=140, height=30,
                                           fg_color="#4CAF50", hover_color="#45a049", command=partial(self.toggle_api, key))
            else:
                status_btn = ctk.CTkButton(row, text="⛔ ĐANG TẮT", width=140, height=30,
                                           fg_color="#f44336", hover_color="#d32f2f", command=partial(self.toggle_api, key))
            status_btn.pack(side="right", padx=5)

    def add_api(self):
        key = self.ent_api.get().strip()
        if key and key not in self.data["api_keys"]:
            self.data["api_keys"].append(key)
            bot_core.API_STATUS_MAP[key] = {"active": True, "cooldown_until": None, "error_count": 0, "usage_count": 0}
            self.save_data()
            self.ent_api.delete(0, "end")
            self.refresh_api_ui()
            self.log(f"✅ Đã thêm API: ...{key[-6:]}")
        elif key in self.data["api_keys"]:
            messagebox.showwarning("Trùng", "API này đã có rồi!")

    def del_api(self, key):
        if messagebox.askyesno("Xóa", "Xóa API key này?"):
            self.data["api_keys"].remove(key)
            if key in bot_core.API_STATUS_MAP:
                del bot_core.API_STATUS_MAP[key]
            self.save_data()
            self.refresh_api_ui()

    def toggle_api(self, key):
        if key not in bot_core.API_STATUS_MAP:
            bot_core.API_STATUS_MAP[key] = {"active": True, "cooldown_until": None, "error_count": 0, "usage_count": 0}
        info = bot_core.API_STATUS_MAP[key]
        info["active"] = not info.get("active", True)
        if info["active"]:
            info["cooldown_until"] = None
            info["error_count"] = 0
        self.save_data()  # Lưu trạng thái
        self.refresh_api_ui()

    def reactivate_all_keys(self):
        if messagebox.askyesno("Xác nhận", "Kích hoạt lại tất cả API keys?"):
            for key in self.data["api_keys"]:
                if key in bot_core.API_STATUS_MAP:
                    bot_core.API_STATUS_MAP[key]["active"] = True
                    bot_core.API_STATUS_MAP[key]["cooldown_until"] = None
                    bot_core.API_STATUS_MAP[key]["error_count"] = 0
            self.save_data()  # Lưu trạng thái
            self.refresh_api_ui()
            self.log("🔄 Đã kích hoạt lại tất cả keys")

    def clean_dead_keys(self):
        if messagebox.askyesno("Xác nhận", "Xóa tất cả keys đang tắt?"):
            alive = [k for k in self.data["api_keys"] if k not in bot_core.API_STATUS_MAP or 
                     bot_core.API_STATUS_MAP[k].get("active", True) or bot_core.API_STATUS_MAP[k].get("cooldown_until")]
            removed = len(self.data["api_keys"]) - len(alive)
            self.data["api_keys"] = alive
            self.save_data()
            self.refresh_api_ui()
            self.log(f"🗑️ Đã xóa {removed} keys")

    def auto_refresh_api(self):
        self.refresh_api_ui()
        self.after(10000, self.auto_refresh_api)

    # --- PROMPT FRAME ---
    def create_prompt_frame(self):
        frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        self.frames["prompt"] = frame
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(1, weight=1)
        
        ctk.CTkLabel(frame, text="💬 Nhân Cách Bot", font=ctk.CTkFont(size=24, weight="bold")).grid(row=0, column=0, sticky="w", pady=(0, 20))
        
        prompt_frame = ctk.CTkFrame(frame, fg_color="#1e1e2e", corner_radius=12)
        prompt_frame.grid(row=1, column=0, sticky="nsew", pady=(0, 15))
        prompt_frame.grid_columnconfigure(0, weight=1)
        prompt_frame.grid_rowconfigure(1, weight=1)
        
        ctk.CTkLabel(prompt_frame, text="System Prompt (Nhân cách chính)", font=ctk.CTkFont(size=14, weight="bold")).grid(row=0, column=0, sticky="w", padx=15, pady=(15, 5))
        self.txt_nhan_cach = ctk.CTkTextbox(prompt_frame, font=ctk.CTkFont(size=12), wrap="word")
        self.txt_nhan_cach.grid(row=1, column=0, sticky="nsew", padx=15, pady=(0, 15))
        self.txt_nhan_cach.insert("1.0", self.data.get("nhan_cach", bot_core.DEFAULT_NHAN_CACH))
        
        note_frame = ctk.CTkFrame(frame, fg_color="#1e1e2e", corner_radius=12)
        note_frame.grid(row=2, column=0, sticky="ew", pady=(0, 15))
        note_frame.grid_columnconfigure(0, weight=1)
        
        ctk.CTkLabel(note_frame, text="Lưu ý cuối (Nhắc nhở trước khi trả lời)", font=ctk.CTkFont(size=14, weight="bold")).grid(row=0, column=0, sticky="w", padx=15, pady=(15, 5))
        self.txt_luu_y = ctk.CTkTextbox(note_frame, height=80, font=ctk.CTkFont(size=12), wrap="word")
        self.txt_luu_y.grid(row=1, column=0, sticky="ew", padx=15, pady=(0, 15))
        self.txt_luu_y.insert("1.0", self.data.get("luu_y", bot_core.DEFAULT_LUU_Y))
        
        btn_frame = ctk.CTkFrame(frame, fg_color="transparent")
        btn_frame.grid(row=3, column=0, sticky="ew")
        
        ctk.CTkButton(btn_frame, text="💾 Lưu thay đổi", command=self.save_prompts, width=150, height=40,
                      fg_color="#4CAF50", hover_color="#45a049", font=ctk.CTkFont(size=13, weight="bold")).pack(side="left", padx=5)
        ctk.CTkButton(btn_frame, text="🔄 Reset mặc định", command=self.reset_prompts, width=150, height=40,
                      fg_color="#FF9800", hover_color="#F57C00", font=ctk.CTkFont(size=13, weight="bold")).pack(side="left", padx=5)
        
        ctk.CTkLabel(frame, text="💡 Thay đổi áp dụng ngay cho tin nhắn tiếp theo (không cần restart)", 
                     font=ctk.CTkFont(size=11), text_color="#888888").grid(row=4, column=0, pady=10)

    def save_prompts(self):
        nhan_cach = self.txt_nhan_cach.get("1.0", "end").strip()
        luu_y = self.txt_luu_y.get("1.0", "end").strip()
        self.data["nhan_cach"] = nhan_cach
        self.data["luu_y"] = luu_y
        self.save_data()
        bot_core.set_prompts(nhan_cach, luu_y)
        self.log("✅ Đã lưu nhân cách bot")
        messagebox.showinfo("Thành công", "Đã lưu thay đổi!")

    def reset_prompts(self):
        if messagebox.askyesno("Xác nhận", "Reset về mặc định?"):
            self.txt_nhan_cach.delete("1.0", "end")
            self.txt_nhan_cach.insert("1.0", bot_core.DEFAULT_NHAN_CACH)
            self.txt_luu_y.delete("1.0", "end")
            self.txt_luu_y.insert("1.0", bot_core.DEFAULT_LUU_Y)
            self.save_prompts()

    # --- PRODUCT FRAME ---
    def create_product_frame(self):
        """Tạo frame quản lý sản phẩm tư vấn"""
        frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        self.frames["product"] = frame
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(2, weight=1)
        
        # Header
        ctk.CTkLabel(frame, text="🛒 Quản Lý Sản Phẩm", font=ctk.CTkFont(size=24, weight="bold")).grid(row=0, column=0, sticky="w", pady=(0, 20))
        
        # Toggle settings
        toggle_frame = ctk.CTkFrame(frame, fg_color="#1e1e2e", corner_radius=12)
        toggle_frame.grid(row=1, column=0, sticky="ew", pady=(0, 15))
        toggle_frame.grid_columnconfigure(1, weight=1)
        
        # Toggle bật/tắt tư vấn sản phẩm
        self.product_enabled_var = ctk.BooleanVar(value=self.data["product_settings"]["enabled"])
        ctk.CTkLabel(toggle_frame, text="🔄 Bật tư vấn sản phẩm:", font=ctk.CTkFont(size=14)).grid(row=0, column=0, padx=20, pady=15, sticky="w")
        self.product_toggle = ctk.CTkSwitch(toggle_frame, text="", variable=self.product_enabled_var, 
                                             command=self.toggle_product_feature, onvalue=True, offvalue=False)
        self.product_toggle.grid(row=0, column=1, padx=20, pady=15, sticky="w")
        
        # Toggle gửi link
        self.send_link_var = ctk.BooleanVar(value=self.data["product_settings"]["send_link"])
        ctk.CTkLabel(toggle_frame, text="🔗 Gửi kèm link sản phẩm:", font=ctk.CTkFont(size=14)).grid(row=1, column=0, padx=20, pady=(0, 15), sticky="w")
        self.link_toggle = ctk.CTkSwitch(toggle_frame, text="", variable=self.send_link_var,
                                          command=self.toggle_send_link, onvalue=True, offvalue=False)
        self.link_toggle.grid(row=1, column=1, padx=20, pady=(0, 15), sticky="w")
        
        # Dropdown chọn chế độ bán hàng
        ctk.CTkLabel(toggle_frame, text="🎯 Chế độ bán hàng:", font=ctk.CTkFont(size=14)).grid(row=2, column=0, padx=20, pady=(0, 15), sticky="w")
        
        mode_frame = ctk.CTkFrame(toggle_frame, fg_color="transparent")
        mode_frame.grid(row=2, column=1, padx=20, pady=(0, 15), sticky="w")
        
        current_mode = self.data["product_settings"].get("mode", "consult_sell")
        self.product_mode_var = ctk.StringVar(value=current_mode)
        
        self.mode_dropdown = ctk.CTkOptionMenu(
            mode_frame, 
            values=["consult_sell", "sell_only"],
            variable=self.product_mode_var,
            command=self.change_product_mode,
            width=200,
            height=32,
            fg_color="#2a2a3e",
            button_color="#0f3460",
            button_hover_color="#1a4a7a",
            dropdown_fg_color="#2a2a3e",
            dropdown_hover_color="#0f3460"
        )
        self.mode_dropdown.pack(side="left")
        
        # Label mô tả chế độ
        self.mode_desc_label = ctk.CTkLabel(mode_frame, text="", font=ctk.CTkFont(size=11), text_color="#888888")
        self.mode_desc_label.pack(side="left", padx=(10, 0))
        self._update_mode_description()
        
        # Toggle lịch hẹn gọi điện
        self.appointment_var = ctk.BooleanVar(value=self.data["product_settings"].get("appointment_enabled", False))
        ctk.CTkLabel(toggle_frame, text="📅 Lên lịch hẹn gọi điện:", font=ctk.CTkFont(size=14)).grid(row=3, column=0, padx=20, pady=(0, 15), sticky="w")
        self.appointment_toggle = ctk.CTkSwitch(toggle_frame, text="", variable=self.appointment_var,
                                                 command=self.toggle_appointment, onvalue=True, offvalue=False)
        self.appointment_toggle.grid(row=3, column=1, padx=20, pady=(0, 15), sticky="w")
        
        # Danh sách sản phẩm
        list_frame = ctk.CTkFrame(frame, fg_color="#1e1e2e", corner_radius=12)
        list_frame.grid(row=2, column=0, sticky="nsew", pady=(0, 15))
        list_frame.grid_columnconfigure(0, weight=1)
        list_frame.grid_rowconfigure(1, weight=1)
        
        ctk.CTkLabel(list_frame, text="📦 Danh sách sản phẩm", font=ctk.CTkFont(size=14, weight="bold")).grid(row=0, column=0, sticky="w", padx=15, pady=(15, 10))
        
        self.product_scroll = ctk.CTkScrollableFrame(list_frame, fg_color="transparent")
        self.product_scroll.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))
        self.product_scroll.grid_columnconfigure(0, weight=1)
        
        # Buttons
        btn_frame = ctk.CTkFrame(frame, fg_color="transparent")
        btn_frame.grid(row=3, column=0, sticky="ew")
        
        ctk.CTkButton(btn_frame, text="➕ Thêm sản phẩm", command=self.add_product, width=150, height=40,
                      fg_color="#4CAF50", hover_color="#45a049", font=ctk.CTkFont(size=13, weight="bold")).pack(side="left", padx=5)
        ctk.CTkButton(btn_frame, text="📂 Mở thư mục", command=self.open_product_folder, width=150, height=40,
                      fg_color="#2196F3", hover_color="#1976D2", font=ctk.CTkFont(size=13, weight="bold")).pack(side="left", padx=5)
        ctk.CTkButton(btn_frame, text="🔄 Làm mới", command=self.refresh_products, width=120, height=40,
                      fg_color="#FF9800", hover_color="#F57C00", font=ctk.CTkFont(size=13, weight="bold")).pack(side="left", padx=5)
        
        # Hướng dẫn
        hint_frame = ctk.CTkFrame(frame, fg_color="#1e1e2e", corner_radius=12)
        hint_frame.grid(row=4, column=0, sticky="ew", pady=(15, 0))
        
        hints = [
            "💡 Mỗi sản phẩm là 1 thư mục trong 'san_pham/'",
            "💡 Trong thư mục cần có: mo_ta.txt và các file ảnh (.png, .jpg)",
            "💡 Format mo_ta.txt: TEN: ... | GIA: ... | MO_TA: ... | LINK: ..."
        ]
        for hint in hints:
            ctk.CTkLabel(hint_frame, text=hint, font=ctk.CTkFont(size=11), text_color="#888888", anchor="w").pack(fill="x", padx=20, pady=3)
        
        # Load danh sách sản phẩm
        self.refresh_products()

    def toggle_product_feature(self):
        """Bật/tắt chức năng tư vấn sản phẩm"""
        self.data["product_settings"]["enabled"] = self.product_enabled_var.get()
        self.save_data()
        self._sync_product_settings()
        status = "BẬT" if self.product_enabled_var.get() else "TẮT"
        self.log(f"🛒 Tư vấn sản phẩm: {status}")

    def toggle_send_link(self):
        """Bật/tắt gửi link sản phẩm"""
        self.data["product_settings"]["send_link"] = self.send_link_var.get()
        self.save_data()
        self._sync_product_settings()
        status = "BẬT" if self.send_link_var.get() else "TẮT"
        self.log(f"🔗 Gửi link sản phẩm: {status}")

    def change_product_mode(self, mode):
        """Đổi chế độ bán hàng"""
        self.data["product_settings"]["mode"] = mode
        self.save_data()
        self._sync_product_settings()
        self._update_mode_description()
        mode_name = "Tư vấn + Bán hàng" if mode == "consult_sell" else "Chỉ bán hàng"
        self.log(f"🎯 Chế độ bán hàng: {mode_name}")

    def _update_mode_description(self):
        """Cập nhật mô tả chế độ"""
        mode = self.product_mode_var.get()
        if mode == "consult_sell":
            desc = "(Trò chuyện + đan xen giới thiệu SP)"
        else:
            desc = "(Chỉ tập trung tư vấn sản phẩm)"
        self.mode_desc_label.configure(text=desc)

    def toggle_appointment(self):
        """Bật/tắt lên lịch hẹn gọi điện"""
        self.data["product_settings"]["appointment_enabled"] = self.appointment_var.get()
        self.save_data()
        bot_core.set_appointment_settings(self.appointment_var.get())
        status = "BẬT" if self.appointment_var.get() else "TẮT"
        self.log(f"📅 Lịch hẹn gọi điện: {status}")

    def _sync_product_settings(self):
        """Đồng bộ settings sản phẩm với bot_core"""
        bot_core.set_product_settings(
            self.data["product_settings"]["enabled"],
            self.data["product_settings"]["send_link"],
            self.data["product_settings"]["active_products"],
            self.data["product_settings"].get("mode", "consult_sell")
        )

    def get_all_products(self):
        """Lấy danh sách tất cả sản phẩm từ thư mục san_pham"""
        products = []
        product_dir = "san_pham"
        if os.path.exists(product_dir):
            for folder in os.listdir(product_dir):
                folder_path = os.path.join(product_dir, folder)
                if os.path.isdir(folder_path):
                    # Kiểm tra có file mo_ta.txt không
                    mo_ta_path = os.path.join(folder_path, "mo_ta.txt")
                    has_desc = os.path.exists(mo_ta_path)
                    
                    # Đếm số ảnh
                    images = [f for f in os.listdir(folder_path) if f.lower().endswith(('.png', '.jpg', '.jpeg', '.gif'))]
                    
                    products.append({
                        "name": folder,
                        "path": folder_path,
                        "has_desc": has_desc,
                        "image_count": len(images)
                    })
        return products

    def refresh_products(self):
        """Làm mới danh sách sản phẩm"""
        # Xóa widgets cũ
        for widget in self.product_scroll.winfo_children():
            widget.destroy()
        
        products = self.get_all_products()
        active_products = self.data["product_settings"].get("active_products", [])
        
        if not products:
            ctk.CTkLabel(self.product_scroll, text="Chưa có sản phẩm nào.\nNhấn 'Thêm sản phẩm' để tạo mới.", 
                        text_color="#666666", font=ctk.CTkFont(size=13)).pack(pady=30)
            return
        
        for idx, product in enumerate(products):
            row = ctk.CTkFrame(self.product_scroll, fg_color="#2a2a3e" if idx % 2 == 0 else "#252535", corner_radius=8, height=60)
            row.pack(fill="x", pady=2)
            row.pack_propagate(False)
            
            # Checkbox bật/tắt
            is_active = product["name"] in active_products
            var = ctk.BooleanVar(value=is_active)
            cb = ctk.CTkCheckBox(row, text="", variable=var, width=30,
                                 command=lambda p=product["name"], v=var: self.toggle_product(p, v))
            cb.pack(side="left", padx=10)
            
            # Tên sản phẩm
            ctk.CTkLabel(row, text=f"📦 {product['name']}", font=ctk.CTkFont(size=13), anchor="w").pack(side="left", padx=10, fill="x", expand=True)
            
            # Thông tin
            info_text = f"{'✅' if product['has_desc'] else '❌'} mô tả | 🖼️ {product['image_count']} ảnh"
            ctk.CTkLabel(row, text=info_text, font=ctk.CTkFont(size=11), text_color="#888888").pack(side="left", padx=10)
            
            # Nút xóa
            ctk.CTkButton(row, text="🗑️", width=35, height=30, fg_color="#f44336", hover_color="#d32f2f",
                          command=lambda p=product["name"]: self.delete_product(p)).pack(side="right", padx=10)
            
            # Nút sửa
            ctk.CTkButton(row, text="✏️", width=35, height=30, fg_color="#2196F3", hover_color="#1976D2",
                          command=lambda p=product["path"]: self.edit_product(p)).pack(side="right", padx=5)

    def toggle_product(self, product_name, var):
        """Bật/tắt sản phẩm trong danh sách active"""
        active = self.data["product_settings"].get("active_products", [])
        if var.get():
            if product_name not in active:
                active.append(product_name)
        else:
            if product_name in active:
                active.remove(product_name)
        self.data["product_settings"]["active_products"] = active
        self.save_data()
        self._sync_product_settings()

    def add_product(self):
        """Thêm sản phẩm mới"""
        dialog = ctk.CTkInputDialog(text="Nhập tên sản phẩm (không dấu, dùng _ thay khoảng trắng):", title="Thêm sản phẩm")
        name = dialog.get_input()
        
        if name:
            # Chuẩn hóa tên
            name = name.strip().replace(" ", "_")
            folder_path = os.path.join("san_pham", name)
            
            if os.path.exists(folder_path):
                messagebox.showwarning("Lỗi", "Sản phẩm này đã tồn tại!")
                return
            
            # Tạo thư mục và file mẫu
            os.makedirs(folder_path)
            
            # Tạo file mo_ta.txt mẫu
            mo_ta_path = os.path.join(folder_path, "mo_ta.txt")
            with open(mo_ta_path, "w", encoding="utf-8") as f:
                f.write(f"TEN: {name}\n")
                f.write("GIA: 0đ\n")
                f.write("MO_TA: Mô tả sản phẩm ở đây\n")
                f.write("LINK: \n")
            
            self.log(f"✅ Đã tạo sản phẩm: {name}")
            self.refresh_products()
            
            # Mở thư mục để thêm ảnh
            if messagebox.askyesno("Thành công", f"Đã tạo sản phẩm '{name}'.\nMở thư mục để thêm ảnh?"):
                os.startfile(folder_path)

    def delete_product(self, product_name):
        """Xóa sản phẩm"""
        if messagebox.askyesno("Xác nhận", f"Xóa sản phẩm '{product_name}'?\nThao tác này không thể hoàn tác!"):
            import shutil
            folder_path = os.path.join("san_pham", product_name)
            try:
                shutil.rmtree(folder_path)
                # Xóa khỏi active list
                active = self.data["product_settings"].get("active_products", [])
                if product_name in active:
                    active.remove(product_name)
                self.save_data()
                self.log(f"🗑️ Đã xóa sản phẩm: {product_name}")
                self.refresh_products()
            except Exception as e:
                messagebox.showerror("Lỗi", f"Không thể xóa: {e}")

    def edit_product(self, folder_path):
        """Mở thư mục sản phẩm để chỉnh sửa"""
        os.startfile(folder_path)

    def open_product_folder(self):
        """Mở thư mục san_pham"""
        if not os.path.exists("san_pham"):
            os.makedirs("san_pham")
        os.startfile("san_pham")

    # --- SETTINGS FRAME ---
    def create_settings_frame(self):
        frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        self.frames["settings"] = frame
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(1, weight=1)
        
        ctk.CTkLabel(frame, text="⚙️ Cài Đặt", font=ctk.CTkFont(size=24, weight="bold")).grid(row=0, column=0, sticky="w", pady=(0, 20))
        
        # Scrollable container cho toàn bộ settings
        settings_scroll = ctk.CTkScrollableFrame(frame, fg_color="transparent")
        settings_scroll.grid(row=1, column=0, sticky="nsew")
        settings_scroll.grid_columnconfigure(0, weight=1)
        
        # --- Mô tả trường thông tin khách hàng (đưa lên trên) ---
        customer_frame = ctk.CTkFrame(settings_scroll, fg_color="#1e1e2e", corner_radius=12)
        customer_frame.pack(fill="x", pady=(0, 15))
        customer_frame.grid_columnconfigure(1, weight=1)
        
        ctk.CTkLabel(customer_frame, text="👤 Mô tả trường thông tin khách hàng", font=ctk.CTkFont(size=16, weight="bold")).grid(row=0, column=0, columnspan=2, sticky="w", padx=20, pady=(20, 5))
        ctk.CTkLabel(customer_frame, text="(Tùy chỉnh cách AI trích xuất thông tin)", font=ctk.CTkFont(size=11), text_color="#888888").grid(row=1, column=0, columnspan=2, sticky="w", padx=20, pady=(0, 10))
        
        field_desc = self.data.get("customer_field_descriptions", bot_core.get_customer_field_descriptions())
        
        self.customer_field_entries = {}
        field_labels = [
            ("ten", "Tên:"),
            ("sdt", "SĐT:"),
            ("dia_chi", "Địa chỉ:"),
            ("so_thich", "Sở thích:"),
            ("dac_diem", "Đặc điểm:"),
            ("ghi_chu", "Ghi chú:")
        ]
        
        for idx, (field_key, label_text) in enumerate(field_labels):
            ctk.CTkLabel(customer_frame, text=label_text, font=ctk.CTkFont(size=12)).grid(row=idx+2, column=0, sticky="w", padx=20, pady=5)
            entry = ctk.CTkEntry(customer_frame, height=32, placeholder_text=f"Mô tả cho {label_text.lower()}")
            entry.insert(0, field_desc.get(field_key, ""))
            entry.grid(row=idx+2, column=1, sticky="ew", padx=(10, 20), pady=5)
            self.customer_field_entries[field_key] = entry
        
        btn_customer_frame = ctk.CTkFrame(customer_frame, fg_color="transparent")
        btn_customer_frame.grid(row=len(field_labels)+2, column=0, columnspan=2, pady=15)
        
        ctk.CTkButton(btn_customer_frame, text="💾 Lưu mô tả", command=self.save_customer_field_descriptions, width=150, height=38,
                      fg_color="#4CAF50", hover_color="#45a049").pack(side="left", padx=10)
        ctk.CTkButton(btn_customer_frame, text="🔄 Reset mặc định", command=self.reset_customer_field_descriptions, width=150, height=38,
                      fg_color="#FF9800", hover_color="#F57C00").pack(side="left", padx=10)
        
        # --- Cài đặt Context ---
        ctx_frame = ctk.CTkFrame(settings_scroll, fg_color="#1e1e2e", corner_radius=12)
        ctx_frame.pack(fill="x", pady=(0, 15))
        
        ctk.CTkLabel(ctx_frame, text="📝 Cài đặt lịch sử chat (Context)", font=ctk.CTkFont(size=16, weight="bold")).grid(row=0, column=0, columnspan=4, sticky="w", padx=20, pady=(20, 15))
        
        ctx = self.data.get("context_settings", bot_core.get_context_settings())
        
        # Row 1: Số tin tối thiểu
        row1 = ctk.CTkFrame(ctx_frame, fg_color="transparent")
        row1.grid(row=1, column=0, columnspan=4, sticky="w", padx=20, pady=5)
        ctk.CTkLabel(row1, text="Số tin nhắn tối thiểu:", font=ctk.CTkFont(size=13)).pack(side="left")
        self.spin_min = ctk.CTkEntry(row1, width=80, height=35)
        self.spin_min.insert(0, str(ctx.get("min_messages", 3)))
        self.spin_min.pack(side="left", padx=10)
        ctk.CTkLabel(row1, text="tin", text_color="#888888").pack(side="left")
        ctk.CTkLabel(row1, text="  •  Đảm bảo bot luôn có đủ ngữ cảnh", font=ctk.CTkFont(size=11), text_color="#666666").pack(side="left", padx=10)
        
        # Row 2: Số tin tối đa
        row2 = ctk.CTkFrame(ctx_frame, fg_color="transparent")
        row2.grid(row=2, column=0, columnspan=4, sticky="w", padx=20, pady=5)
        ctk.CTkLabel(row2, text="Số tin nhắn tối đa:", font=ctk.CTkFont(size=13)).pack(side="left")
        self.spin_max = ctk.CTkEntry(row2, width=80, height=35)
        self.spin_max.insert(0, str(ctx.get("max_messages", 10)))
        self.spin_max.pack(side="left", padx=10)
        ctk.CTkLabel(row2, text="tin", text_color="#888888").pack(side="left")
        ctk.CTkLabel(row2, text="  •  Giới hạn số tin gửi cho AI (tiết kiệm token)", font=ctk.CTkFont(size=11), text_color="#666666").pack(side="left", padx=10)
        
        # Row 3: Giới hạn ký tự
        row3 = ctk.CTkFrame(ctx_frame, fg_color="transparent")
        row3.grid(row=3, column=0, columnspan=4, sticky="w", padx=20, pady=5)
        ctk.CTkLabel(row3, text="Giới hạn ký tự:", font=ctk.CTkFont(size=13)).pack(side="left")
        self.spin_chars = ctk.CTkEntry(row3, width=80, height=35)
        self.spin_chars.insert(0, str(ctx.get("max_chars", 2000)))
        self.spin_chars.pack(side="left", padx=10)
        ctk.CTkLabel(row3, text="ký tự", text_color="#888888").pack(side="left")
        ctk.CTkLabel(row3, text="  •  Cắt bớt nếu tổng nội dung quá dài", font=ctk.CTkFont(size=11), text_color="#666666").pack(side="left", padx=10)
        
        btn_frame = ctk.CTkFrame(ctx_frame, fg_color="transparent")
        btn_frame.grid(row=4, column=0, columnspan=4, pady=15)
        
        ctk.CTkButton(btn_frame, text="💾 Lưu cài đặt", command=self.save_context_settings, width=150, height=40,
                      fg_color="#4CAF50", hover_color="#45a049").pack(side="left", padx=10)
        ctk.CTkButton(btn_frame, text="🔄 Reset", command=self.reset_context_settings, width=120, height=40,
                      fg_color="#FF9800", hover_color="#F57C00").pack(side="left", padx=10)
        
        self.lbl_ctx_current = ctk.CTkLabel(settings_scroll, text="", font=ctk.CTkFont(size=12), text_color="#2196F3")
        self.lbl_ctx_current.pack(pady=10)
        self.update_context_display()
        
        # --- Cài đặt Temperature (Độ sáng tạo AI) ---
        temp_frame = ctk.CTkFrame(settings_scroll, fg_color="#1e1e2e", corner_radius=12)
        temp_frame.pack(fill="x", pady=(0, 15))
        
        ctk.CTkLabel(temp_frame, text="🎨 Độ sáng tạo AI (Temperature)", font=ctk.CTkFont(size=16, weight="bold")).grid(row=0, column=0, columnspan=4, sticky="w", padx=20, pady=(20, 5))
        ctk.CTkLabel(temp_frame, text="(0.0 = chính xác, 1.0 = sáng tạo cao)", font=ctk.CTkFont(size=11), text_color="#888888").grid(row=1, column=0, columnspan=4, sticky="w", padx=20, pady=(0, 10))
        
        temp_settings = self.data.get("temperature_settings", bot_core.get_temperature_settings())
        
        # Row 1: Temperature chat
        temp_row1 = ctk.CTkFrame(temp_frame, fg_color="transparent")
        temp_row1.grid(row=2, column=0, columnspan=4, sticky="w", padx=20, pady=5)
        ctk.CTkLabel(temp_row1, text="Chat với khách:", font=ctk.CTkFont(size=13)).pack(side="left")
        self.spin_temp_chat = ctk.CTkEntry(temp_row1, width=80, height=35)
        self.spin_temp_chat.insert(0, str(temp_settings.get("chat", 0.9)))
        self.spin_temp_chat.pack(side="left", padx=10)
        ctk.CTkLabel(temp_row1, text="  •  Cao hơn = trả lời đa dạng, tự nhiên hơn", font=ctk.CTkFont(size=11), text_color="#666666").pack(side="left", padx=10)
        
        # Row 2: Temperature extract
        temp_row2 = ctk.CTkFrame(temp_frame, fg_color="transparent")
        temp_row2.grid(row=3, column=0, columnspan=4, sticky="w", padx=20, pady=5)
        ctk.CTkLabel(temp_row2, text="Trích xuất thông tin:", font=ctk.CTkFont(size=13)).pack(side="left")
        self.spin_temp_extract = ctk.CTkEntry(temp_row2, width=80, height=35)
        self.spin_temp_extract.insert(0, str(temp_settings.get("extract", 0.1)))
        self.spin_temp_extract.pack(side="left", padx=10)
        ctk.CTkLabel(temp_row2, text="  •  Thấp hơn = trích xuất chính xác hơn", font=ctk.CTkFont(size=11), text_color="#666666").pack(side="left", padx=10)
        
        btn_temp_frame = ctk.CTkFrame(temp_frame, fg_color="transparent")
        btn_temp_frame.grid(row=4, column=0, columnspan=4, pady=15)
        
        ctk.CTkButton(btn_temp_frame, text="💾 Lưu cài đặt", command=self.save_temperature_settings, width=150, height=40,
                      fg_color="#4CAF50", hover_color="#45a049").pack(side="left", padx=10)
        ctk.CTkButton(btn_temp_frame, text="🔄 Reset", command=self.reset_temperature_settings, width=120, height=40,
                      fg_color="#FF9800", hover_color="#F57C00").pack(side="left", padx=10)
        
        # --- Tin nhắn khi lỗi ---
        error_frame = ctk.CTkFrame(settings_scroll, fg_color="#1e1e2e", corner_radius=12)
        error_frame.pack(fill="x", pady=(0, 15))
        error_frame.grid_columnconfigure(1, weight=1)
        
        ctk.CTkLabel(error_frame, text="⚠️ Tin nhắn khi gặp lỗi", font=ctk.CTkFont(size=16, weight="bold")).grid(row=0, column=0, columnspan=2, sticky="w", padx=20, pady=(20, 5))
        ctk.CTkLabel(error_frame, text="(Tin nhắn gửi cho khách khi API gặp sự cố)", font=ctk.CTkFont(size=11), text_color="#888888").grid(row=1, column=0, columnspan=2, sticky="w", padx=20, pady=(0, 10))
        
        error_msgs = self.data.get("error_messages", bot_core.get_error_messages())
        
        ctk.CTkLabel(error_frame, text="Hết API key:", font=ctk.CTkFont(size=12)).grid(row=2, column=0, sticky="w", padx=20, pady=5)
        self.entry_error_no_api = ctk.CTkEntry(error_frame, height=35)
        self.entry_error_no_api.insert(0, error_msgs.get("no_api", ""))
        self.entry_error_no_api.grid(row=2, column=1, sticky="ew", padx=(10, 20), pady=5)
        
        ctk.CTkLabel(error_frame, text="API lỗi liên tục:", font=ctk.CTkFont(size=12)).grid(row=3, column=0, sticky="w", padx=20, pady=5)
        self.entry_error_api_fail = ctk.CTkEntry(error_frame, height=35)
        self.entry_error_api_fail.insert(0, error_msgs.get("api_fail", ""))
        self.entry_error_api_fail.grid(row=3, column=1, sticky="ew", padx=(10, 20), pady=5)
        
        btn_error_frame = ctk.CTkFrame(error_frame, fg_color="transparent")
        btn_error_frame.grid(row=4, column=0, columnspan=2, pady=15)
        
        ctk.CTkButton(btn_error_frame, text="💾 Lưu tin nhắn", command=self.save_error_messages, width=150, height=40,
                      fg_color="#4CAF50", hover_color="#45a049").pack(side="left", padx=10)
        ctk.CTkButton(btn_error_frame, text="🔄 Reset", command=self.reset_error_messages, width=120, height=40,
                      fg_color="#FF9800", hover_color="#F57C00").pack(side="left", padx=10)

    def save_context_settings(self):
        try:
            min_msg = int(self.spin_min.get())
            max_msg = int(self.spin_max.get())
            max_chars = int(self.spin_chars.get())
            
            if min_msg > max_msg:
                return messagebox.showwarning("Lỗi", "Tối thiểu không được lớn hơn tối đa!")
            if min_msg < 1 or max_msg < 1:
                return messagebox.showwarning("Lỗi", "Số tin phải >= 1!")
            if max_chars < 100:
                return messagebox.showwarning("Lỗi", "Ký tự phải >= 100!")
            
            self.data["context_settings"] = {"min_messages": min_msg, "max_messages": max_msg, "max_chars": max_chars}
            self.save_data()
            bot_core.set_context_settings(max_chars, min_msg, max_msg)
            self.update_context_display()
            self.log(f"✅ Đã lưu: {min_msg}-{max_msg} tin, {max_chars} ký tự")
            messagebox.showinfo("Thành công", "Đã lưu cài đặt!")
        except ValueError:
            messagebox.showerror("Lỗi", "Vui lòng nhập số hợp lệ!")

    def reset_context_settings(self):
        if messagebox.askyesno("Xác nhận", "Reset về mặc định?"):
            self.spin_min.delete(0, "end")
            self.spin_min.insert(0, "3")
            self.spin_max.delete(0, "end")
            self.spin_max.insert(0, "10")
            self.spin_chars.delete(0, "end")
            self.spin_chars.insert(0, "2000")
            self.save_context_settings()

    def save_temperature_settings(self):
        """Lưu cài đặt temperature"""
        try:
            chat_temp = float(self.spin_temp_chat.get())
            extract_temp = float(self.spin_temp_extract.get())
            
            if not (0.0 <= chat_temp <= 1.0) or not (0.0 <= extract_temp <= 1.0):
                return messagebox.showwarning("Lỗi", "Temperature phải từ 0.0 đến 1.0!")
            
            self.data["temperature_settings"] = {"chat": chat_temp, "extract": extract_temp}
            self.save_data()
            bot_core.set_temperature_settings(chat_temp, extract_temp)
            self.log(f"✅ Đã lưu temperature: Chat={chat_temp}, Extract={extract_temp}")
            messagebox.showinfo("Thành công", "Đã lưu cài đặt!")
        except ValueError:
            messagebox.showerror("Lỗi", "Vui lòng nhập số hợp lệ (0.0 - 1.0)!")

    def reset_temperature_settings(self):
        """Reset temperature về mặc định"""
        if messagebox.askyesno("Xác nhận", "Reset về mặc định?"):
            self.spin_temp_chat.delete(0, "end")
            self.spin_temp_chat.insert(0, "0.9")
            self.spin_temp_extract.delete(0, "end")
            self.spin_temp_extract.insert(0, "0.1")
            self.save_temperature_settings()

    def save_error_messages(self):
        """Lưu tin nhắn lỗi"""
        no_api = self.entry_error_no_api.get().strip()
        api_fail = self.entry_error_api_fail.get().strip()
        
        if not no_api or not api_fail:
            return messagebox.showwarning("Lỗi", "Tin nhắn không được để trống!")
        
        self.data["error_messages"] = {"no_api": no_api, "api_fail": api_fail}
        self.save_data()
        bot_core.set_error_messages(no_api, api_fail)
        self.log("✅ Đã lưu tin nhắn lỗi")
        messagebox.showinfo("Thành công", "Đã lưu!")

    def reset_error_messages(self):
        """Reset tin nhắn lỗi về mặc định"""
        if messagebox.askyesno("Xác nhận", "Reset về mặc định?"):
            self.entry_error_no_api.delete(0, "end")
            self.entry_error_no_api.insert(0, "Dạ mạng bên em đang lỗi, anh chờ em xíu nha!")
            self.entry_error_api_fail.delete(0, "end")
            self.entry_error_api_fail.insert(0, "Dạ mạng em đang lag có gì em nói chuyện với anh sau nha 😭")
            self.save_error_messages()

    def save_customer_field_descriptions(self):
        """Lưu mô tả các trường thông tin khách hàng"""
        descriptions = {}
        for field_key, entry in self.customer_field_entries.items():
            descriptions[field_key] = entry.get().strip()
        
        self.data["customer_field_descriptions"] = descriptions
        self.save_data()
        bot_core.set_customer_field_descriptions(descriptions)
        self.log("✅ Đã lưu mô tả trường thông tin khách hàng")
        messagebox.showinfo("Thành công", "Đã lưu mô tả!")

    def reset_customer_field_descriptions(self):
        """Reset mô tả về mặc định"""
        if messagebox.askyesno("Xác nhận", "Reset mô tả về mặc định?"):
            default_desc = {
                "ten": "tên khách",
                "sdt": "số điện thoại (chỉ số)",
                "dia_chi": "địa chỉ đầy đủ",
                "so_thich": "sở thích phát hiện được (màu sắc, style, loại sản phẩm...)",
                "dac_diem": "đặc điểm mua hàng (hay hỏi kỹ, quyết định nhanh, quan tâm giá...)",
                "ghi_chu": "ghi chú khác (khách VIP, cần chăm sóc đặc biệt...)"
            }
            
            for field_key, entry in self.customer_field_entries.items():
                entry.delete(0, "end")
                entry.insert(0, default_desc.get(field_key, ""))
            
            self.save_customer_field_descriptions()

    def update_context_display(self):
        ctx = bot_core.get_context_settings()
        self.lbl_ctx_current.configure(text=f"⚡ Đang dùng: {ctx['min_messages']}-{ctx['max_messages']} tin, tối đa {ctx['max_chars']} ký tự")

    # --- STATS FRAME ---
    def create_stats_frame(self):
        frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        self.frames["stats"] = frame
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_columnconfigure(1, weight=1)
        
        ctk.CTkLabel(frame, text="📊 Thống Kê", font=ctk.CTkFont(size=24, weight="bold")).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 20))
        
        bot_frame = ctk.CTkFrame(frame, fg_color="#1e1e2e", corner_radius=12)
        bot_frame.grid(row=1, column=0, sticky="nsew", padx=(0, 10), pady=(0, 15))
        
        ctk.CTkLabel(bot_frame, text="🤖 Hoạt động Bot", font=ctk.CTkFont(size=16, weight="bold")).pack(anchor="w", padx=20, pady=(20, 15))
        
        self.stat_labels = {}
        stats_items = [("sent", "📤 Tin đã gửi:", "0"),
                       ("errors", "❌ Số lỗi:", "0"), ("uptime", "⏱️ Thời gian chạy:", "--"),
                       ("profiles", "👤 Profile đang chạy:", "0")]
        
        for key, label, default in stats_items:
            row = ctk.CTkFrame(bot_frame, fg_color="transparent")
            row.pack(fill="x", padx=20, pady=5)
            ctk.CTkLabel(row, text=label, font=ctk.CTkFont(size=13), anchor="w", width=180).pack(side="left")
            lbl = ctk.CTkLabel(row, text=default, font=ctk.CTkFont(size=13, weight="bold"), text_color="#4CAF50")
            lbl.pack(side="left")
            self.stat_labels[key] = lbl
        
        api_frame = ctk.CTkFrame(frame, fg_color="#1e1e2e", corner_radius=12)
        api_frame.grid(row=1, column=1, sticky="nsew", padx=(10, 0), pady=(0, 15))
        
        ctk.CTkLabel(api_frame, text="🔑 API Keys", font=ctk.CTkFont(size=16, weight="bold")).pack(anchor="w", padx=20, pady=(20, 15))
        
        api_stats = [("api_active", "✅ Đang hoạt động:", "0"), ("api_cooldown", "⏳ Đang cooldown:", "0"),
                     ("api_disabled", "⛔ Đã tắt:", "0")]
        
        for key, label, default in api_stats:
            row = ctk.CTkFrame(api_frame, fg_color="transparent")
            row.pack(fill="x", padx=20, pady=5)
            ctk.CTkLabel(row, text=label, font=ctk.CTkFont(size=13), anchor="w", width=180).pack(side="left")
            lbl = ctk.CTkLabel(row, text=default, font=ctk.CTkFont(size=13, weight="bold"), text_color="#2196F3")
            lbl.pack(side="left")
            self.stat_labels[key] = lbl

    def auto_refresh_stats(self):
        self.refresh_stats()
        self.after(5000, self.auto_refresh_stats)

    def refresh_stats(self):
        stats = bot_core.get_stats()
        self.stat_labels["sent"].configure(text=str(stats.get("total_messages_sent", 0)))
        self.stat_labels["errors"].configure(text=str(stats.get("errors", 0)))
        self.stat_labels["uptime"].configure(text=stats.get("uptime", "--"))
        self.stat_labels["profiles"].configure(text=str(len(self.threads)))
        
        active, cooldown, disabled = 0, 0, 0
        for key in self.data["api_keys"]:
            if key in bot_core.API_STATUS_MAP:
                info = bot_core.API_STATUS_MAP[key]
                if info.get("cooldown_until") and datetime.now() < info["cooldown_until"]:
                    cooldown += 1
                elif info.get("active", True):
                    active += 1
                else:
                    disabled += 1
            else:
                active += 1
        
        self.stat_labels["api_active"].configure(text=str(active))
        self.stat_labels["api_cooldown"].configure(text=str(cooldown))
        self.stat_labels["api_disabled"].configure(text=str(disabled))


if __name__ == "__main__":
    app = BotApp()
    app.mainloop()
