import tkinter as tk
from gui_app import BotApp

if __name__ == "__main__":
    try:
        # Tạo cửa sổ chính
        root = tk.Tk()
        
        # Khởi tạo App từ file gui_app
        app = BotApp(root)
        
        # Bắt đầu vòng lặp giao diện
        root.mainloop()
        
    except Exception as e:
        print(f"Lỗi khởi động: {e}")
        input("Nhấn Enter để thoát...")