-- ============================================================
-- СХЕМА: raw_data (Исходные данные из ЕСКЛП)
-- ============================================================
-- Этот скрипт создает таблицы для хранения "сырых" данных.
-- Данные в этих таблицах не модифицируются (immutable).

-- 1. Функция для автоматического обновления updated_at
CREATE OR REPLACE FUNCTION raw_data.update_updated_at()
 RETURNS trigger
 LANGUAGE plpgsql
AS $function$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$function$;

-- ============================================================
-- ТАБЛИЦА 1: Справочник препаратов 
-- ============================================================
CREATE TABLE raw_data.drug_products (
	id serial4 NOT NULL,
	id_original int4 NULL,
	klp_code varchar NULL,
	smnn_code varchar NULL,
	ktru_code varchar NULL,
	name_trade text NULL,
	standard_inn text NULL,
	standard_form text NULL,
	standard_doze text NULL,
	name_producer text NULL,
	oksm_code float8 NULL,
	country varchar NULL,
	number_registration varchar NULL,
	date_registration date NULL,
	okei_code int4 NULL,
	okpd_2_code varchar NULL,
	essential_medicines bool NULL,
	narcotic_psychotropic bool NULL,
	code_atc varchar NULL,
	name_atc text NULL,
	tn text NULL,
	actual bool NULL,
	file_name varchar NULL,
	created_at timestamp DEFAULT CURRENT_TIMESTAMP NULL,
	updated_at timestamp DEFAULT CURRENT_TIMESTAMP NULL,
	CONSTRAINT drug_products_pkey PRIMARY KEY (id)
);

CREATE TRIGGER trg_drug_products_updated_at 
BEFORE UPDATE ON raw_data.drug_products 
FOR EACH ROW EXECUTE FUNCTION raw_data.update_updated_at();

-- ============================================================
-- ТАБЛИЦА 2: Справочник МНН
-- ============================================================
CREATE TABLE raw_data.mnn_reference (
	id serial4 NOT NULL,
	smnn_code varchar NULL,
	standard_inn text NULL,
	ktru_code varchar NULL,
	okpd_2_code varchar NULL,
	narcotic_psychotropic bool NULL,
	essential_medicines bool NULL,
	code_atc varchar NULL,
	okei_code int4 NULL,
	name_atc text NULL,
	standard_doze text NULL,
	tn text NULL,
	name_unit text NULL,
	standard_form text NULL,
	actual bool NULL,
	file_name varchar NULL,
	created_at timestamp DEFAULT CURRENT_TIMESTAMP NULL,
	updated_at timestamp DEFAULT CURRENT_TIMESTAMP NULL,
	CONSTRAINT mnn_reference_pkey PRIMARY KEY (id)
);

CREATE TRIGGER trg_mnn_reference_updated_at 
BEFORE UPDATE ON raw_data.mnn_reference 
FOR EACH ROW EXECUTE FUNCTION raw_data.update_updated_at();

-- ============================================================
-- ТАБЛИЦА 3: Единицы измерения
-- ============================================================
CREATE TABLE raw_data.unit_reference (
	id serial4 NOT NULL,
	okei_code int4 NULL,
	id_original int4 NULL,
	name_unit text NULL,
	file_name varchar NULL,
	created_at timestamp DEFAULT CURRENT_TIMESTAMP NULL,
	updated_at timestamp DEFAULT CURRENT_TIMESTAMP NULL,
	CONSTRAINT unit_reference_pkey PRIMARY KEY (id)
);

CREATE TRIGGER trg_unit_reference_updated_at 
BEFORE UPDATE ON raw_data.unit_reference 
FOR EACH ROW EXECUTE FUNCTION raw_data.update_updated_at();

-- ============================================================
-- ТАБЛИЦА 4: Группы взаимозаменяемости
-- ============================================================
CREATE TABLE raw_data.interchange_groups (
	id serial4 NOT NULL,
	code_original int4 NULL,
	parent_code float8 NULL,
	"level" int4 NULL,
	"name" text NULL,
	okei_code float8 NULL,
	unit_name text NULL,
	file_name varchar NULL,
	created_at timestamp DEFAULT CURRENT_TIMESTAMP NULL,
	updated_at timestamp DEFAULT CURRENT_TIMESTAMP NULL,
	CONSTRAINT interchange_groups_pkey PRIMARY KEY (id)
);

CREATE TRIGGER trg_interchange_groups_updated_at 
BEFORE UPDATE ON raw_data.interchange_groups 
FOR EACH ROW EXECUTE FUNCTION raw_data.update_updated_at();

-- ============================================================
-- ТАБЛИЦА 5: Члены групп взаимозаменяемости
-- ============================================================
CREATE TABLE raw_data.interchange_members (
	id serial4 NOT NULL,
	id_original int4 NULL,
	smnn_code varchar NULL,
	koeff float8 NULL,
	group_code int4 NULL,
	file_name varchar NULL,
	created_at timestamp DEFAULT CURRENT_TIMESTAMP NULL,
	updated_at timestamp DEFAULT CURRENT_TIMESTAMP NULL,
	CONSTRAINT interchange_members_pkey PRIMARY KEY (id)
);

CREATE TRIGGER trg_interchange_members_updated_at 
BEFORE UPDATE ON raw_data.interchange_members 
FOR EACH ROW EXECUTE FUNCTION raw_data.update_updated_at();