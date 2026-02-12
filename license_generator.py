# license_generator.py - Tool tạo license (CHỈ BẠN GIỮ, KHÔNG CHIA SẺ)
# Chạy: python license_generator.py

import hashlib
from datetime import datetime, timedelta

SECRET_KEY = "PandaBot2026SecretKey!@#$%"

def generate_license(machine_id, expiry_date=None):
    """Tạo license key từ Machine ID"""
    if expiry_date:
        raw = f"{machine_id}-{SECRET_KEY}-{expiry_date}"
        hash_part = hashlib.sha256(raw.encode()).hexdigest()[:12].upper()
        license_key = f"PANDA-{hash_part[:4]}-{hash_part[4:8]}-{hash_part[8:12]}-{expiry_date}"
    else:
        raw = f"{machine_id}-{SECRET_KEY}-PERMANENT"
        hash_part = hashlib.sha256(raw.encode()).hexdigest()[:12].upper()
        license_key = f"PANDA-{hash_part[:4]}-{hash_part[4:8]}-{hash_part[8:12]}-PERM"
    return license_key

def main():
    print("=" * 50)
    print("   PANDA BOT - LICENSE GENERATOR")
    print("   (Chỉ dành cho admin)")
    print("=" * 50)
    print()
    
    machine_id = input("Nhập Machine ID của khách: ").strip().upper()
    
    if not machine_id:
        print("❌ Machine ID không được để trống!")
        return
    
    print()
    print("Chọn loại license:")
    print("  1. Vĩnh viễn (PERM)")
    print("  2. Có thời hạn (nhập số ngày)")
    print()
    
    choice = input("Chọn (1/2): ").strip()
    
    if choice == "1":
        license_key = generate_license(machine_id, None)
        print()
        print("=" * 50)
        print("✅ LICENSE VĨNH VIỄN")
        print("=" * 50)
        print(f"Machine ID: {machine_id}")
        print(f"License:    {license_key}")
        print("=" * 50)
        
    elif choice == "2":
        days = input("Số ngày sử dụng: ").strip()
        try:
            days = int(days)
            if days <= 0:
                print("❌ Số ngày phải > 0!")
                return
            
            expiry = datetime.now() + timedelta(days=days)
            expiry_str = expiry.strftime("%Y%m%d")
            
            license_key = generate_license(machine_id, expiry_str)
            print()
            print("=" * 50)
            print(f"✅ LICENSE {days} NGÀY")
            print("=" * 50)
            print(f"Machine ID:  {machine_id}")
            print(f"Hết hạn:     {expiry.strftime('%d/%m/%Y')}")
            print(f"License:     {license_key}")
            print("=" * 50)
            
        except ValueError:
            print("❌ Số ngày không hợp lệ!")
            return
    else:
        print("❌ Lựa chọn không hợp lệ!")
        return

if __name__ == "__main__":
    main()
    print()
    input("Nhấn Enter để thoát...")
