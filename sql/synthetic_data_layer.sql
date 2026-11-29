-- ============================================================
-- СХЕМА: synthetic_data (Синтетика для обучения ML)
-- ============================================================
-- Содержит сгенерированные временные ряды и финальный датасет.

-- 1. Функция для автоматического обновления updated_at
CREATE OR REPLACE FUNCTION synthetic_data.update_updated_at()
 RETURNS trigger
 LANGUAGE plpgsql
AS $function$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$function$;

-- ============================================================
-- ТАБЛИЦА 1: Синтетические продажи (по месяцам)
-- ============================================================
CREATE TABLE synthetic_data.drug_sales_2 (
	id SERIAL PRIMARY KEY,
	smnn_code text NULL,
	"month" date NULL,
	sales_quantity int8 NULL,
	created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TRIGGER trg_sales_updated_at 
BEFORE UPDATE ON synthetic_data.drug_sales_2 
FOR EACH ROW EXECUTE FUNCTION synthetic_data.update_updated_at();

-- ============================================================
-- ТАБЛИЦА 2: Синтетические остатки (по месяцам)
-- ============================================================
CREATE TABLE synthetic_data.drug_stock_2 (
	id SERIAL PRIMARY KEY,
	smnn_code text NULL,
	"month" date NULL,
	stock_quantity int8 NULL,
	created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TRIGGER trg_stock_updated_at 
BEFORE UPDATE ON synthetic_data.drug_stock_2 
FOR EACH ROW EXECUTE FUNCTION synthetic_data.update_updated_at();

-- ============================================================
-- ТАБЛИЦА 3: Финальный ML-датасет (drug_features_2)
-- ============================================================
CREATE TABLE synthetic_data.drug_features_2_old (
	id SERIAL PRIMARY KEY,
	smnn_code text NULL,
	standard_inn text NULL,
	products_count int8 NULL,
	producers_count int8 NULL,
	trade_count int8 NULL,
	form_count int8 NULL,
	doze_count int8 NULL,
	reg_num_count int8 NULL,
	atc_group_mode text NULL,
	has_combined_atc int8 NULL,
	is_essential int8 NULL,
	is_narcotic int8 NULL,
	country_group_mode text NULL,
	has_russian_producer int8 NULL,
	countries_count int8 NULL,
	primary_unit_type text NULL,
	primary_unit_name text NULL,
	avg_age float8 NULL,
	min_age float8 NULL,
	max_age float8 NULL,
	log_products_count float8 NULL,
	log_klp_code_count float8 NULL,
	log_reg_num_count float8 NULL,
	log_trade_count float8 NULL,
	log_producers_count float8 NULL,
	products_per_producer float8 NULL,
	log_products_per_producer float8 NULL,
	reg_num_per_producer float8 NULL,
	trade_per_producer float8 NULL,
	atc_is_unknown int8 NULL,
	atc_substitutes_count int8 NULL,
	has_atc_substitutes int8 NULL,
	log_atc_substitutes_count float8 NULL,
	sales_last_month int8 NULL,
	current_stock int8 NULL,
	sales_trend float8 NULL,
	stock_trend float8 NULL,
	avg_sales_3m float8 NULL,
	avg_stock_3m float8 NULL,
	deficit_risk int8 NULL,
	created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TRIGGER trg_features_updated_at 
BEFORE UPDATE ON synthetic_data.drug_features_2 
FOR EACH ROW EXECUTE FUNCTION synthetic_data.update_updated_at();