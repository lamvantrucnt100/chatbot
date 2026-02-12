import time
import os
import threading
import random
import logging
from datetime import datetime, timedelta
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from openai import OpenAI
from selenium.webdriver.common.action_chains import ActionChains

# --- LOGGING SETUP ---
LOG_DIR = "logs"
if not os.path.exists(LOG_DIR):
    os.makedirs(LOG_DIR)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)s | %(message)s',
    handlers=[
        logging.FileHandler(f"{LOG_DIR}/bot_{datetime.now().strftime('%Y%m%d')}.log", encoding='utf-8'),
    ]
)
logger = logging.getLogger(__name__)

# --- API KEY MANAGEMENT ---
# Cấu trúc đơn giản: {key: {"active": bool, "usage_count": int}}
API_STATUS_MAP = {}

def update_api_status(key, status):
    """Cập nhật trạng thái bật/tắt của key"""
    if key not in API_STATUS_MAP:
        API_STATUS_MAP[key] = {"active": True, "usage_count": 0}
    API_STATUS_MAP[key]["active"] = status

def get_api_status(key):
    """Lấy trạng thái active của key"""
    if key not in API_STATUS_MAP:
        return True
    return API_STATUS_MAP[key].get("active", True)

def mark_key_error(key, log_func):
    """Khi key lỗi → tắt luôn"""
    if key not in API_STATUS_MAP:
        API_STATUS_MAP[key] = {"active": True, "usage_count": 0}
    API_STATUS_MAP[key]["active"] = False
    log_func(f"🚫 Key ...{key[-4:]} bị lỗi, đã tắt!")
    logger.warning(f"Key {key[-8:]} bị tắt do lỗi")

def mark_key_success(key):
    """Tăng usage count khi key hoạt động thành công"""
    if key not in API_STATUS_MAP:
        API_STATUS_MAP[key] = {"active": True, "usage_count": 0}
    API_STATUS_MAP[key]["usage_count"] = API_STATUS_MAP[key].get("usage_count", 0) + 1

def get_best_api_key(list_api_keys):
    """Chọn key tốt nhất: ưu tiên key ít dùng nhất trong số các key active"""
    active_keys = [k for k in list_api_keys if get_api_status(k)]
    
    if not active_keys:
        return None
    
    # Sắp xếp theo usage_count tăng dần, chọn key ít dùng nhất
    def get_usage(k):
        if k not in API_STATUS_MAP:
            return 0
        return API_STATUS_MAP[k].get("usage_count", 0)
    
    # Lấy các key có usage thấp nhất, rồi random trong đó
    min_usage = min(get_usage(k) for k in active_keys)
    least_used = [k for k in active_keys if get_usage(k) == min_usage]
    
    return random.choice(least_used)

# --- PRODUCT SETTINGS ---
# mode: "consult_sell" = Tư vấn + Bán hàng (trò chuyện bình thường, đan xen giới thiệu sản phẩm)
#       "sell_only" = Chỉ bán hàng (chỉ tập trung tư vấn sản phẩm, không nói chuyện phiếm)
PRODUCT_SETTINGS = {
    "enabled": False,
    "send_link": False,
    "mode": "consult_sell",
    "active_products": []
}

def set_product_settings(enabled, send_link, active_products, mode="consult_sell"):
    """Cập nhật settings sản phẩm từ GUI"""
    PRODUCT_SETTINGS["enabled"] = enabled
    PRODUCT_SETTINGS["send_link"] = send_link
    PRODUCT_SETTINGS["active_products"] = active_products
    PRODUCT_SETTINGS["mode"] = mode

def get_product_settings():
    """Lấy settings sản phẩm hiện tại"""
    return PRODUCT_SETTINGS.copy()

def load_product_info(product_name):
    """Đọc thông tin sản phẩm từ file mo_ta.txt"""
    folder_path = os.path.join(os.getcwd(), "san_pham", product_name)
    mo_ta_path = os.path.join(folder_path, "mo_ta.txt")
    
    info = {"ten": "", "gia": "", "mo_ta": "", "link": "", "images": []}
    
    if os.path.exists(mo_ta_path):
        with open(mo_ta_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("TEN:"):
                    info["ten"] = line[4:].strip()
                elif line.startswith("GIA:"):
                    info["gia"] = line[4:].strip()
                elif line.startswith("MO_TA:"):
                    info["mo_ta"] = line[6:].strip()
                elif line.startswith("LINK:"):
                    info["link"] = line[5:].strip()
    
    # Lấy danh sách ảnh với đường dẫn tuyệt đối
    if os.path.exists(folder_path):
        for f in os.listdir(folder_path):
            if f.lower().endswith(('.png', '.jpg', '.jpeg', '.gif')):
                # Dùng đường dẫn tuyệt đối
                abs_path = os.path.abspath(os.path.join(folder_path, f))
                info["images"].append(abs_path)
    
    return info

def get_all_active_products_info():
    """Lấy thông tin tất cả sản phẩm đang active"""
    products_info = []
    for product_name in PRODUCT_SETTINGS["active_products"]:
        info = load_product_info(product_name)
        if info["ten"]:
            info["folder_name"] = product_name
            products_info.append(info)
    return products_info

def build_product_context():
    """Tạo context về sản phẩm để gửi cho AI"""
    if not PRODUCT_SETTINGS["enabled"]:
        return ""
    
    products = get_all_active_products_info()
    if not products:
        return ""
    
    mode = PRODUCT_SETTINGS.get("mode", "consult_sell")
    
    context = "\n\n--- DANH SÁCH SẢN PHẨM ---\n"
    for i, p in enumerate(products, 1):
        context += f"\n[Sản phẩm {i}] (Mã: {p['folder_name']})\n"
        context += f"Tên: {p['ten']}\n"
        context += f"Giá: {p['gia']}\n"
        context += f"Mô tả: {p['mo_ta']}\n"
        if PRODUCT_SETTINGS["send_link"] and p['link']:
            context += f"Link: {p['link']}\n"
    
    context += "\n--- HẾT DANH SÁCH ---\n"
    
    # Hướng dẫn gửi hình - QUAN TRỌNG
    context += "\n📸 CÁCH GỬI HÌNH: Thêm tag [GỬI_HÌNH:Mã_sản_phẩm] vào cuối tin nhắn để gửi hình.\n"
    context += "Ví dụ: 'Đây là sản phẩm em giới thiệu cho anh nè! [GỬI_HÌNH:sac_du_phong]'\n"
    
    # Hướng dẫn gửi link nếu bật
    send_link_note = ""
    if PRODUCT_SETTINGS["send_link"]:
        send_link_note = " + link mua hàng"
        context += "\n🔗 LUÔN GỬI LINK: Khi giới thiệu sản phẩm, PHẢI gửi kèm link mua hàng ngay trong tin nhắn đầu tiên!\n"
    
    if mode == "sell_only":
        # Chế độ CHỈ BÁN HÀNG - tập trung 100% vào sản phẩm
        context += "\n🎯 CHẾ ĐỘ: CHỈ BÁN HÀNG\n"
        context += "QUY TẮC BẮT BUỘC:\n"
        context += "- CHỈ nói về sản phẩm, KHÔNG nói chuyện phiếm hay chủ đề khác\n"
        context += "- Mọi câu trả lời phải liên quan đến sản phẩm hoặc dẫn dắt về sản phẩm\n"
        context += "- Nếu khách hỏi chuyện khác, khéo léo chuyển hướng về sản phẩm\n"
        context += "- Chủ động giới thiệu sản phẩm phù hợp với nhu cầu khách\n"
        context += f"- Khi giới thiệu: gửi mô tả + giá{send_link_note} + [GỬI_HÌNH:Mã_sản_phẩm]\n"
        context += "- KHÔNG hỏi 'anh có muốn xem không', cứ gửi luôn!\n"
        
        # Gợi ý random 1 sản phẩm để bắt đầu (cho khách mới)
        random_product = random.choice(products)
        context += f"\n💡 GỢI Ý: Nếu khách mới/chưa rõ nhu cầu, hãy giới thiệu sản phẩm '{random_product['ten']}' (Mã: {random_product['folder_name']}) trước.\n"
    else:
        # Chế độ TƯ VẤN + BÁN HÀNG - trò chuyện tự nhiên, đan xen giới thiệu
        context += "\n🎯 CHẾ ĐỘ: TƯ VẤN + BÁN HÀNG\n"
        context += "QUY TẮC:\n"
        context += "- Trò chuyện tự nhiên, thân thiện với khách\n"
        context += "- Khi phù hợp, khéo léo đan xen giới thiệu sản phẩm vào cuộc trò chuyện\n"
        context += "- Khi khách hỏi về sản phẩm hoặc có nhu cầu liên quan → giới thiệu ngay\n"
        context += f"- Khi giới thiệu: gửi mô tả + giá{send_link_note} + [GỬI_HÌNH:Mã_sản_phẩm]\n"
        context += "- KHÔNG hỏi 'anh có muốn xem không', cứ gửi luôn!\n"
        context += "- Có thể nói chuyện bình thường nếu khách chưa quan tâm sản phẩm\n"
    
    return context

# --- CONSTANTS ---
CLASS_CUA_KHACH = "html-div xexx8yu xyri2b x18d9i69 x1c1uobl x1gslohp x14z9mp x12nagc x1lziwak x1yc453h x126k92a x18lvrbx"

# Default prompts (sẽ được override từ GUI)
DEFAULT_NHAN_CACH = """Bạn là một cô gái xinh đẹp, thân thiện.
Nhiệm vụ: Trả lời tin nhắn khách hàng nam giới.
Phong cách: Ngắn gọn, tình cảm, nghiêm túc một chút, đối khi có hờn dỗi, làm nũng."""

DEFAULT_LUU_Y = "LƯU Ý: Hãy trả lời ngắn gọn, nũng nịu, có icon ở cuối."

# Runtime prompts (được set từ GUI)
CURRENT_NHAN_CACH = DEFAULT_NHAN_CACH
CURRENT_LUU_Y = DEFAULT_LUU_Y

def set_prompts(nhan_cach, luu_y):
    """Cập nhật prompts từ GUI"""
    global CURRENT_NHAN_CACH, CURRENT_LUU_Y
    CURRENT_NHAN_CACH = nhan_cach if nhan_cach.strip() else DEFAULT_NHAN_CACH
    CURRENT_LUU_Y = luu_y if luu_y.strip() else DEFAULT_LUU_Y

def get_prompts():
    """Lấy prompts hiện tại"""
    return CURRENT_NHAN_CACH, CURRENT_LUU_Y

# --- CONTEXT SETTINGS ---
# Có thể config từ GUI
CONTEXT_SETTINGS = {
    "max_chars": 2000,    # Tối đa ký tự cho context
    "min_messages": 3,    # Ít nhất bao nhiêu tin
    "max_messages": 20    # Nhiều nhất bao nhiêu tin
}

# --- TEMPERATURE SETTINGS ---
TEMPERATURE_SETTINGS = {
    "chat": 0.9,          # Độ sáng tạo khi chat với khách (0.0 - 1.0)
    "extract": 0.1        # Độ sáng tạo khi trích xuất thông tin (0.0 - 1.0)
}

# --- ERROR MESSAGE SETTINGS ---
ERROR_MESSAGES = {
    "no_api": "Dạ mạng bên em đang lỗi, anh chờ em xíu nha!",
    "api_fail": "Dạ mạng em đang lag có gì em nói chuyện với anh sau nha 😭"
}

def set_error_messages(no_api, api_fail):
    """Cập nhật tin nhắn lỗi từ GUI"""
    ERROR_MESSAGES["no_api"] = no_api
    ERROR_MESSAGES["api_fail"] = api_fail

def get_error_messages():
    """Lấy tin nhắn lỗi hiện tại"""
    return ERROR_MESSAGES.copy()

def set_temperature_settings(chat_temp, extract_temp):
    """Cập nhật settings temperature từ GUI"""
    TEMPERATURE_SETTINGS["chat"] = max(0.0, min(1.0, chat_temp))
    TEMPERATURE_SETTINGS["extract"] = max(0.0, min(1.0, extract_temp))

def get_temperature_settings():
    """Lấy settings temperature hiện tại"""
    return TEMPERATURE_SETTINGS.copy()

def set_context_settings(max_chars, min_messages, max_messages):
    """Cập nhật settings context từ GUI"""
    CONTEXT_SETTINGS["max_chars"] = max_chars
    CONTEXT_SETTINGS["min_messages"] = min_messages
    CONTEXT_SETTINGS["max_messages"] = max_messages

def get_context_settings():
    """Lấy settings context hiện tại"""
    return CONTEXT_SETTINGS.copy()

# --- THỐNG KÊ ---
STATS = {
    "total_messages_sent": 0,
    "total_messages_received": 0,
    "errors": 0,
    "start_time": None
}

# --- ANTI-SPAM ---
SPAM_SETTINGS = {
    "enabled": True,
    "repeat_threshold": 3,  # Số lần lặp lại để coi là spam
    "cooldown_seconds": 5   # Cooldown giữa các lần trả lời
}

# Lưu tin nhắn gần nhất của mỗi conversation để detect spam
# Giới hạn 100 conversation, tự động xóa cũ nhất
CONVERSATION_CACHE = {}  # {conversation_id: {"last_messages": [], "last_reply_time": datetime, "sent_images": set()}}
MAX_CACHE_SIZE = 100

# --- LƯU THÔNG TIN KHÁCH HÀNG ---
CUSTOMER_FILE = "khach_hang.txt"

# Cấu hình mô tả các trường thông tin khách hàng (có thể tùy chỉnh từ GUI)
CUSTOMER_FIELD_DESCRIPTIONS = {
    "ten": "tên khách",
    "sdt": "số điện thoại (chỉ số)",
    "dia_chi": "địa chỉ đầy đủ",
    "so_thich": "sở thích phát hiện được (màu sắc, style, loại sản phẩm...)",
    "dac_diem": "đặc điểm mua hàng (hay hỏi kỹ, quyết định nhanh, quan tâm giá...)",
    "ghi_chu": "ghi chú khác (khách VIP, cần chăm sóc đặc biệt...)"
}

def set_customer_field_descriptions(descriptions):
    """Cập nhật mô tả các trường từ GUI"""
    global CUSTOMER_FIELD_DESCRIPTIONS
    CUSTOMER_FIELD_DESCRIPTIONS.update(descriptions)

def get_customer_field_descriptions():
    """Lấy mô tả các trường hiện tại"""
    return CUSTOMER_FIELD_DESCRIPTIONS.copy()

def extract_customer_info_with_ai(messages, api_keys, log_func, existing_info=None):
    """Dùng AI để trích xuất thông tin khách hàng từ tin nhắn
    
    Returns:
        dict: {"ten": "", "sdt": "", "dia_chi": "", "so_thich": "", "dac_diem": "", "ghi_chu": ""} hoặc None
    """
    if not messages:
        return None
    
    conversation = ""
    for m in messages:
        role = "Khách" if m["role"] == "user" else "Bot"
        conversation += f"{role}: {m['content']}\n"
    
    current_key = get_best_api_key(api_keys)
    if not current_key:
        return None
    
    try:
        client = OpenAI(api_key=current_key)
        
        existing_context = ""
        if existing_info:
            existing_context = f"""
Thông tin đã có:
- Tên: {existing_info.get('ten', '')}
- SĐT: {existing_info.get('sdt', '')}
- Địa chỉ: {existing_info.get('dia_chi', '')}
- Sở thích: {existing_info.get('so_thich', '')}
- Đặc điểm: {existing_info.get('dac_diem', '')}
- Ghi chú: {existing_info.get('ghi_chu', '')}

Chỉ cập nhật thông tin MỚI hoặc CHI TIẾT HƠN, giữ nguyên thông tin cũ nếu không có gì mới.
"""
        
        prompt = f"""Từ đoạn hội thoại sau, hãy trích xuất/cập nhật thông tin khách hàng.
Chỉ trả về JSON, không giải thích.

Format:
{{
  "ten": "{CUSTOMER_FIELD_DESCRIPTIONS['ten']}",
  "sdt": "{CUSTOMER_FIELD_DESCRIPTIONS['sdt']}",
  "dia_chi": "{CUSTOMER_FIELD_DESCRIPTIONS['dia_chi']}",
  "so_thich": "{CUSTOMER_FIELD_DESCRIPTIONS['so_thich']}",
  "dac_diem": "{CUSTOMER_FIELD_DESCRIPTIONS['dac_diem']}",
  "ghi_chu": "{CUSTOMER_FIELD_DESCRIPTIONS['ghi_chu']}"
}}

Để "" nếu không có thông tin.
{existing_context}

Hội thoại:
{conversation}

JSON:"""

        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=TEMPERATURE_SETTINGS["extract"],
            max_tokens=300
        )
        
        result = response.choices[0].message.content.strip()
        
        import json
        if "{" in result and "}" in result:
            json_str = result[result.find("{"):result.rfind("}")+1]
            info = json.loads(json_str)
            
            return {
                "ten": info.get("ten", "").strip(),
                "sdt": info.get("sdt", "").strip().replace(" ", "").replace(".", "").replace("-", ""),
                "dia_chi": info.get("dia_chi", "").strip(),
                "so_thich": info.get("so_thich", "").strip(),
                "dac_diem": info.get("dac_diem", "").strip(),
                "ghi_chu": info.get("ghi_chu", "").strip()
            }
    except Exception as e:
        logger.debug(f"Lỗi trích xuất thông tin khách: {e}")
    
    return None

def save_customer_info(conv_id, info, profile_name):
    """Lưu thông tin khách hàng vào file"""
    if not info:
        return False
    
    # Kiểm tra có thông tin mới không
    has_new = any([info.get("ten"), info.get("sdt"), info.get("dia_chi"), 
                   info.get("so_thich"), info.get("dac_diem"), info.get("ghi_chu")])
    if not has_new:
        return False
    
    existing_info = get_saved_customer_info(conv_id)
    
    if existing_info:
        updated = False
        
        # Các trường thay thế khi chi tiết hơn (dài hơn)
        replace_fields = ["ten", "sdt", "dia_chi"]
        # Các trường gộp thêm (sở thích, đặc điểm có thể tích lũy)
        merge_fields = ["so_thich", "dac_diem", "ghi_chu"]
        
        for field in replace_fields:
            new_val = info.get(field, "")
            old_val = existing_info.get(field, "")
            
            if new_val and (not old_val or len(new_val) > len(old_val)):
                existing_info[field] = new_val
                updated = True
        
        for field in merge_fields:
            new_val = info.get(field, "").strip()
            old_val = existing_info.get(field, "").strip()
            
            if new_val:
                if not old_val:
                    existing_info[field] = new_val
                    updated = True
                elif new_val.lower() not in old_val.lower():
                    # Gộp thông tin mới vào, tránh trùng lặp
                    existing_info[field] = f"{old_val}, {new_val}"
                    updated = True
        
        if updated:
            update_customer_in_file(conv_id, existing_info, profile_name)
            return True
        return False
    
    # Lưu mới
    with open(CUSTOMER_FILE, "a", encoding="utf-8") as f:
        f.write(f"\n{'='*50}\n")
        f.write(f"CONV_ID: {conv_id}\n")
        f.write(f"PROFILE: {profile_name}\n")
        f.write(f"THOI_GIAN: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"TEN: {info.get('ten', '')}\n")
        f.write(f"SDT: {info.get('sdt', '')}\n")
        f.write(f"DIA_CHI: {info.get('dia_chi', '')}\n")
        f.write(f"SO_THICH: {info.get('so_thich', '')}\n")
        f.write(f"DAC_DIEM: {info.get('dac_diem', '')}\n")
        f.write(f"GHI_CHU: {info.get('ghi_chu', '')}\n")
    
    return True

def get_saved_customer_info(conv_id):
    """Lấy thông tin khách hàng đã lưu theo conv_id"""
    if not os.path.exists(CUSTOMER_FILE):
        return None
    
    with open(CUSTOMER_FILE, "r", encoding="utf-8") as f:
        content = f.read()
    
    blocks = content.split("="*50)
    for block in blocks:
        if f"CONV_ID: {conv_id}" in block:
            info = {"ten": "", "sdt": "", "dia_chi": "", "so_thich": "", "dac_diem": "", "ghi_chu": ""}
            for line in block.split("\n"):
                if line.startswith("TEN:"):
                    info["ten"] = line[4:].strip()
                elif line.startswith("SDT:"):
                    info["sdt"] = line[4:].strip()
                elif line.startswith("DIA_CHI:"):
                    info["dia_chi"] = line[8:].strip()
                elif line.startswith("SO_THICH:"):
                    info["so_thich"] = line[9:].strip()
                elif line.startswith("DAC_DIEM:"):
                    info["dac_diem"] = line[9:].strip()
                elif line.startswith("GHI_CHU:"):
                    info["ghi_chu"] = line[8:].strip()
            return info
    
    return None

def update_customer_in_file(conv_id, info, profile_name):
    """Cập nhật thông tin khách trong file"""
    if not os.path.exists(CUSTOMER_FILE):
        return
    
    with open(CUSTOMER_FILE, "r", encoding="utf-8") as f:
        content = f.read()
    
    blocks = content.split("="*50)
    new_blocks = []
    
    for block in blocks:
        if f"CONV_ID: {conv_id}" in block:
            new_block = f"\nCONV_ID: {conv_id}\n"
            new_block += f"PROFILE: {profile_name}\n"
            new_block += f"THOI_GIAN: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
            new_block += f"TEN: {info.get('ten', '')}\n"
            new_block += f"SDT: {info.get('sdt', '')}\n"
            new_block += f"DIA_CHI: {info.get('dia_chi', '')}\n"
            new_block += f"SO_THICH: {info.get('so_thich', '')}\n"
            new_block += f"DAC_DIEM: {info.get('dac_diem', '')}\n"
            new_block += f"GHI_CHU: {info.get('ghi_chu', '')}\n"
            new_blocks.append(new_block)
        else:
            new_blocks.append(block)
    
    with open(CUSTOMER_FILE, "w", encoding="utf-8") as f:
        f.write(("="*50).join(new_blocks))

def build_customer_context(conv_id):
    """Tạo context về khách hàng cho AI"""
    info = get_saved_customer_info(conv_id)
    
    if not info:
        return ""
    
    context_parts = []
    missing = []
    
    # Thông tin đã có
    if info.get("ten"):
        context_parts.append(f"Tên: {info['ten']}")
    else:
        missing.append("tên")
    
    if info.get("sdt"):
        context_parts.append(f"SĐT: {info['sdt']}")
    else:
        missing.append("số điện thoại")
    
    if info.get("dia_chi"):
        context_parts.append(f"Địa chỉ: {info['dia_chi']}")
    else:
        missing.append("địa chỉ")
    
    if info.get("so_thich"):
        context_parts.append(f"Sở thích: {info['so_thich']}")
    
    if info.get("dac_diem"):
        context_parts.append(f"Đặc điểm: {info['dac_diem']}")
    
    if info.get("ghi_chu"):
        context_parts.append(f"Ghi chú: {info['ghi_chu']}")
    
    context = ""
    if context_parts:
        context += "\n--- THÔNG TIN KHÁCH HÀNG ---\n"
        context += "\n".join(context_parts)
        context += "\n(Dùng thông tin này để cá nhân hóa cuộc trò chuyện)\n"
    
    if missing:
        context += f"(Còn thiếu: {', '.join(missing)} - khéo léo hỏi khi phù hợp)\n"
    
    return context

# --- LỊCH HẸN GỌI ĐIỆN ---
APPOINTMENT_FILE = "lich_hen.txt"
APPOINTMENT_SETTINGS = {
    "enabled": False
}

def set_appointment_settings(enabled):
    """Bật/tắt chức năng lên lịch hẹn"""
    APPOINTMENT_SETTINGS["enabled"] = enabled

def get_appointment_settings():
    """Lấy settings lịch hẹn"""
    return APPOINTMENT_SETTINGS.copy()

def extract_appointment_info_with_ai(messages, api_keys, existing_sdt=""):
    """Dùng AI để trích xuất thông tin lịch hẹn từ tin nhắn
    
    Returns:
        dict: {"sdt": "", "thoi_gian": "", "dong_y": bool} hoặc None
    """
    if not messages:
        return None
    
    conversation = ""
    for m in messages:
        role = "Khách" if m["role"] == "user" else "Bot"
        conversation += f"{role}: {m['content']}\n"
    
    current_key = get_best_api_key(api_keys)
    if not current_key:
        return None
    
    try:
        client = OpenAI(api_key=current_key)
        
        prompt = f"""Từ đoạn hội thoại sau, hãy xác định:
1. Khách có đồng ý được gọi điện tư vấn không? (có/không/chưa rõ)
2. Số điện thoại của khách (nếu có)
3. Thời gian khách rảnh để gọi (nếu có nói)

Chỉ trả về JSON, không giải thích:
{{"dong_y": true/false/null, "sdt": "...", "thoi_gian": "..."}}

- dong_y: true nếu khách đồng ý, false nếu từ chối, null nếu chưa hỏi/chưa rõ
- sdt: số điện thoại, để "" nếu không có
- thoi_gian: thời gian rảnh (ví dụ: "chiều mai", "9h sáng", "tối nay"), để "" nếu chưa nói

{"SĐT đã biết: " + existing_sdt if existing_sdt else ""}

Hội thoại:
{conversation}

JSON:"""

        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=TEMPERATURE_SETTINGS["extract"],
            max_tokens=150
        )
        
        result = response.choices[0].message.content.strip()
        
        import json
        if "{" in result and "}" in result:
            json_str = result[result.find("{"):result.rfind("}")+1]
            info = json.loads(json_str)
            
            return {
                "dong_y": info.get("dong_y"),
                "sdt": info.get("sdt", "").strip().replace(" ", "").replace(".", "").replace("-", "") or existing_sdt,
                "thoi_gian": info.get("thoi_gian", "").strip()
            }
    except Exception as e:
        logger.debug(f"Lỗi trích xuất lịch hẹn: {e}")
    
    return None

def get_saved_appointment(conv_id):
    """Lấy lịch hẹn đã lưu theo conv_id"""
    if not os.path.exists(APPOINTMENT_FILE):
        return None
    
    with open(APPOINTMENT_FILE, "r", encoding="utf-8") as f:
        content = f.read()
    
    blocks = content.split("="*50)
    for block in blocks:
        if f"CONV_ID: {conv_id}" in block:
            info = {"sdt": "", "thoi_gian": "", "trang_thai": ""}
            for line in block.split("\n"):
                if line.startswith("SDT:"):
                    info["sdt"] = line[4:].strip()
                elif line.startswith("THOI_GIAN_HEN:"):
                    info["thoi_gian"] = line[14:].strip()
                elif line.startswith("TRANG_THAI:"):
                    info["trang_thai"] = line[11:].strip()
            return info
    
    return None

def save_appointment(conv_id, info, profile_name):
    """Lưu lịch hẹn vào file"""
    if not info or not info.get("sdt"):
        return False
    
    existing = get_saved_appointment(conv_id)
    
    if existing:
        # Cập nhật nếu có thông tin mới
        updated = False
        if info.get("thoi_gian") and info["thoi_gian"] != existing.get("thoi_gian"):
            existing["thoi_gian"] = info["thoi_gian"]
            updated = True
        if info.get("sdt") and not existing.get("sdt"):
            existing["sdt"] = info["sdt"]
            updated = True
        
        if updated:
            update_appointment_in_file(conv_id, existing, profile_name)
            return True
        return False
    
    # Lưu mới
    with open(APPOINTMENT_FILE, "a", encoding="utf-8") as f:
        f.write(f"\n{'='*50}\n")
        f.write(f"CONV_ID: {conv_id}\n")
        f.write(f"PROFILE: {profile_name}\n")
        f.write(f"NGAY_TAO: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"SDT: {info.get('sdt', '')}\n")
        f.write(f"THOI_GIAN_HEN: {info.get('thoi_gian', 'Chưa xác định')}\n")
        f.write(f"TRANG_THAI: Chờ gọi\n")
    
    return True

def update_appointment_in_file(conv_id, info, profile_name):
    """Cập nhật lịch hẹn trong file"""
    if not os.path.exists(APPOINTMENT_FILE):
        return
    
    with open(APPOINTMENT_FILE, "r", encoding="utf-8") as f:
        content = f.read()
    
    blocks = content.split("="*50)
    new_blocks = []
    
    for block in blocks:
        if f"CONV_ID: {conv_id}" in block:
            new_block = f"\nCONV_ID: {conv_id}\n"
            new_block += f"PROFILE: {profile_name}\n"
            new_block += f"NGAY_TAO: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
            new_block += f"SDT: {info.get('sdt', '')}\n"
            new_block += f"THOI_GIAN_HEN: {info.get('thoi_gian', 'Chưa xác định')}\n"
            new_block += f"TRANG_THAI: {info.get('trang_thai', 'Chờ gọi')}\n"
            new_blocks.append(new_block)
        else:
            new_blocks.append(block)
    
    with open(APPOINTMENT_FILE, "w", encoding="utf-8") as f:
        f.write(("="*50).join(new_blocks))

def build_appointment_context(conv_id, customer_sdt=""):
    """Tạo context cho AI về lịch hẹn"""
    if not APPOINTMENT_SETTINGS["enabled"]:
        return ""
    
    existing = get_saved_appointment(conv_id)
    
    if existing and existing.get("thoi_gian"):
        # Đã có lịch hẹn rồi
        return f"\n(Đã lên lịch nhân viên gọi lại lúc: {existing['thoi_gian']} - không cần hỏi lại)\n"
    
    # Chưa có lịch hẹn - hướng dẫn AI cách xử lý
    context = "\n--- HỖ TRỢ GỌI ĐIỆN ---\n"
    context += "Khi khách muốn được tư vấn trực tiếp/gọi điện/nói chuyện với nhân viên:\n"
    context += "- Nói: 'Dạ để em ghi nhận, nhân viên bên em sẽ gọi lại tư vấn cho anh/chị ạ'\n"
    if customer_sdt:
        context += f"- Đã có SĐT: {customer_sdt}, chỉ cần hỏi thời gian nào rảnh để gọi\n"
    else:
        context += "- Hỏi số điện thoại và thời gian nào rảnh để nhân viên gọi lại\n"
    context += "- KHÔNG nói 'mình không thể gọi điện' - vì có nhân viên sẽ gọi lại hộ\n"
    context += "- KHÔNG chủ động đề nghị gọi điện nếu khách không yêu cầu\n"
    
    return context

def cleanup_old_cache():
    """Dọn dẹp cache cũ nếu vượt quá giới hạn"""
    if len(CONVERSATION_CACHE) <= MAX_CACHE_SIZE:
        return
    
    # Sắp xếp theo thời gian reply, xóa cũ nhất
    sorted_items = sorted(
        CONVERSATION_CACHE.items(),
        key=lambda x: x[1].get("last_reply_time") or datetime.min
    )
    
    # Giữ lại 80% mới nhất
    keep_count = int(MAX_CACHE_SIZE * 0.8)
    to_remove = [k for k, v in sorted_items[:-keep_count]]
    
    for key in to_remove:
        del CONVERSATION_CACHE[key]
    
    logger.info(f"Đã dọn cache: xóa {len(to_remove)} conversation cũ")

def normalize_message(msg):
    """Chuẩn hóa tin nhắn để so sánh spam
    Loại bỏ ký tự đặc biệt, chỉ giữ chữ cái và số
    """
    import re
    # Chỉ giữ chữ cái, số và khoảng trắng
    normalized = re.sub(r'[^a-zA-Z0-9àáảãạăắằẳẵặâấầẩẫậèéẻẽẹêếềểễệìíỉĩịòóỏõọôốồổỗộơớờởỡợùúủũụưứừửữựỳýỷỹỵđ\s]', '', msg.lower())
    return normalized.strip()

def detect_spam(messages):
    """Kiểm tra xem có spam không (tin nhắn lặp lại hoặc tương tự liên tiếp)
    
    Args:
        messages: List tin nhắn gần nhất
    
    Returns:
        bool: True nếu là spam
    """
    if not SPAM_SETTINGS["enabled"] or len(messages) < SPAM_SETTINGS["repeat_threshold"]:
        return False
    
    # Lấy các tin nhắn của khách (user)
    user_messages = [m["content"].strip().lower() for m in messages if m["role"] == "user"]
    
    if len(user_messages) < SPAM_SETTINGS["repeat_threshold"]:
        return False
    
    threshold = SPAM_SETTINGS["repeat_threshold"]
    last_messages = user_messages[-threshold:]
    
    # Chuẩn hóa tin nhắn (loại bỏ ký tự đặc biệt như !, ?, ...)
    normalized_messages = [normalize_message(m) for m in last_messages]
    
    # Nếu tất cả tin giống nhau sau khi chuẩn hóa → spam
    # Ví dụ: "Hi", "Hi!", "Hi!!!!" → đều thành "hi"
    if len(set(normalized_messages)) == 1 and normalized_messages[0]:
        return True
    
    # Kiểm tra tin rất ngắn lặp lại (ví dụ: "hi", ".", "?")
    last_msg_normalized = normalized_messages[-1]
    if len(last_msg_normalized) <= 3:
        short_count = sum(1 for m in user_messages[-5:] if len(normalize_message(m)) <= 3)
        if short_count >= threshold:
            return True
    
    return False

def check_cooldown(conversation_id):
    """Kiểm tra conversation có đang trong cooldown không
    
    Returns:
        bool: True nếu đang cooldown (không nên trả lời)
    """
    if conversation_id not in CONVERSATION_CACHE:
        return False
    
    cache = CONVERSATION_CACHE[conversation_id]
    last_reply = cache.get("last_reply_time")
    
    if last_reply:
        elapsed = (datetime.now() - last_reply).total_seconds()
        if elapsed < SPAM_SETTINGS["cooldown_seconds"]:
            return True
    
    return False

def update_conversation_cache(conversation_id, replied=False):
    """Cập nhật cache sau khi trả lời"""
    # Dọn dẹp cache cũ trước
    cleanup_old_cache()
    
    if conversation_id not in CONVERSATION_CACHE:
        CONVERSATION_CACHE[conversation_id] = {"last_messages": [], "last_reply_time": None}
    
    if replied:
        CONVERSATION_CACHE[conversation_id]["last_reply_time"] = datetime.now()

def get_stats():
    """Lấy thống kê hiện tại"""
    result = STATS.copy()
    if STATS["start_time"]:
        result["uptime"] = str(datetime.now() - STATS["start_time"]).split('.')[0]
    return result

def reset_stats():
    """Reset thống kê"""
    STATS["total_messages_sent"] = 0
    STATS["total_messages_received"] = 0
    STATS["errors"] = 0
    STATS["start_time"] = datetime.now()

# --- HELPER FUNCTIONS ---
def wait_for_element(driver, by, value, timeout=10):
    """Chờ element xuất hiện với timeout"""
    try:
        element = WebDriverWait(driver, timeout).until(
            EC.presence_of_element_located((by, value))
        )
        return element
    except Exception:
        return None

def wait_for_elements(driver, by, value, timeout=10):
    """Chờ nhiều elements xuất hiện với timeout"""
    try:
        elements = WebDriverWait(driver, timeout).until(
            EC.presence_of_all_elements_located((by, value))
        )
        return elements
    except Exception:
        return []

def wait_for_clickable(driver, by, value, timeout=10):
    """Chờ element có thể click được"""
    try:
        element = WebDriverWait(driver, timeout).until(
            EC.element_to_be_clickable((by, value))
        )
        return element
    except Exception:
        return None

def gui_tin_nhan_an_toan(driver, o_nhap_lieu, noi_dung):
    """Gửi tin nhắn an toàn với retry"""
    max_retries = 3
    for attempt in range(max_retries):
        try:
            o_nhap_lieu.click()
            time.sleep(0.3)
            driver.execute_script(
                "arguments[0].focus(); document.execCommand('insertText', false, arguments[1]);",
                o_nhap_lieu, noi_dung
            )
            time.sleep(0.3)
            o_nhap_lieu.send_keys(Keys.ENTER)
            STATS["total_messages_sent"] += 1
            return True
        except Exception as e:
            logger.error(f"Lỗi gửi tin nhắn lần {attempt + 1}: {e}")
            if attempt < max_retries - 1:
                time.sleep(1)
    return False

def gui_hinh_anh(driver, image_paths, log_func):
    """Gửi nhiều hình ảnh qua Messenger
    
    Args:
        driver: Selenium WebDriver
        image_paths: List đường dẫn ảnh
        log_func: Hàm log
    
    Returns:
        bool: True nếu gửi thành công
    """
    try:
        valid_paths = [p for p in image_paths if os.path.exists(p)]
        if not valid_paths:
            log_func("⚠️ Không tìm thấy file ảnh nào!")
            return False
        
        # Gửi từng ảnh một - tìm lại input mỗi lần
        for img_path in valid_paths:
            try:
                # Tìm lại input file mỗi lần để tránh stale element
                file_input = driver.find_element(By.CSS_SELECTOR, "input[type='file']")
                file_input.send_keys(img_path)
                log_func(f"📷 Đã đính kèm: {os.path.basename(img_path)}")
                time.sleep(1)  # Đợi ảnh load
            except Exception as e:
                log_func(f"⚠️ Lỗi đính kèm {os.path.basename(img_path)}: {str(e)[:30]}")
                continue
        
        # Đợi tất cả ảnh load xong
        time.sleep(2)
        
        # Tìm ô nhập và nhấn Enter để gửi
        o_nhap = wait_for_clickable(driver, By.XPATH, "//div[@role='textbox' and @aria-label='Tin nhắn']", timeout=5)
        if o_nhap:
            o_nhap.send_keys(Keys.ENTER)
            log_func(f"✅ Đã gửi {len(valid_paths)} ảnh")
            return True
        
        return False
        
    except Exception as e:
        logger.error(f"Lỗi gửi hình ảnh: {e}")
        log_func(f"❌ Lỗi gửi ảnh: {str(e)[:50]}")
        return False

def xu_ly_gui_hinh_san_pham(driver, response_text, log_func, conversation_id=None):
    """Xử lý gửi hình sản phẩm nếu AI yêu cầu (chỉ gửi 1 lần mỗi sản phẩm/conversation)
    
    Args:
        driver: Selenium WebDriver
        response_text: Text trả lời từ AI
        log_func: Hàm log
        conversation_id: ID conversation để track đã gửi ảnh chưa
    
    Returns:
        str: Text đã loại bỏ tag [GỬI_HÌNH:...]
    """
    import re
    
    # Tìm pattern [GỬI_HÌNH:tên_sản_phẩm]
    pattern = r'\[GỬI_HÌNH:([^\]]+)\]'
    matches = re.findall(pattern, response_text)
    
    if not matches:
        return response_text
    
    # Loại bỏ tag khỏi text
    clean_text = re.sub(pattern, '', response_text).strip()
    
    # Lấy set ảnh đã gửi cho conversation này
    sent_images = set()
    if conversation_id and conversation_id in CONVERSATION_CACHE:
        sent_images = CONVERSATION_CACHE[conversation_id].get("sent_images", set())
    
    # Gửi hình cho từng sản phẩm được yêu cầu
    for product_name in matches:
        product_name = product_name.strip()
        
        # Tìm sản phẩm phù hợp (so sánh linh hoạt)
        found_product = None
        for active_product in PRODUCT_SETTINGS["active_products"]:
            # So sánh trực tiếp
            if active_product.lower() == product_name.lower():
                found_product = active_product
                break
            # So sánh tên trong mo_ta.txt
            info = load_product_info(active_product)
            if info["ten"].lower() == product_name.lower():
                found_product = active_product
                break
            # So sánh một phần
            if product_name.lower() in info["ten"].lower() or info["ten"].lower() in product_name.lower():
                found_product = active_product
                break
        
        if found_product:
            # Kiểm tra đã gửi ảnh sản phẩm này chưa
            if found_product in sent_images:
                log_func(f"📷 Đã gửi ảnh '{found_product}' trước đó, bỏ qua")
                continue
            
            product_info = load_product_info(found_product)
            if product_info["images"]:
                log_func(f"🛒 Gửi hình sản phẩm: {found_product} ({len(product_info['images'])} ảnh)")
                if gui_hinh_anh(driver, product_info["images"], log_func):
                    # Đánh dấu đã gửi
                    sent_images.add(found_product)
                    if conversation_id:
                        if conversation_id not in CONVERSATION_CACHE:
                            CONVERSATION_CACHE[conversation_id] = {"last_messages": [], "last_reply_time": None, "sent_images": set()}
                        CONVERSATION_CACHE[conversation_id]["sent_images"] = sent_images
            else:
                log_func(f"⚠️ Sản phẩm '{found_product}' không có ảnh")
        else:
            log_func(f"⚠️ Không tìm thấy sản phẩm: '{product_name}'")
    
    return clean_text
    
    return clean_text

def lay_lich_su_chat_tren_man_hinh(driver, limit=None):
    """Lấy lịch sử chat với giới hạn số tin và ký tự
    
    Args:
        driver: Selenium WebDriver
        limit: Số tin nhắn tối đa (None = dùng CONTEXT_SETTINGS["max_messages"])
    
    Returns:
        List[dict]: Danh sách tin nhắn với role và content
    """
    try:
        max_messages = limit if limit is not None else CONTEXT_SETTINGS["max_messages"]
        min_messages = CONTEXT_SETTINGS["min_messages"]
        max_chars = CONTEXT_SETTINGS["max_chars"]
            
        bong_bong_chat = wait_for_elements(driver, By.XPATH, "//div[@dir='auto']", timeout=5)
        if not bong_bong_chat:
            return []
        
        # Lấy tối đa max_messages tin gần nhất
        if len(bong_bong_chat) > max_messages:
            bong_bong_chat = bong_bong_chat[-max_messages:]
            
        # Parse tất cả tin nhắn
        all_messages = []
        for tin in bong_bong_chat:
            try:
                text = tin.text.strip()
                if not text:
                    continue
                    
                class_tin = tin.get_attribute("class") or ""
                
                if CLASS_CUA_KHACH in class_tin:
                    role = "user"
                else:
                    role = "assistant"
                    
                all_messages.append({"role": role, "content": text})
            except Exception as e:
                logger.debug(f"Lỗi đọc tin nhắn: {e}")
                continue
        
        # Áp dụng giới hạn ký tự (giữ lại ít nhất min_messages tin)
        history = []
        total_chars = 0
        
        # Duyệt từ tin mới nhất về cũ
        for msg in reversed(all_messages):
            msg_len = len(msg["content"])
            
            # Luôn giữ ít nhất min_messages tin
            if len(history) < min_messages:
                history.insert(0, msg)
                total_chars += msg_len
            # Nếu chưa vượt giới hạn ký tự, thêm tiếp
            elif total_chars + msg_len <= max_chars:
                history.insert(0, msg)
                total_chars += msg_len
            else:
                # Đã đủ hoặc vượt giới hạn
                break
                
        return history
        
    except Exception as e:
        logger.error(f"Lỗi lấy lịch sử chat: {e}")
        return []

def xu_ly_cuoc_goi_den(driver, log_func):
    """Kiểm tra và tắt popup cuộc gọi"""
    try:
        call_btn = driver.find_element(By.CSS_SELECTOR, "body > div.__fb-light-mode.x1n2onr6.x1vjfegm > div.x9f619.x1n2onr6.x1ja2u2z > div > div.x1uvtmcs.x4k7w5x.x1h91t0o.x1beo9mf.xaigb6o.x12ejxvf.x3igimt.xarpa2k.xedcshv.x1lytzrv.x1t2pt76.x7ja8zs.x1n2onr6.x1qrby5j.x1jfb8zj > div > div > div > div.html-div.xdj266r.x14z9mp.xat24cr.x1lziwak.xexx8yu.xyri2b.x18d9i69.x1c1uobl > div > div > div > div.x9f619.x1n2onr6.x1ja2u2z.x78zum5.xdt5ytf.x193iq5w.x1l7klhg.x1iyjqo2.xs83m0k.x2lwn1j.x106a9eq.x1xnnf8n.xz9dl7a.xsag5q8 > div > div:nth-child(1) > div > div > div.x9f619.x1n2onr6.x1ja2u2z.x78zum5.xdt5ytf.x2lah0s.x193iq5w.x6s0dn4.xf7dkkf.xv54qhq.xzueoph.xdj266r > div > div.x9f619.x1n2onr6.x1ja2u2z.__fb-light-mode.xt0psk2")
        call_btn.click()
        log_func("📞 Đã tắt cuộc gọi đến")
        logger.info("Đã tắt cuộc gọi đến")
        return True
    except Exception:
        return False

def hoi_chatgpt_co_ngu_canh(list_api_keys, li_su_chat_realtime, log_func, customer_context=""):
    """Hỏi ChatGPT với cơ chế chọn key thông minh"""
    max_retries = 5
    
    # Khởi tạo trạng thái cho các key mới
    for key in list_api_keys:
        if key not in API_STATUS_MAP:
            API_STATUS_MAP[key] = {"active": True, "usage_count": 0}

    for i in range(max_retries):
        # Chọn key tốt nhất (ít dùng nhất trong số active)
        current_key = get_best_api_key(list_api_keys)
        
        if not current_key:
            log_func("❌ HẾT API: Tất cả key đều đang cooldown hoặc bị tắt!")
            logger.error("Hết API key khả dụng")
            STATS["errors"] += 1
            return ERROR_MESSAGES["no_api"]

        try:
            client = OpenAI(api_key=current_key)
            
            # Thêm product context nếu bật
            product_context = build_product_context()
            system_prompt = CURRENT_NHAN_CACH
            if product_context:
                system_prompt += product_context
            if customer_context:
                system_prompt += customer_context
            
            messages_payload = [{"role": "system", "content": system_prompt}]
            messages_payload.extend(li_su_chat_realtime)
            messages_payload.append({
                "role": "system",
                "content": CURRENT_LUU_Y
            })

            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=messages_payload,
                temperature=TEMPERATURE_SETTINGS["chat"],
            )
            
            # Thành công - reset error count và tăng usage
            mark_key_success(current_key)
            logger.info(f"API call thành công với key ...{current_key[-4:]}")
            
            return response.choices[0].message.content.strip()

        except Exception as e:
            error_msg = str(e)
            log_func(f"⚠️ Lỗi lần {i+1} (Key ...{current_key[-4:]}): {error_msg[:50]}...")
            logger.error(f"API error với key {current_key[-8:]}: {error_msg}")
            
            # Đánh dấu lỗi với cơ chế cooldown
            mark_key_error(current_key, log_func)
            STATS["errors"] += 1
            
            time.sleep(1)

    return ERROR_MESSAGES["api_fail"]

def run_bot_process(profile_name, list_api_keys, stop_event, log_func):
    """Chạy bot với xử lý lỗi và cleanup tốt hơn"""
    driver = None
    reset_stats()
    
    try:
        current_dir = os.getcwd()
        profile_path = os.path.join(current_dir, "profiles", profile_name)
        if not os.path.exists(profile_path):
            os.makedirs(profile_path)
            
        options = webdriver.ChromeOptions()
        options.add_argument(f"--user-data-dir={profile_path}")
        options.add_argument("--disable-notifications")
        options.add_argument("--disable-popup-blocking")
        
        log_func(f"🚀 {profile_name}: Đang mở trình duyệt...")
        logger.info(f"Khởi động bot cho profile: {profile_name}")
        
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=options)
        
        log_func(f"🌍 {profile_name}: Đang vào Messenger...")
        driver.get("https://www.facebook.com/messages/t/")
        
        # Chờ trang load xong thay vì sleep cứng
        wait_for_element(driver, By.XPATH, "//div[@dir='auto']", timeout=15)
        time.sleep(2)
        
        # Click vào tab "Chưa đọc" để lọc tin nhắn
        try:
            driver.execute_script("""
                document.evaluate("//span[text()='Chưa đọc']", document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue.click()
            """)
            log_func(f"📌 {profile_name}: Đã chuyển sang tab 'Chưa đọc'")
            time.sleep(1)
        except Exception as e:
            logger.debug(f"Không click được tab Chưa đọc: {e}")
        
        noi_dung_cuoi_cung_da_xu_ly = ""
        
        # Lấy tin cuối cùng ban đầu
        try:
            bong_bong_chat = driver.find_elements(By.XPATH, "//div[@dir='auto']")
            if bong_bong_chat:
                tin_cuoi = bong_bong_chat[-1]
                if CLASS_CUA_KHACH not in (tin_cuoi.get_attribute("class") or ""):
                    noi_dung_cuoi_cung_da_xu_ly = tin_cuoi.text.strip()
        except Exception as e:
            logger.debug(f"Không lấy được tin cuối ban đầu: {e}")

        log_func(f"✅ {profile_name}: Bot đã sẵn sàng!")
        logger.info(f"Bot {profile_name} đã sẵn sàng")
        
        while not stop_event.is_set():
            try:
                # Xử lý cuộc gọi đến
                xu_ly_cuoc_goi_den(driver, log_func)
                
                # BƯỚC 1: Kiểm tra tin nhắn hiện tại trước
                can_tra_loi_hien_tai = False
                try:
                    bong_bong = driver.find_elements(By.XPATH, "//div[@dir='auto']")
                    if bong_bong:
                        tin_cuoi = bong_bong[-1]
                        text = tin_cuoi.text.strip()
                        is_khach = CLASS_CUA_KHACH in (tin_cuoi.get_attribute("class") or "")
                        
                        if is_khach and text and text != noi_dung_cuoi_cung_da_xu_ly:
                            can_tra_loi_hien_tai = True
                            log_func(f"📩 {profile_name}: Có tin mới trong cuộc trò chuyện hiện tại!")
                except Exception as e:
                    logger.debug(f"Lỗi kiểm tra tin hiện tại: {e}")
                
                # BƯỚC 2: Nếu không có tin mới ở hiện tại, mới tìm tin chưa đọc khác
                message_found = False
                if can_tra_loi_hien_tai:
                    message_found = True
                else:
                    # Tìm tin nhắn chưa đọc ở conversation khác
                    ds_chua_doc = driver.find_elements(By.XPATH, "//div[text()='Tin nhắn chưa đọc:']")
                    
                    if ds_chua_doc:
                        log_func(f"⚡ {profile_name}: Có tin chưa đọc ở conversation khác!")
                        logger.info(f"{profile_name}: Phát hiện tin nhắn chưa đọc")
                        
                        tin_can_xu_ly = ds_chua_doc[0]
                        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", tin_can_xu_ly)
                        time.sleep(0.5)
                        
                        # Thử click với nhiều cách
                        try:
                            ActionChains(driver).move_to_element(tin_can_xu_ly).click().perform()
                        except Exception:
                            try:
                                row = tin_can_xu_ly.find_element(By.XPATH, "./ancestor::div[@role='row']")
                                driver.execute_script("arguments[0].click();", row)
                            except Exception:
                                driver.execute_script("arguments[0].click();", tin_can_xu_ly)
                        
                        # Chờ conversation load
                        time.sleep(2)
                        wait_for_element(driver, By.XPATH, "//div[@role='textbox' and @aria-label='Tin nhắn']", timeout=5)
                        message_found = True

                if message_found:
                    # Kiểm tra có tin nhắn của khách chưa được trả lời không
                    # (có thể khách gửi nhiều tin liên tiếp, tin cuối là icon nhưng tin trước cần trả lời)
                    try:
                        bong_bong_chat_hien_tai = driver.find_elements(By.XPATH, "//div[@dir='auto']")
                        if bong_bong_chat_hien_tai:
                            # Tìm tin cuối cùng của bot (page)
                            last_bot_index = -1
                            for i in range(len(bong_bong_chat_hien_tai) - 1, -1, -1):
                                class_tin = bong_bong_chat_hien_tai[i].get_attribute("class") or ""
                                if CLASS_CUA_KHACH not in class_tin:
                                    last_bot_index = i
                                    break
                            
                            # Kiểm tra có tin của khách sau tin bot cuối không
                            has_customer_msg = False
                            for i in range(last_bot_index + 1, len(bong_bong_chat_hien_tai)):
                                class_tin = bong_bong_chat_hien_tai[i].get_attribute("class") or ""
                                if CLASS_CUA_KHACH in class_tin:
                                    has_customer_msg = True
                                    break
                            
                            if not has_customer_msg:
                                log_func(f"🚫 {profile_name}: Không có tin khách mới sau tin bot. Bỏ qua.")
                                time.sleep(2)
                                continue
                    except Exception as e:
                        logger.warning(f"Lỗi check chủ tin nhắn: {e}")

                    # Lấy ngữ cảnh và trả lời (dùng max_messages từ CONTEXT_SETTINGS)
                    history_context = lay_lich_su_chat_tren_man_hinh(driver)
                    
                    # Lấy conversation ID (dùng URL hiện tại)
                    try:
                        conv_id = driver.current_url.split("/t/")[-1].split("?")[0] if "/t/" in driver.current_url else "unknown"
                        # Loại bỏ /# và các ký tự thừa ở cuối
                        conv_id = conv_id.rstrip("/#").rstrip("/").rstrip("#")
                    except:
                        conv_id = "unknown"
                    
                    # Kiểm tra spam
                    if detect_spam(history_context):
                        log_func(f"🚫 {profile_name}: Phát hiện SPAM! Bỏ qua.")
                        logger.info(f"{profile_name}: Bỏ qua spam từ conversation {conv_id}")
                        noi_dung_cuoi_cung_da_xu_ly = history_context[-1]['content'] if history_context else ""
                        time.sleep(2)
                        continue
                    
                    # Kiểm tra cooldown
                    if check_cooldown(conv_id):
                        log_func(f"⏳ {profile_name}: Đang cooldown, đợi...")
                        time.sleep(1)
                        continue
                    
                    # Thử trích xuất và lưu thông tin khách hàng bằng AI
                    existing_customer = get_saved_customer_info(conv_id)
                    customer_info = extract_customer_info_with_ai(history_context, list_api_keys, log_func, existing_customer)
                    if customer_info:
                        if save_customer_info(conv_id, customer_info, profile_name):
                            saved_fields = [k for k, v in customer_info.items() if v]
                            if saved_fields:
                                log_func(f"📝 {profile_name}: Lưu thông tin khách: {', '.join(saved_fields)}")
                    
                    if history_context and not history_context[-1]['content']:
                        history_context[-1]['content'] = "[Khách gửi ảnh/icon]"
                        log_func(f"🖼️ {profile_name}: Khách gửi ảnh.")
                    else:
                        log_func(f"📩 {profile_name}: Đã đọc ngữ cảnh ({len(history_context)} tin).")

                    # Thêm context khách hàng đã có
                    customer_context = build_customer_context(conv_id)
                    
                    # Lấy SĐT từ thông tin khách (nếu có)
                    customer_sdt = ""
                    saved_customer = get_saved_customer_info(conv_id)
                    if saved_customer:
                        customer_sdt = saved_customer.get("sdt", "")
                    
                    # Thêm context lịch hẹn (nếu bật)
                    appointment_context = build_appointment_context(conv_id, customer_sdt)
                    
                    # Xử lý lịch hẹn
                    if APPOINTMENT_SETTINGS["enabled"]:
                        existing_appt = get_saved_appointment(conv_id)
                        appt_info = extract_appointment_info_with_ai(history_context, list_api_keys, customer_sdt)
                        
                        if appt_info:
                            # Trường hợp 1: Khách mới đồng ý lần đầu
                            if appt_info.get("dong_y") == True:
                                if appt_info.get("sdt") and appt_info.get("thoi_gian"):
                                    if save_appointment(conv_id, appt_info, profile_name):
                                        log_func(f"📅 {profile_name}: Lưu lịch hẹn: {appt_info['sdt']} - {appt_info['thoi_gian']}")
                            
                            # Trường hợp 2: Đã có lịch hẹn, khách đổi thời gian
                            elif existing_appt and appt_info.get("thoi_gian"):
                                if appt_info["thoi_gian"] != existing_appt.get("thoi_gian"):
                                    existing_appt["thoi_gian"] = appt_info["thoi_gian"]
                                    update_appointment_in_file(conv_id, existing_appt, profile_name)
                                    log_func(f"📅 {profile_name}: Cập nhật lịch hẹn: {appt_info['thoi_gian']}")
                    
                    cau_tra_loi = hoi_chatgpt_co_ngu_canh(list_api_keys, history_context, log_func, customer_context + appointment_context)
                    
                    # Xử lý gửi hình sản phẩm nếu có (chỉ gửi 1 lần mỗi SP/conversation)
                    if PRODUCT_SETTINGS["enabled"] and "[GỬI_HÌNH:" in cau_tra_loi:
                        cau_tra_loi = xu_ly_gui_hinh_san_pham(driver, cau_tra_loi, log_func, conv_id)
                    
                    # Tìm ô nhập với wait
                    o_nhap = wait_for_clickable(driver, By.XPATH, "//div[@role='textbox' and @aria-label='Tin nhắn']", timeout=5)
                    
                    if o_nhap:
                        if gui_tin_nhan_an_toan(driver, o_nhap, cau_tra_loi):
                            log_func(f"🚀 {profile_name}: Bot rep: {cau_tra_loi[:100]}...")
                            logger.info(f"{profile_name} đã trả lời: {cau_tra_loi[:50]}...")
                            noi_dung_cuoi_cung_da_xu_ly = cau_tra_loi
                            # Cập nhật cooldown
                            update_conversation_cache(conv_id, replied=True)
                        else:
                            log_func(f"❌ {profile_name}: Không gửi được tin nhắn!")
                            STATS["errors"] += 1
                    else:
                        log_func(f"❌ {profile_name}: Không tìm thấy ô nhập tin nhắn!")
                        STATS["errors"] += 1
                    
                    time.sleep(2)
                    
                time.sleep(2)
                
            except Exception as e:
                logger.error(f"{profile_name} lỗi trong vòng lặp: {e}")
                STATS["errors"] += 1
                time.sleep(3)
                continue

    except Exception as e:
        log_func(f"🔥 {profile_name} Lỗi Fatal: {str(e)}")
        logger.critical(f"{profile_name} Fatal error: {e}")
        
    finally:
        # Cleanup
        if driver:
            try:
                driver.quit()
            except Exception:
                pass
        
        stats = get_stats()
        log_func(f"🛑 {profile_name}: Đã đóng. Đã gửi {stats['total_messages_sent']} tin, lỗi {stats['errors']} lần.")
        logger.info(f"{profile_name} đã dừng. Stats: {stats}")

def open_browser_setup(profile_name, log_func):
    """Mở browser để setup với xử lý tốt hơn"""
    driver = None
    try:
        current_dir = os.getcwd()
        profile_path = os.path.join(current_dir, "profiles", profile_name)
        if not os.path.exists(profile_path):
            os.makedirs(profile_path)
            
        options = webdriver.ChromeOptions()
        options.add_argument(f"--user-data-dir={profile_path}")
        options.add_argument("--disable-notifications")
        
        log_func(f"🛠 {profile_name}: Đang mở trình duyệt để Setup...")
        logger.info(f"Mở setup cho profile: {profile_name}")
        
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=options)
        
        driver.get("https://www.facebook.com")
        log_func(f"✅ {profile_name}: Đã mở xong! Hãy đăng nhập thủ công.")
        log_func(f"👉 Khi nào xong, hãy tắt trình duyệt này đi.")
        
        # Chờ browser đóng
        while True:
            try:
                _ = driver.window_handles
                time.sleep(1)
            except Exception:
                break
                
        log_func(f"🛑 {profile_name}: Đã hoàn tất Setup (Trình duyệt đã tắt).")
        logger.info(f"Setup hoàn tất cho profile: {profile_name}")
        
    except Exception as e:
        log_func(f"❌ Lỗi mở Setup: {e}")
        logger.error(f"Lỗi setup {profile_name}: {e}")
        
    finally:
        try:
            if driver:
                driver.quit()
        except Exception:
            pass


