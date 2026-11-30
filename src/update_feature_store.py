"""
src/update_feature_store.py
ETL-скрипт для обновления витрины признаков.

Запуск:
    python -m src.update_feature_store

Логика (всё в одной атомарной транзакции):
1. Снимок: копируем текущее состояние drug_features_historical в drug_features_historical_archive.
2. Очистка: удаляем старые строки из drug_features_historical (TRUNCATE).
3. Загрузка: объединяем готовые статические признаки из cleaned_data 
   с динамическими признаками из synthetic_data и вставляем в drug_features_historical.
"""
import logging
import sys
from pathlib import Path
from sqlalchemy import create_engine, text

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.config import get_settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


# ============================================================
# SQL-ЗАПРОСЫ
# ============================================================

# 1. Объединение готовых статических и динамических признаков
MERGE_QUERY = text("""
    WITH dynamic_agg AS (
        SELECT 
            ds.smnn_code,
            ROUND(AVG(ds.sales_quantity)::NUMERIC, 2) AS avg_sales_3m,
            ROUND(AVG(dst.stock_quantity)::NUMERIC, 2) AS avg_stock_3m
        FROM synthetic_data.drug_sales_2 ds
        JOIN synthetic_data.drug_stock_2 dst 
          ON ds.smnn_code = dst.smnn_code AND ds.month = dst.month
        GROUP BY ds.smnn_code
    )
    SELECT 
        a.smnn_code,
        a.standard_inn,
        a.products_count,
        a.producers_count,
        a.countries_count,
        a.is_essential,
        a.is_narcotic,
        a.has_atc_substitutes,
        ROUND(a.avg_age::NUMERIC, 2) AS avg_age,
        ROUND(d.avg_sales_3m::NUMERIC, 2) AS avg_sales_3m,
        ROUND(d.avg_stock_3m::NUMERIC, 2) AS avg_stock_3m
    FROM cleaned_data.drug_products_agg a
    LEFT JOIN dynamic_agg d ON a.smnn_code = d.smnn_code
""")


# 2. Снимок: копируем текущее состояние в архив
SNAPSHOT_QUERY = text("""
    INSERT INTO features_layer.drug_features_historical_archive (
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
    )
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


# 3. Очистка основной таблицы
CLEAR_QUERY = text("TRUNCATE TABLE features_layer.drug_features_historical")


# 4. Загрузка новых данных
INSERT_QUERY = text("""
    INSERT INTO features_layer.drug_features_historical (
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
    ) VALUES (
        :smnn_code, 
        :standard_inn,
        :products_count, 
        :producers_count,
        :countries_count, 
        :is_essential, 
        :is_narcotic, 
        :has_atc_substitutes,
        :avg_age, 
        :avg_sales_3m, 
        :avg_stock_3m
    )
""")


# ============================================================
# ГЛАВНАЯ ФУНКЦИЯ
# ============================================================

def run_etl():
    """
    Запускает полный ETL-цикл обновления Feature Store.
    """
    logger.info("=" * 60)
    logger.info("🚀 Запуск ETL-пайплайна Feature Store")
    logger.info("=" * 60)
    
    settings = get_settings()
    engine = create_engine(settings.db_url)
    
    try:
        with engine.begin() as conn:
            
            # --- ШАГ 0: Считаем, сколько было строк ДО ---
            before_count = conn.execute(
                text("SELECT COUNT(*) FROM features_layer.drug_features_historical")
            ).scalar()
            logger.info(f"📊 Строк в main_table ДО: {before_count}")
            
            # --- ШАГ 1: Снимок в архив ---
            logger.info("Шаг 1/3: Создаём снимок текущего состояния в архив...")
            result = conn.execute(SNAPSHOT_QUERY)
            archived_count = result.rowcount
            logger.info(f"   ✅ В архив сохранено {archived_count} строк")
            
            # --- ШАГ 2: Очистка ---
            logger.info("Шаг 2/3: Очищаем основную таблицу (TRUNCATE)...")
            conn.execute(CLEAR_QUERY)
            logger.info("   ✅ Таблица очищена")
            
            # --- ШАГ 3: Объединение и загрузка ---
            logger.info("Шаг 3/3: Объединяем cleaned_data и synthetic_data...")
            rows = conn.execute(MERGE_QUERY).mappings().all()
            records = [dict(row) for row in rows]
            logger.info(f"   📦 Подготовлено {len(records)} уникальных СМНН")
            
            if records:
                conn.execute(INSERT_QUERY, records)
                logger.info(f"   ✅ Успешно загружено {len(records)} записей в main_table")
            else:
                logger.warning("   ⚠️ Нет данных для загрузки! Проверьте cleaned_data и synthetic_data.")
            
            # --- ШАГ 4: Финальная проверка ---
            after_count = conn.execute(
                text("SELECT COUNT(*) FROM features_layer.drug_features_historical")
            ).scalar()
            logger.info(f"📊 Строк в main_table ПОСЛЕ: {after_count}")
            
            archive_total = conn.execute(
                text("SELECT COUNT(*) FROM features_layer.drug_features_historical_archive")
            ).scalar()
            logger.info(f"📊 Всего строк в архиве: {archive_total}")
            
        logger.info("=" * 60)
        logger.info("🏁 ETL-пайплайн успешно завершен")
        logger.info("=" * 60)
        
    except Exception as e:
        logger.error(f"❌ ETL-пайплайн упал с ошибкой: {e}")
        logger.error("Транзакция автоматически откатана (rollback). Данные не повреждены.")
        raise

if __name__ == "__main__":
    run_etl()