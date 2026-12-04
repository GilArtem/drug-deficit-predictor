"""
src/sync_to_redis.py
Скрипт синхронизации признаков из PostgreSQL в Redis.

Назначение:
- Заполняет Redis кэш актуальными признаками из features_layer.drug_features_historical
- Запускается после update_feature_store.py
- Может запускаться по cron для периодического обновления

Запуск:
    python -m src.sync_to_redis
"""

import sys
import logging
from pathlib import Path
from sqlalchemy import create_engine, text

# Добавляем корень проекта в path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.config import get_settings
from app.core.redis_client import set_features, get_redis_client, get_cache_stats


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


# SQL-запрос для получения всех признаков
FETCH_FEATURES_QUERY = text("""
    SELECT 
        smnn_code,
        standard_inn,
        products_count,
        producers_count,
        countries_count,
        is_essential,
        is_narcotic,
        has_atc_substitutes,
        avg_age,
        avg_sales_3m,
        avg_stock_3m
    FROM features_layer.drug_features_historical
""")


def sync_to_redis():
    """
    Синхронизирует все признаки из PostgreSQL в Redis.
    """
    logger.info("🔄 Синхронизация PostgreSQL → Redis")
    
    # Проверяем доступность Redis
    client = get_redis_client()
    if client is None:
        logger.error("❌ Redis недоступен. Синхронизация невозможна.")
        return
    
    settings = get_settings()
    engine = create_engine(settings.db_url)
    
    try:
        with engine.connect() as conn:
            # Получаем все признаки
            logger.info("📊 Чтение признаков из PostgreSQL...")
            result = conn.execute(FETCH_FEATURES_QUERY)
            rows = result.fetchall()
            
            total = len(rows)
            logger.info(f"Найдено {total} записей")
            
            # Сохраняем в Redis
            logger.info("💾 Запись в Redis...")
            success_count = 0
            error_count = 0
            
            for row in rows:
                smnn_code = row[0]
                features = {
                    "smnn_code": row[0],
                    "standard_inn": row[1],
                    "products_count": row[2],
                    "producers_count": row[3],
                    "countries_count": row[4],
                    "is_essential": row[5],
                    "is_narcotic": row[6],
                    "has_atc_substitutes": row[7],
                    "avg_age": float(row[8]) if row[8] else None,
                    "avg_sales_3m": float(row[9]) if row[9] else None,
                    "avg_stock_3m": float(row[10]) if row[10] else None,
                }
                
                if set_features(smnn_code, features):
                    success_count += 1
                else:
                    error_count += 1
            
            # Статистика
            logger.info(f"\n✅ Синхронизация завершена:")
            logger.info(f"Успешно: {success_count}")
            logger.info(f"Ошибок: {error_count}")
            logger.info(f"Всего: {total}")
            
            # Статистика кэша
            stats = get_cache_stats()
            logger.info(f"\n📊 Статистика кэша:")
            logger.info(f"Ключей: {stats.get('keys_count', 0)}")
            logger.info(f"Hit rate: {stats.get('hit_rate', 'N/A')}")
            
        logger.info("\n🏁 Синхронизация успешно завершена")
        
    except Exception as e:
        logger.error(f"❌ Ошибка синхронизации: {e}")
        raise


if __name__ == "__main__":
    sync_to_redis()