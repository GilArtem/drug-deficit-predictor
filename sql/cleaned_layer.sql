-- ============================================================
-- СХЕМА: cleaned_data (Очищенные и агрегированные данные)
-- ============================================================
-- Этот скрипт создает таблицы для хранения очищенных данных.
-- Зависит от: schema.sql (схема cleaned_data должна существовать)


-- 1. Функция для автоматического обновления updated_at
CREATE OR REPLACE FUNCTION cleaned_data.update_updated_at()
 RETURNS trigger
 LANGUAGE plpgsql
AS $function$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$function$;

-- ============================================================
-- ТАБЛИЦА 1: drug_products_cleaned (Очищенные препараты)
-- ============================================================
-- Содержит нормализованные данные после предобработки
CREATE TABLE IF NOT EXISTS cleaned_data.drug_products_cleaned (
	id serial4 NOT NULL,
	id_original VARCHAR,
	name_trade text NULL,
	standard_inn text NULL,
	smnn_code varchar NULL,
	code_atc varchar NULL,
	essential_medicines bool NULL,
	narcotic_psychotropic bool NULL,
	actual bool NULL,
	oksm_code float8 NULL,
	country text NULL,
	name_producer VARCHAR,
	name_producer_normalized VARCHAR,
	date_registration date NULL,
	okei_code int4 NULL,
	klp_code varchar NULL,
	ktru_code varchar NULL,
	standard_form text NULL,
	standard_doze text NULL,
	number_registration varchar NULL,
	atc_level4 VARCHAR,
	atc_clean VARCHAR,
	atc_group VARCHAR,
	atc_class VARCHAR,
	atc_subclass VARCHAR,
	is_combined_atc BOOLEAN,
	code_atc_raw VARCHAR,
	okei_code_str VARCHAR,
	unit_name VARCHAR,
	unit_type VARCHAR, 
	country_group VARCHAR,
	is_russian BOOLEAN,
	reg_year INT,
	reg_month int4 NULL,
	reg_quarter int4 NULL,
	reg_weekday int4 NULL,
	years_since_registration FLOAT,
	created_at timestamp DEFAULT CURRENT_TIMESTAMP NULL,
	updated_at timestamp DEFAULT CURRENT_TIMESTAMP NULL
);

-- Индексы
CREATE INDEX IF NOT EXISTS idx_cleaned_smnn ON cleaned_data.drug_products_cleaned(smnn_code);
CREATE INDEX IF NOT EXISTS idx_cleaned_actual ON cleaned_data.drug_products_cleaned(actual);
CREATE INDEX IF NOT EXISTS idx_cleaned_atc ON cleaned_data.drug_products_cleaned(atc_level4);

CREATE TRIGGER update_updated_at BEFORE
UPDATE
    ON
    cleaned_data.drug_products_cleaned FOR EACH ROW EXECUTE PROCEDURE cleaned_data.update_updated_at();



-- ============================================================
-- ТАБЛИЦА 2: drug_products_agg (Агрегированные по СМНН)
-- ============================================================
-- Содержит агрегированные признаки для генерации синтетики
CREATE TABLE IF NOT EXISTS cleaned_data.drug_products_agg (
    id SERIAL PRIMARY KEY,
    smnn_code VARCHAR UNIQUE NOT NULL,
    standard_inn VARCHAR,
    products_count INT,
    producers_count INT,
    trade_count INT,
    form_count INT,
    doze_count INT,
    reg_num_count INT,
    atc_level4_mode VARCHAR,
    atc_group_mode VARCHAR,
    atc_class_mode VARCHAR,
    has_combined_atc BOOLEAN,
    atc_substitutes_count INT,
    has_atc_substitutes BOOLEAN,
    atc_is_unknown BOOLEAN,
    is_essential BOOLEAN,
    is_narcotic BOOLEAN,
    country_group_mode VARCHAR,
    has_russian_producer BOOLEAN,
    countries_count INT,
    primary_unit_type VARCHAR,
    primary_unit_name VARCHAR,
    avg_age FLOAT,
    min_age FLOAT,
    max_age FLOAT,
    log_products_count FLOAT,
    log_klp_code_count FLOAT,
    log_reg_num_count FLOAT,
    log_trade_count FLOAT,
    log_producers_count FLOAT,
    products_per_producer FLOAT,
    log_products_per_producer FLOAT,
    reg_num_per_producer FLOAT,
    trade_per_producer FLOAT,
    log_atc_substitutes_count FLOAT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 3. Создаем индексы для ускорения
CREATE INDEX IF NOT EXISTS idx_agg_smnn ON cleaned_data.drug_products_agg(smnn_code);
CREATE INDEX IF NOT EXISTS idx_agg_essential ON cleaned_data.drug_products_agg(is_essential);
CREATE INDEX IF NOT EXISTS idx_agg_atc ON cleaned_data.drug_products_agg(atc_level4_mode);


-- Триггер для updated_at
CREATE TRIGGER update_updated_at_agg
BEFORE UPDATE ON cleaned_data.drug_products_agg
FOR EACH ROW
EXECUTE FUNCTION cleaned_data.update_updated_at();