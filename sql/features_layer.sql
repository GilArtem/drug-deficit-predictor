-- ============================================================
-- СХЕМА: features_layer 
-- ============================================================
-- Этот скрипт создает витрину признаков для ML-модели.
-- Зависит от: schema.sql (схема features_layer должна существовать)


-- 1. Функция для автоматического обновления updated_at
CREATE OR REPLACE FUNCTION features_layer.update_updated_at()
 RETURNS trigger
 LANGUAGE plpgsql
AS $function$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$function$;



-- ============================================================
-- ТАБЛИЦА 1: drug_features_historical (Актуальные признаки)
-- ============================================================
-- Оптимизирована для быстрого чтения API
CREATE TABLE IF NOT EXISTS features_layer.drug_features_historical (
	id SERIAL PRIMARY KEY, 
    smnn_code VARCHAR,          
    standard_inn VARCHAR,
    products_count INT,
    producers_count INT,
    countries_count INT,
    is_essential BOOLEAN,
    is_narcotic BOOLEAN,
    has_atc_substitutes BOOLEAN,
    avg_age FLOAT,
    avg_sales_3m FLOAT,
    avg_stock_3m FLOAT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX idx_features_smnn_code_unique 
ON features_layer.drug_features_historical(smnn_code);


CREATE TRIGGER update_updated_at BEFORE
UPDATE
    ON
    features_layer.drug_features_historical FOR EACH ROW EXECUTE PROCEDURE features_layer.update_updated_at();


-- ============================================================
-- ТАБЛИЦА 2: drug_features_historical_archive (Архив)
-- ============================================================
-- Хранит историю изменений признаков (снимки состояния)
CREATE TABLE IF NOT EXISTS features_layer.drug_features_historical_archive (
    id SERIAL PRIMARY KEY,                  
    smnn_code VARCHAR NOT NULL,            
    standard_inn VARCHAR,
    products_count INT,
    producers_count INT,
    countries_count INT,
    is_essential BOOLEAN,
    is_narcotic BOOLEAN,
    has_atc_substitutes BOOLEAN,
    avg_age FLOAT,
    avg_sales_3m FLOAT,
    avg_stock_3m FLOAT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TRIGGER update_updated_at BEFORE
UPDATE
    ON
    features_layer.drug_features_historical_archive FOR EACH ROW EXECUTE PROCEDURE features_layer.update_updated_at();

-- Индексы для ускорения аналитических запросов
--CREATE INDEX IF NOT EXISTS idx_features_essential 
--ON features_layer.drug_features_historical(is_essential);
--
--CREATE INDEX IF NOT EXISTS idx_archive_smnn_code 
--ON features_layer.drug_features_historical_archive(smnn_code);
--
--CREATE INDEX IF NOT EXISTS idx_archive_created_at 
--ON features_layer.drug_features_historical_archive(created_at);












