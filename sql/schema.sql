-- ============================================================
-- СХЕМЫ БАЗЫ ДАННЫХ 
-- ============================================================
-- Этот скрипт создает все схемы, используемые в проекте.
-- Выполняется один раз при инициализации базы данных.

-- 1. RAW LAYER - исходные данные из реестра ЕСКЛП
CREATE SCHEMA IF NOT EXISTS raw_data;
COMMENT ON SCHEMA raw_data IS 'Сырые данные из реестра ЕСКЛП Минздрава РФ (не модифицируются)';

-- 2. REFERENCE LAYER - справочники для нормализации
CREATE SCHEMA IF NOT EXISTS ref_data;
COMMENT ON SCHEMA ref_data IS 'Справочники для нормализации данных';

-- 3. CLEANED LAYER - очищенные и агрегированные данные
CREATE SCHEMA IF NOT EXISTS cleaned_data;
COMMENT ON SCHEMA cleaned_data IS 'Очищенные и агрегированные данные после предобработки';

-- 4. FEATURES LAYER - витрина признаков для ML
CREATE SCHEMA IF NOT EXISTS features_layer;
COMMENT ON SCHEMA features_layer IS 'Витрина признаков для ML-модели с архивацией';

-- 5. SYNTHETIC LAYER - синтетические данные для обучения модели
CREATE SCHEMA IF NOT EXISTS synthetic_data;
COMMENT ON SCHEMA synthetic_data IS 'Синтетические временные ряды продаж и остатков для обучения ML-модели';

-- ============================================================
-- ПРОВЕРКА
-- ============================================================
SELECT schema_name 
FROM information_schema.schemata 
WHERE schema_name IN ('raw_data', 'ref_data', 'cleaned_data', 'features_layer', 'synthetic_data')
ORDER BY schema_name;