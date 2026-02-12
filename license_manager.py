# license_manager.py - Module quản lý license (dùng trong app)
import hashlib
import uuid
import os
from datetime import datetime

# Secret key
SECRET_KEY = "PandaBot2026SecretKey!@#$%"

LICENSE_FILE = "license.key"

def get_machine_id():
    """Lấy Machine ID duy nhất của máy tính"""
    try:
        mac = uuid.getnode()
        hostname = os.environ.get('COMPUTERNAME', os.environ.get('HOSTNAME', 'unknown'))
        raw = f"{mac}-{hostname}"
        machine_id = hashlib.md5(raw.encode()).hexdigest()[:12].upper()
        return machine_id
    except:
        return "UNKNOWN"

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

def verify_license(license_key, machine_id):
    """Kiểm tra license có hợp lệ không"""
    if not license_key or not license_key.startswith("PANDA-"):
        return False, "License không hợp lệ", 0
    
    parts = license_key.split("-")
    if len(parts) != 5:
        return False, "Định dạng license sai", 0
    
    expiry_part = parts[4]
    
    if expiry_part == "PERM":
        expected = generate_license(machine_id, None)
        if license_key == expected:
            return True, "License vĩnh viễn", -1
        else:
            return False, "License không khớp với máy này", 0
    else:
        try:
            expiry_date = datetime.strptime(expiry_part, "%Y%m%d")
            expected = generate_license(machine_id, expiry_part)
            
            if license_key != expected:
                return False, "License không khớp với máy này", 0
            
            now = datetime.now()
            if now > expiry_date:
                return False, f"License đã hết hạn từ {expiry_date.strftime('%d/%m/%Y')}", 0
            
            days_left = (expiry_date - now).days + 1
            return True, f"Còn {days_left} ngày", days_left
            
        except ValueError:
            return False, "Ngày hết hạn không hợp lệ", 0

def save_license(license_key):
    """Lưu license vào file"""
    with open(LICENSE_FILE, "w", encoding="utf-8") as f:
        f.write(license_key.strip())

def load_license():
    """Đọc license từ file"""
    if os.path.exists(LICENSE_FILE):
        with open(LICENSE_FILE, "r", encoding="utf-8") as f:
            return f.read().strip()
    return None

def check_license():
    """Kiểm tra license hiện tại"""
    license_key = load_license()
    if not license_key:
        return False, "Chưa có license", 0
    
    machine_id = get_machine_id()
    return verify_license(license_key, machine_id)
