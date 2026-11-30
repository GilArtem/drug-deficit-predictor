"""
src/load_raw_data.py
Скрипт пакетной загрузки исходных данных из CSV в схему raw_data PostgreSQL.

Назначение:
    Загружает 5 справочных таблиц из реестра ЕСКЛП в базу данных.
    Данные загружаются в схему raw_data.

Источники:
    1. data/raw/drug_products.csv - Лекарственные препараты (товарные позиции)
    2. data/raw/mnn_reference.csv - Справочник МНН
    3. data/raw/unit_reference.csv - Единицы измерения
    4. data/raw/interchange_groups.csv - Группы взаимозаменяемости
    5. data/raw/interchange_members.csv - Члены групп взаимозаменяемости

Особенности:
    - Автоматическое преобразование типов данных
    - Обработка пропусков
    - Добавление технических полей (created_at, updated_at)
    - Поддержка замены существующих данных

Запуск:
    python -m src.load_raw_data
"""
import os
import logging
import time
from datetime import datetime
from pathlib import Path
import pandas as pd
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

# ============================================================
# НАСТРОЙКИ И ПУТИ
# ============================================================
# Определяем корень проекта динамически
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_RAW_DIR = PROJECT_ROOT / "data" / "raw"
ENV_FILE = PROJECT_ROOT / ".env"

# Загружаем переменные окружения
load_dotenv(ENV_FILE)

DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_HOST = os.getenv("DB_HOST")
DB_PORT = os.getenv("DB_PORT")
DB_NAME = os.getenv("DB_NAME")

SCHEMA = "raw_data"
BATCH_SIZE = 5000

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(PROJECT_ROOT / "upload_initial_data.log", encoding="utf-8"),
        logging.StreamHandler()
    ]
)

DATABASE_URL = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
engine = create_engine(DATABASE_URL)

# Конфигурация файлов 
FILES_CONFIG = {
    'drug_products.csv': {
        'table': 'drug_products',
        'id_col': 'ID',
        'rename_id': 'id_original'
    },
    'mnn_reference.csv': {
      'table': 'mnn_reference', 
      'id_col': None, 
      'rename_id': None
    },
    'unit_reference.csv': {
      'table': 'unit_reference', 
      'id_col': 'ID', 
      'rename_id': 'id_original'
    },
    'interchange_groups.csv': {
        'table': 'interchange_groups',
        'id_col': 'CODE',
        'rename_id': 'code_original'
    },
    'interchange_members.csv': {
        'table': 'interchange_members',
        'id_col': 'id',
        'rename_id': 'id_original'
    }
}

# ============================================================
# ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ
# ============================================================

def convert_boolean(value):
    """Преобразование "Да"/"Нет" в булевы значения"""
    if pd.isna(value) or value in ('', '~', 'Нет кода КТРУ'):
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        val = value.strip().lower()
        if val in ('да', 'true', '1'): return True
        if val in ('нет', 'false', '0'): return False
    return None

def convert_date(value):
    """Преобразование строк в даты"""
    if pd.isna(value) or value in ('', '~', 'Нет кода КТРУ'):
        return None
    if isinstance(value, str):
        for fmt in ('%d.%m.%Y', '%Y-%m-%d', '%d.%m.%y'):
            try:
                return datetime.strptime(value.strip(), fmt).date()
            except ValueError:
                continue
    return value

def get_table_columns(schema, table_name):
    """Получение списка колонок таблицы"""
    query = f"""
        SELECT 
            column_name 
        FROM information_schema.columns 
        WHERE table_schema = '{schema}' 
        AND table_name = '{table_name}'
        ORDER BY ordinal_position;
    """
    with engine.connect() as conn:
        return [row[0] for row in conn.execute(text(query))]

def clear_table(schema, table_name):
    """Очистка таблицы перед загрузкой"""
    query = f"TRUNCATE TABLE {schema}.{table_name} RESTART IDENTITY CASCADE;"
    with engine.begin() as conn: # begin() обеспечивает commit или rollback
        conn.execute(text(query))
    logging.info(f"Таблица {schema}.{table_name} очищена")

def load_batch(schema, table_name, df_batch, cols):
    """Загрузка одного пакета данных"""
    placeholders = ', '.join([f':{col}' for col in cols])
    query = f"INSERT INTO {schema}.{table_name} ({', '.join(cols)}) VALUES ({placeholders})"
    records = df_batch[cols].to_dict('records')
    with engine.begin() as conn:
        conn.execute(text(query), records)

# ============================================================
# ОСНОВНАЯ ЛОГИКА ЗАГРУЗКИ
# ============================================================

def upload_initial_data():
    """Загрузка всех исходных данных с пакетной обработкой"""
    logging.info("="*60)
    logging.info("НАЧАЛО ЗАГРУЗКИ ИСХОДНЫХ ДАННЫХ (ПАКЕТНАЯ)")
    logging.info("="*60)
    
    total_loaded = 0
    results = []
    
    for file_name, config in FILES_CONFIG.items():
        table_name = config['table']
        file_path = DATA_RAW_DIR / file_name
        
        logging.info(f"\n--- Обработка: {file_name} → {table_name} ---")
        
        if not file_path.exists():
            logging.error(f"Файл не найден: {file_path}")
            results.append({'table': table_name, 'status': 'error', 'error': 'File not found'})
            continue
        
        try:
            # 1. Чтение CSV (автоопределение разделителя)
            with open(file_path, 'r', encoding='utf-8') as f:
                first_line = f.readline()
                sep = ';' if ';' in first_line else ','
            
            df = pd.read_csv(file_path, sep=sep, dtype=str, keep_default_na=False)
            logging.info(f"Прочитано: {len(df):,} строк, {len(df.columns)} колонок")
            
            if df.empty:
                continue
            
            # 2. Переименование ID и приведение к нижнему регистру
            if config['id_col'] and config['rename_id'] and config['id_col'] in df.columns:
                df = df.rename(columns={config['id_col']: config['rename_id']})
            df.columns = [col.lower() for col in df.columns]
            
            # 3. Преобразование типов
            for col in ['essential_medicines', 'narcotic_psychotropic', 'actual']:
                if col in df.columns:
                    df[col] = df[col].apply(convert_boolean)
            
            if 'date_registration' in df.columns:
                df['date_registration'] = df['date_registration'].apply(convert_date)
                
            for col in ['okei_code', 'oksm_code', 'number_packages']:
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors='coerce')
            
            # 4. Очистка мусора и добавление мета-поля
            df = df.replace(['', '~', 'Нет кода КТРУ'], None)
            df['file_name'] = file_name
            
            # 5. Подготовка к загрузке
            clear_table(SCHEMA, table_name)
            table_cols = get_table_columns(SCHEMA, table_name)
            cols_to_load = [c for c in df.columns if c in table_cols and c not in ['created_at', 'updated_at']]
            
            df_to_load = df[cols_to_load].copy()
            now = datetime.now()
            df_to_load['created_at'] = now
            df_to_load['updated_at'] = now
            load_cols = cols_to_load + ['created_at', 'updated_at']
            
            # 6. Пакетная загрузка
            loaded = 0
            for i in range(0, len(df_to_load), BATCH_SIZE):
                batch_df = df_to_load.iloc[i:i+BATCH_SIZE]
                load_batch(SCHEMA, table_name, batch_df, load_cols)
                loaded += len(batch_df)
            
            logging.info(f"✅ Успешно загружено {loaded:,} записей в {table_name}")
            total_loaded += loaded
            results.append({'table': table_name, 'status': 'success', 'records': loaded})
            
        except Exception as e:
            logging.error(f"Ошибка при загрузке {file_name}: {e}")
            results.append({'table': table_name, 'status': 'error', 'error': str(e)})
            
    # Итоговый отчет
    logging.info("="*60)
    logging.info(f"ИТОГ: Успешно: {sum(1 for r in results if r['status']=='success')}, "
                 f"Ошибок: {sum(1 for r in results if r['status']=='error')}, "
                 f"Всего записей: {total_loaded:,}")
    logging.info("="*60)

if __name__ == "__main__":
    upload_initial_data()