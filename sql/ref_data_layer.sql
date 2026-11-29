-- ============================================================
-- СХЕМА: ref_data (Справочники для нормализации)
-- ============================================================
-- Содержит правила маппинга "грязных" значений в канонические.

-- 1. Функция для автоматического обновления updated_at
CREATE OR REPLACE FUNCTION ref_data.update_updated_at()
 RETURNS trigger
 LANGUAGE plpgsql
AS $function$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$function$;

-- ============================================================
-- ТАБЛИЦА 1: Канонические наименования производителей
-- ============================================================
CREATE TABLE ref_data.producer_canon (
	id serial4 NOT NULL,
	etalon_name varchar NOT NULL,
	origin_name varchar NOT NULL,
	producer_type varchar(50) NULL,
	country_group varchar(50) NULL,
	country_code varchar(15) NULL,
	is_active bool DEFAULT true NOT NULL,
	created_at timestamp DEFAULT CURRENT_TIMESTAMP NULL,
	updated_at timestamp DEFAULT CURRENT_TIMESTAMP NULL,
	CONSTRAINT producer_canon_pkey PRIMARY KEY (id),
	CONSTRAINT uq_producer_canon_origin UNIQUE (origin_name)
);

CREATE TRIGGER trg_producer_canon_updated_at 
BEFORE UPDATE ON ref_data.producer_canon 
FOR EACH ROW EXECUTE FUNCTION ref_data.update_updated_at();

-- ============================================================
-- ТАБЛИЦА 2: Канонические единицы измерения
-- ============================================================
CREATE TABLE ref_data.unit_canon (
	id int4 DEFAULT nextval('ref_data.unit_canon_unit_id_seq'::regclass) NOT NULL,
	okei_code varchar(10) NOT NULL,
	etalon_name varchar(200) NOT NULL,
	unit_type varchar(50) NOT NULL,
	description text NULL,
	created_at timestamp DEFAULT CURRENT_TIMESTAMP NULL,
	updated_at timestamp DEFAULT CURRENT_TIMESTAMP NULL,
	CONSTRAINT unit_canon_okei_code_key UNIQUE (okei_code),
	CONSTRAINT unit_canon_pkey PRIMARY KEY (id)
);

CREATE TRIGGER trg_unit_canon_updated_at 
BEFORE UPDATE ON ref_data.unit_canon 
FOR EACH ROW EXECUTE FUNCTION ref_data.update_updated_at();

-- ============================================================
-- ТАБЛИЦА 3: Группировка стран
-- ============================================================
CREATE TABLE ref_data.country_groups (
	id serial4 NOT NULL,
	country_name varchar(200) NOT NULL,
	country_group varchar(50) NOT NULL,
	is_russian bool DEFAULT false NOT NULL,
	created_at timestamp DEFAULT CURRENT_TIMESTAMP NULL,
	updated_at timestamp DEFAULT CURRENT_TIMESTAMP NULL,
	CONSTRAINT country_groups_country_name_key UNIQUE (country_name),
	CONSTRAINT country_groups_pkey PRIMARY KEY (id)
);

CREATE TRIGGER trg_country_groups_updated_at 
BEFORE UPDATE ON ref_data.country_groups 
FOR EACH ROW EXECUTE FUNCTION ref_data.update_updated_at();