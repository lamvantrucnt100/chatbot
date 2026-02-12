from gui_app import BotApp

if __name__ == "__main__":
    try:
        app = BotApp()
        app.mainloop()
    except Exception as e:
        print(f"Lỗi khởi động: {e}")
        input("Nhấn Enter để thoát...")
