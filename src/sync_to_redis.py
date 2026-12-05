"""
src/sync_to_redis.py
Скрипт синхронизации признаков из PostgreSQL в Redis.

Назначение:
- Для каждого СМНН генерирует полный 75-признаковый вектор через FeatureBuilder
- Сохраняет в Redis с TTL из настроек (.env)
- Запускается после update_feature_store.py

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
from app.core.feature_builder import FeatureBuilder

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


# SQL-запрос для получения списка всех СМНН
FETCH_SMNN_CODES_QUERY = text("""
    SELECT DISTINCT smnn_code
    FROM features_layer.drug_features_historical
""")

def sync_to_redis():
    """
    Синхронизирует все признаки из PostgreSQL в Redis.
    Для каждого СМНН запускает FeatureBuilder и сохраняет полный 75-признаковый вектор.
    """
    settings = get_settings()
    
    logger.info(f"🔄 Синхронизация PostgreSQL → Redis (TTL={settings.redis_ttl}s = {settings.redis_ttl/3600:.1f}ч)")
    
    # Проверяем доступность Redis
    client = get_redis_client()
    if client is None:
        logger.error("❌ Redis недоступен. Синхронизация невозможна.")
        return
    
    engine = create_engine(settings.db_url)
    
    try:
        fb = FeatureBuilder(
            db_engine=engine,
            ohe_path=str(settings.ohe_path),          
            metadata_path=str(settings.metadata_path), 
        )

        logger.info("✅ FeatureBuilder инициализирован")
        
        # Получаем список всех СМНН
        with engine.connect() as conn:
            logger.info("📊 Получаю список всех СМНН...")
            result = conn.execute(FETCH_SMNN_CODES_QUERY)
            rows = result.fetchall()
            total = len(rows)
            logger.info(f"Найдено {total} СМНН")
        
        # Для каждого СМНН строим полный feature vector и сохраняем в Redis
        success_count = 0
        error_count = 0

        for i, row in enumerate(rows, 1):
            smnn_code = row[0]
            try:
                # build_features() сам сохранит в Redis с правильным TTL
                features_df = fb.build_features(smnn_code)
                
                if features_df is not None and len(features_df.columns) == 75:
                    success_count += 1
                else:
                    error_count += 1
                    logger.warning(f"⚠️ {smnn_code}: не удалось построить 75 признаков")
                
                if i % 1000 == 0:
                    logger.info(f"Обработано: {i}/{total}")
                    
            except Exception as e:
                error_count += 1
                logger.warning(f"⚠️ Ошибка для {smnn_code}: {e}")
        
        # Статистика
        logger.info(f"\n✅ Синхронизация завершена:")
        logger.info(f"Успешно: {success_count}")
        logger.info(f"Ошибок: {error_count}")
        logger.info(f"Всего: {total}")
        logger.info(f"TTL: {settings.redis_ttl} секунд ({settings.redis_ttl/3600:.1f} часов)")
        
        # Статистика кэша
        stats = get_cache_stats()
        logger.info(f"\n📊 Статистика кэша:")
        logger.info(f"Ключей: {stats.get('keys_count', 0)}")
        logger.info(f"Hit rate: {stats.get('hit_rate', 'N/A')}")
        
        logger.info("🏁 Синхронизация успешно завершена")
        
    except Exception as e:
        logger.error(f"❌ Ошибка синхронизации: {e}")
        raise

if __name__ == "__main__":
    sync_to_redis()