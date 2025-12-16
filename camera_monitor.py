import psycopg2
from psycopg2.extras import RealDictCursor
import schedule
import time
from ping3 import ping
import logging
import sys
from datetime import datetime, timedelta

# === НАСТРОЙКИ ПОДКЛЮЧЕНИЯ К БАЗЕ ДАННЫХ ===
DB_CONFIG = {
    'host': 'localhost',
    'database': 'cameradb',        # ← ЗАМЕНИ ЭТО
    'user': 'postgres',               # ← ЗАМЕНИ ЭТО
    'password': 'Kostyayugrin-44',       # ← ЗАМЕНИ ЭТО
    'port': 5432
}

PING_TIMEOUT = 1.0   # Таймаут пинга в секундах
OFFLINE_THRESHOLD = timedelta(minutes=5)  # Порог для статуса offline

# === НАСТРОЙКА ЛОГГИРОВАНИЯ ===
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("camera_monitor.log", encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger()

def get_db_connection():
    return psycopg2.connect(**DB_CONFIG)

def fetch_cameras():
    """Получает список камер из базы данных."""
    with get_db_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT id, name, ip_address, status, last_seen FROM cameras")
            return cur.fetchall()

def update_camera_status(camera_id, status, last_seen=None):
    """Обновляет статус камеры в базе."""
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            if status == 'offline':
                cur.execute("""
                    UPDATE cameras
                    SET status = %s, last_offline = %s
                    WHERE id = %s
                """, (status, datetime.now(), camera_id))
            else:
                cur.execute("""
                    UPDATE cameras
                    SET status = %s, last_seen = %s
                    WHERE id = %s
                """, (status, last_seen, camera_id))
            conn.commit()

def ping_camera(ip):
    """Пытается пропинговать IP-адрес. Возвращает True, если есть ответ."""
    try:
        delay = ping(ip, timeout=PING_TIMEOUT)
        return delay is not None
    except Exception as e:
        logger.error(f"Ping error for {ip}: {e}")
        return False

def check_all_cameras():
    """Проверяет все камеры и обновляет их статусы."""
    logger.info("Starting camera check cycle...")
    cameras = fetch_cameras()

    for cam in cameras:
        ip = str(cam['ip_address'])
        cam_id = cam['id']
        name = cam['name']
        current_status = cam['status']
        last_seen = cam['last_seen']

        is_online = ping_camera(ip)
        now = datetime.now()

        if is_online:
            if current_status != 'online':
                logger.info(f"🟢 {name} ({ip}) is now ONLINE")
            update_camera_status(cam_id, 'online', now)
        else:
            # Проверяем, прошло ли больше 5 минут с последнего успешного пинга
            if last_seen is None or (now - last_seen) > OFFLINE_THRESHOLD:
                if current_status != 'offline':
                    logger.warning(f"🔴 {name} ({ip}) is now OFFLINE (no response for >5 min)")
                update_camera_status(cam_id, 'offline')
            else:
                logger.debug(f"⏳ {name} ({ip}) not responding, but within grace period")

def main():
    """Основная функция запуска."""
    logger.info("=== Camera Monitor Started ===")
    check_all_cameras()  # Первый запуск сразу
    schedule.every(1).seconds.do(check_all_cameras)

    while True:
        schedule.run_pending()
        time.sleep(0.1)

if __name__ == '__main__':
    main()