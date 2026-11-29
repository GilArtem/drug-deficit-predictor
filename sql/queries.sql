-- ============================================================
-- АНАЛИТИЧЕСКИЕ ЗАПРОСЫ
-- ============================================================
-- Этот файл содержит запросы, использованные в EDA и для проверки данных.

-- ============================================================
-- 1. ОБЩАЯ СТАТИСТИКА
-- ============================================================
-- 1.1. Количество записей в каждой таблице raw_data
SELECT 'drug_products' AS table_name, COUNT(*) AS row_count FROM raw_data.drug_products
UNION ALL
SELECT 'mnn_reference', COUNT(*) FROM raw_data.mnn_reference
UNION ALL
SELECT 'unit_reference', COUNT(*) FROM raw_data.unit_reference
UNION ALL
SELECT 'interchange_groups', COUNT(*) FROM raw_data.interchange_groups
UNION ALL
SELECT 'interchange_members', COUNT(*) FROM raw_data.interchange_members;

-- 1.2. Распределение actual (актуальные vs неактуальные)
SELECT 
    actual,
    COUNT(*) AS count,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER(), 2) AS percentage
FROM raw_data.drug_products
GROUP BY actual
ORDER BY actual;

-- ============================================================
-- 2. АНАЛИЗ ЖНВЛП И НАРКОТИЧЕСКИХ ПРЕПАРАТОВ
-- ============================================================
-- 2.1. Доля ЖНВЛП (жизненно важных препаратов)
SELECT 
    essential_medicines,
    COUNT(*) AS count,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER(), 2) AS percentage
FROM raw_data.drug_products
WHERE actual = TRUE
GROUP BY essential_medicines;

-- 2.2. Доля наркотических/психотропных препаратов
SELECT 
    narcotic_psychotropic,
    COUNT(*) AS count,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER(), 2) AS percentage
FROM raw_data.drug_products
WHERE actual = TRUE
GROUP BY narcotic_psychotropic;

-- ============================================================
-- 3. АНАЛИЗ СТРАН И ПРОИЗВОДИТЕЛЕЙ
-- ============================================================
-- 3.1. Топ-15 стран-производителей
SELECT 
    country,
    COUNT(*) AS count
FROM raw_data.drug_products
WHERE actual = TRUE
GROUP BY country
ORDER BY count DESC
LIMIT 15;

-- 3.2. Топ-15 производителей
SELECT 
    name_producer,
    COUNT(*) AS count
FROM raw_data.drug_products
WHERE actual = TRUE
GROUP BY name_producer
ORDER BY count DESC
LIMIT 15;

-- ============================================================
-- 4. АНАЛИЗ ATC-КОДОВ
-- ============================================================
-- 4.1. Распределение по первой букве ATC (анатомическая группа)
SELECT 
    LEFT(code_atc, 1) AS atc_group,
    COUNT(*) AS count
FROM raw_data.drug_products
WHERE actual = TRUE AND code_atc IS NOT NULL AND code_atc != '~'
GROUP BY LEFT(code_atc, 1)
ORDER BY count DESC;

-- 4.2. Количество препаратов с неизвестным ATC
SELECT 
    COUNT(*) AS unknown_atc_count,
    ROUND(COUNT(*) * 100.0 / (SELECT COUNT(*) FROM raw_data.drug_products WHERE actual = TRUE), 2) AS percentage
FROM raw_data.drug_products
WHERE actual = TRUE AND (code_atc IS NULL OR code_atc = '~');

-- ============================================================
-- 5. АНАЛИЗ ГРУПП ВЗАИМОЗАМЕНЯЕМОСТИ
-- ============================================================
-- 5.1. Покрытие interchange_members 
SELECT
    COUNT(DISTINCT dp.smnn_code) AS total_smnn,
    COUNT(DISTINCT im.smnn_code) AS with_analogs,
    ROUND(COUNT(DISTINCT im.smnn_code) * 100.0 / COUNT(DISTINCT dp.smnn_code), 2) AS pct_with_analogs
FROM raw_data.drug_products dp
LEFT JOIN raw_data.interchange_members im ON dp.smnn_code = im.smnn_code
WHERE dp.actual = TRUE;

-- Запрос показывает, что только 26.75% актуальных СМНН имеют записи в interchange_members.
-- По этой причине в проекте мы используем ATC-признаки (Level 4) вместо interchange_members.

-- ============================================================
-- 6. АНАЛИЗ ДАТ РЕГИСТРАЦИИ
-- ============================================================
-- 6.1. Распределение по годам регистрации
SELECT 
    EXTRACT(YEAR FROM date_registration) AS reg_year,
    COUNT(*) AS count
FROM raw_data.drug_products
WHERE actual = TRUE AND date_registration IS NOT NULL
GROUP BY EXTRACT(YEAR FROM date_registration)
ORDER BY reg_year;

-- 6.2. Возраст препаратов (в годах)
SELECT 
    ROUND(AVG((CURRENT_DATE - date_registration) / 365.25), 2) AS avg_age_years,
    MIN((CURRENT_DATE - date_registration) / 365.25) AS min_age_years,
    MAX((CURRENT_DATE - date_registration) / 365.25) AS max_age_years
FROM raw_data.drug_products
WHERE actual = TRUE AND date_registration IS NOT NULL;

-- ============================================================
-- 7. ПРОВЕРКА КАЧЕСТВА ДАННЫХ
-- ============================================================
-- 7.1. Количество пропусков в ключевых полях
SELECT 
    COUNT(*) FILTER (WHERE code_atc IS NULL OR code_atc = '~') AS null_atc,
    COUNT(*) FILTER (WHERE standard_doze IS NULL) AS null_doze,
    COUNT(*) FILTER (WHERE ktru_code IS NULL) AS null_ktru
FROM raw_data.drug_products
WHERE actual = TRUE;

-- 7.2. Дубликаты по (name_trade, name_producer)
SELECT 
    name_trade,
    name_producer,
    COUNT(*) AS duplicate_count
FROM raw_data.drug_products
WHERE actual = TRUE
GROUP BY name_trade, name_producer
HAVING COUNT(*) > 1
ORDER BY duplicate_count DESC
LIMIT 10;

-- ============================================================
-- 8. ПРОВЕРКА СЛОЁВ
-- ============================================================
-- 8.1. Количество записей в каждом слое
SELECT 'raw_data.drug_products' AS layer, COUNT(*) AS row_count FROM raw_data.drug_products
UNION ALL
SELECT 'cleaned_data.drug_products_cleaned', COUNT(*) FROM cleaned_data.drug_products_cleaned
UNION ALL
SELECT 'cleaned_data.drug_products_agg', COUNT(*) FROM cleaned_data.drug_products_agg
UNION ALL
SELECT 'features_layer.drug_features_historical', COUNT(*) FROM features_layer.drug_features_historical
UNION ALL
SELECT 'synthetic_data.drug_features_2', COUNT(*) FROM synthetic_data.drug_features_2;

-- ============================================================
-- 9. ПОЛЕЗНЫЕ ЗАПРОСЫ ДЛЯ API
-- ============================================================
-- 9.1. Поиск препарата по названию
SELECT 
    smnn_code,
    standard_inn,
    standard_form,
    standard_doze,
    ARRAY_AGG(DISTINCT name_trade) AS trade_names
FROM cleaned_data.drug_products_cleaned
WHERE actual = TRUE AND (
    name_trade ILIKE '%ибупрофен%' OR
    standard_inn ILIKE '%ибупрофен%'
)
GROUP BY smnn_code, standard_inn, standard_form, standard_doze
LIMIT 20;

-- 9.2. Получение признаков для конкретного СМНН (на примере ибупрофена)
SELECT *
FROM features_layer.drug_features_historical
WHERE smnn_code = '21.20.10.221-000003-1-00057-0000000000000';