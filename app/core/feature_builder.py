"""
- app/core/feature_builder.py

Расчёт 75 признаков для модели Random Forest v1 на лету (с использованием Feature Store).

Вход:  smnn_code
Выход: DataFrame 1×75 с признаками в порядке  metadata_v1.json['features']
       минус PROXIES (current_stock_days, stock_to_sales_ratio)

Эталон: synthetic_data.drug_features_2

ВАЖНО:
- Читаем из cleaned_data.drug_products_cleaned.
- Тяжелые агрегации (products_count, producers_count, avg_age) берем из features_layer (Feature Store).
- Динамика берется из synthetic_data.drug_sales_2 и synthetic_data.drug_stock_2.
"""

from __future__ import annotations
import json
import logging
from typing import Optional
import joblib
import numpy as np
import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine
from app.core.redis_client import get_features as get_features_from_cache, set_features as set_features_to_cache, invalidate_features, flush_all

logger = logging.getLogger(__name__)

# ============================================================
# КОНСТАНТЫ
# ============================================================

#  список признаков, которые детерминированно определяют target
PROXIES = ['current_stock_days', 'stock_to_sales_ratio'] 

# 4 категориальные колонки, которые нужно закодировать через OneHotEncoder
OHE_COLS = [
    'atc_group_mode',
    'country_group_mode',
    'primary_unit_type',
    'primary_unit_name',
]

# защита от ошибки.  Если metadata_v2.json изменится и даст не 75, а 76 фич — программа упадёт с понятной ошибкой, а не выдаст молча мусор.
EXPECTED_N_FEATURES_HONEST = 75


# ============================================================
# ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ 
# ============================================================
def safe_mode(series: pd.Series):
    """Безопасная мода: если все NaN — возвращает None."""
    s = series.dropna()
    if len(s) == 0:
        return None
    mode_vals = s.mode()
    return mode_vals.iloc[0] if len(mode_vals) > 0 else None


# ============================================================
# КЛАСС
# ============================================================

class FeatureBuilder:
    def __init__(self, db_engine: Engine, ohe_path: str, metadata_path: str):

        self.engine = db_engine

        # --- OneHotEncoder ---
        # Загружаем обученный OHE. Он «помнит» категории, виденные при обучении RF v1.
        self.ohe = joblib.load(ohe_path)
        logger.info(f"OneHotEncoder загружен. Категорий: {[len(c) for c in self.ohe.categories_]}")

        # --- metadata ---
        with open(metadata_path, 'r', encoding='utf-8') as f:
            self.metadata = json.load(f)

        full_features = self.metadata['features']
        # вычитаем 2 прокси → получаем 75 фич honest.
        self.honest_features = [f for f in full_features if f not in PROXIES]

        # защита. Если получилось не 75 — падаем с ошибкой.
        assert len(self.honest_features) == EXPECTED_N_FEATURES_HONEST, \
            f"Ожидалось {EXPECTED_N_FEATURES_HONEST} фич, получено {len(self.honest_features)}"

        # --- Кеш ATC-групп (оптимизированный запрос к cleaned_data) ---
        self.atc_level4_counts = self._load_atc_level4_counts()

        # --- Справочники (для fallback, если в cleaned_data вдруг пропуск) ---
        self.country_groups = self._load_country_groups()
        self.unit_canon = self._load_unit_canon()

        # --- Медианы динамики (fallback для новых СМНН) ---
        self.dynamic_medians = self._load_dynamic_medians()

    # ========================================================
    # ПУБЛИЧНЫЙ МЕТОД
    # ========================================================

    # def build_features(self, smnn_code: str) -> Optional[pd.DataFrame]:
    #     # 1. Загружаем предрасчитанные признаки и сырые очищенные строки
    #     df_cleaned, precalculated = self._load_static(smnn_code)
    #     if df_cleaned.empty:
    #         return None

    #     # 2. Считаем статические признаки (используя precalculated где возможно)
    #     static_features = self._compute_static_features(df_cleaned, precalculated)

    #     # 3. Загружаем и считаем динамику
    #     df_sales, df_stock = self._load_dynamic(smnn_code)
    #     dynamic_available = (not df_sales.empty) and (not df_stock.empty)

    #     if dynamic_available:
    #         dynamic_features = self._compute_dynamic_features(df_sales, df_stock)
    #     else:
    #         dynamic_features = self.dynamic_medians.copy()

    #     # 4. Сборка и OneHot Encoding
    #     all_features = {**static_features, **dynamic_features}
    #     result = self._apply_onehot(all_features)
    #     result.attrs['dynamic_available'] = dynamic_available
    #     return result

    def build_features(self, smnn_code: str) -> Optional[pd.DataFrame]:
        """ 
        Построить признаки для СМНН с использованием кэша Redis.
        Логика:
        1. Проверяем Redis кэш
        2. Если есть - возвращаем 
        3. Если нет - считаем из БД
        4. Сохраняем в Redis для будущих запросов
        """
        # 1. Проверяем кэш
        cached_features = get_features_from_cache(smnn_code)
        if cached_features is not None:
            logger.info(f"✅ Признаки получены из кэша: {smnn_code}")
            result = pd.DataFrame([cached_features])
            result.attrs['dynamic_available'] = True  # Предполагаем, что в кэше есть динамика
            return result

        # 2. Кэш промах — считаем из БД
        logger.info(f"📊 Признаки не найдены в кэше, считаем из БД: {smnn_code}")

        # 1. Загружаем предрасчитанные признаки и сырые очищенные строки
        df_cleaned, precalculated = self._load_static(smnn_code)
        if df_cleaned.empty:
            return None

        # 2. Считаем статические признаки (используя precalculated где возможно)
        static_features = self._compute_static_features(df_cleaned, precalculated)

        # 3. Загружаем и считаем динамику
        df_sales, df_stock = self._load_dynamic(smnn_code)
        dynamic_available = (not df_sales.empty) and (not df_stock.empty)

        if dynamic_available:
            dynamic_features = self._compute_dynamic_features(df_sales, df_stock)
        else:
            dynamic_features = self.dynamic_medians.copy()

        # 4. Сборка и OneHot Encoding
        all_features = {**static_features, **dynamic_features}
        result = self._apply_onehot(all_features)
        result.attrs['dynamic_available'] = dynamic_available

        # 5. Сохраняем в кэш
        if dynamic_available:
            set_features_to_cache(smnn_code, all_features)
            logger.info(f"💾 Признаки сохранены в кэш: {smnn_code}")
            
        return result


    # ========================================================
    # ЗАГРУЗКА СТАТИКИ
    # ========================================================

    # def _load_static(self, smnn_code: str) -> tuple[pd.DataFrame, Optional[dict]]:
    #     """
    #     1. Быстрый запрос к Feature Store за тяжелыми агрегациями.
    #     2. Запрос к cleaned_data за оставшимися строками для расчета мод.
    #     """
    #     # 1. Молниеносный запрос к Feature Store (1 строка, 1 индекс)
    #     query_fs = text("""
    #         SELECT 
    #             products_count, 
    #             producers_count, 
    #             countries_count, 
    #             is_essential, 
    #             is_narcotic, 
    #             has_atc_substitutes, 
    #             avg_age
    #         FROM features_layer.drug_features_historical
    #         WHERE smnn_code = :smnn_code
    #     """)
        
    #     with self.engine.connect() as conn:
    #         fs_row = conn.execute(query_fs, {'smnn_code': smnn_code}).mappings().first()
            
    #     precalculated_features = dict(fs_row) if fs_row else None

    #     # 2. Cleaned Data (уже нормализовано! 1-10 строк на СМНН)
    #     query_cleaned = text("""
    #         SELECT
    #             name_trade, 
    #             standard_form, 
    #             standard_doze, 
    #             number_registration,
    #             name_producer_normalized, 
    #             country_group, 
    #             is_russian,
    #             atc_level4, 
    #             unit_type, 
    #             unit_name, 
    #             date_registration
    #         FROM cleaned_data.drug_products_cleaned
    #         WHERE smnn_code = :smnn_code
    #           AND actual = TRUE
    #     """)
    #     with self.engine.connect() as conn:
    #         df = pd.read_sql(query_cleaned, conn, params={'smnn_code': smnn_code})
            
    #     return df, precalculated_features

    def _load_static(self, smnn_code: str) -> tuple[pd.DataFrame, Optional[dict]]:
        """
        1. Быстрый запрос к Feature Store за тяжелыми агрегациями.
        2. Запрос к cleaned_data за оставшимися строками для расчета мод.
        """
        # 1. Молниеносный запрос к Feature Store (1 строка, 1 индекс)
        query_fs = text("""
            SELECT 
                products_count, 
                producers_count, 
                countries_count, 
                is_essential, 
                is_narcotic, 
                has_atc_substitutes, 
                avg_age
            FROM features_layer.drug_features_historical
            WHERE smnn_code = :smnn_code
        """)
        
        precalculated_features = None
        try:
            with self.engine.connect() as conn:
                fs_row = conn.execute(query_fs, {'smnn_code': smnn_code}).mappings().first()
                precalculated_features = dict(fs_row) if fs_row else None
        except Exception as e:
            logger.warning(f"Feature Store недоступен, используем fallback: {e}")
            precalculated_features = None

        # 2. Cleaned Data (уже нормализовано! 1-10 строк на СМНН)
        query_cleaned = text("""
            SELECT
                name_trade, 
                standard_form, 
                standard_doze, 
                number_registration,
                name_producer_normalized, 
                country_group, 
                is_russian,
                atc_level4, 
                unit_type, 
                unit_name, 
                date_registration
            FROM cleaned_data.drug_products_cleaned
            WHERE smnn_code = :smnn_code
              AND actual = TRUE
        """)
        with self.engine.connect() as conn:
            df = pd.read_sql(query_cleaned, conn, params={'smnn_code': smnn_code})
            
        return df, precalculated_features

    def _load_dynamic(self, smnn_code: str):
        """Последние 3 месяца продаж и остатков."""
        q_sales = text("""
            SELECT 
                month, 
                sales_quantity 
            FROM synthetic_data.drug_sales_2
            WHERE smnn_code = :smnn_code 
            ORDER BY month DESC LIMIT 3
        """)
        q_stock = text("""
            SELECT 
                month, 
                stock_quantity 
            FROM synthetic_data.drug_stock_2
            WHERE smnn_code = :smnn_code 
            ORDER BY month DESC LIMIT 3
        """)
        with self.engine.connect() as conn:
            df_sales = pd.read_sql(q_sales, conn, params={'smnn_code': smnn_code})
            df_stock = pd.read_sql(q_stock, conn, params={'smnn_code': smnn_code})
        
        df_sales = df_sales.sort_values('month').reset_index(drop=True)
        df_stock = df_stock.sort_values('month').reset_index(drop=True)
        return df_sales, df_stock

    # ========================================================
    # РАСЧЁТ СТАТИЧЕСКИХ ПРИЗНАКОВ
    # ========================================================
    def _compute_static_features(self, df: pd.DataFrame, precalculated: Optional[dict] = None) -> dict:
        """Расчёт статических признаков. Использует precalculated из Feature Store, если доступен."""
        n = len(df)

        # --- Счётчики: берем из Feature Store или считаем fallback-ом ---
        if precalculated:
            products_count = int(precalculated['products_count'])
            producers_count = int(precalculated['producers_count'])
            countries_count = int(precalculated['countries_count'])
            is_essential = int(precalculated['is_essential'])
            is_narcotic = int(precalculated['is_narcotic'])
            avg_age = float(precalculated['avg_age'])
        else:
            # Fallback (если данных в FS нет)
            products_count = n
            producers_count = df['name_producer_normalized'].nunique()
            countries_count = df['country_group'].nunique()
            is_essential = int(df['is_essential'].astype(bool).any()) if 'is_essential' in df.columns else 0
            is_narcotic = int(df['is_narcotic'].astype(bool).any()) if 'is_narcotic' in df.columns else 0
            dates = pd.to_datetime(df['date_registration'], errors='coerce')
            avg_age = float((pd.Timestamp.today() - dates).dt.days.dropna().mean() / 365.25) if dates.notna().any() else 0.0

        # --- Остальные лёгкие счётчики ---
        trade_count = int(df['name_trade'].nunique())
        form_count = int(df['standard_form'].nunique())
        doze_count = int(df['standard_doze'].nunique()) 
        reg_num_count = int(df['number_registration'].nunique())

        # --- Категориальные моды (читаем напрямую из нормализованных колонок!) ---
        atc_level4_mode = safe_mode(df['atc_level4']) or 'Unkno'
        atc_group_mode = safe_mode(df['atc_level4'].str[:1]) or 'U'
        
        country_group_mode = safe_mode(df['country_group']) or 'Other'
        
        okei_mode = safe_mode(df['unit_type']) # fallback на unit_type, если unit_name нет
        primary_unit_type = safe_mode(df['unit_type']) or 'count'
        primary_unit_name = safe_mode(df['unit_name']) or 'шт.'

        # --- Флаги ---
        has_combined_atc = int(df['atc_level4'].str.contains(';', na=False).any())
        has_atc_substitutes = int(precalculated['has_atc_substitutes']) if precalculated else int(atc_level4_mode != 'Unkno')
        has_russian_producer = int(df['is_russian'].astype(bool).any()) if 'is_russian' in df.columns else 0

        # --- Даты (min/max age) ---
        dates = pd.to_datetime(df['date_registration'], errors='coerce')
        if dates.notna().any():
            ages = (pd.Timestamp.today() - dates).dt.days / 365.25
            ages = ages.dropna()
            min_age = float(ages.min()) if len(ages) else 0.0
            max_age = float(ages.max()) if len(ages) else 0.0
        else:
            min_age = max_age = 0.0

        # --- Производные признаки ---
        log_products_count = float(np.log1p(products_count))
        log_reg_num_count = float(np.log1p(reg_num_count))
        log_trade_count = float(np.log1p(trade_count))
        log_producers_count = float(np.log1p(producers_count))

        products_per_producer = products_count / max(producers_count, 1)
        log_products_per_producer = float(np.log1p(products_per_producer))
        reg_num_per_producer = reg_num_count / max(producers_count, 1)
        trade_per_producer = trade_count / max(producers_count, 1)

        # --- ATC-признаки ---
        atc_is_unknown = int(atc_level4_mode == 'Unkno')
        total_in_group = self.atc_level4_counts.get(atc_level4_mode, 0)
        atc_substitutes_count = max(total_in_group - 1, 0) if not atc_is_unknown else 0
        log_atc_substitutes_count = float(np.log1p(atc_substitutes_count))
        log_klp_code_count = log_products_count # klp_code_count = products_count по логике агрегации

        return {
            'products_count': products_count,
            'producers_count': producers_count,
            'trade_count': trade_count,
            'form_count': form_count,
            'doze_count': doze_count,
            'reg_num_count': reg_num_count,
            'countries_count': countries_count,
            'has_combined_atc': has_combined_atc,
            'is_essential': is_essential,
            'is_narcotic': is_narcotic,
            'has_russian_producer': has_russian_producer,
            'atc_group_mode': atc_group_mode,
            'country_group_mode': country_group_mode,
            'primary_unit_type': primary_unit_type,
            'primary_unit_name': primary_unit_name,
            'avg_age': avg_age,
            'min_age': min_age,
            'max_age': max_age,
            'log_products_count': log_products_count,
            'log_klp_code_count': log_klp_code_count,
            'log_reg_num_count': log_reg_num_count,   
            'log_trade_count': log_trade_count,
            'log_producers_count': log_producers_count,
            'products_per_producer': products_per_producer,
            'log_products_per_producer': log_products_per_producer,
            'reg_num_per_producer': reg_num_per_producer,
            'trade_per_producer': trade_per_producer,
            'atc_is_unknown': atc_is_unknown,
            'atc_substitutes_count': atc_substitutes_count,
            'has_atc_substitutes': has_atc_substitutes,
            'log_atc_substitutes_count': log_atc_substitutes_count,
        }

    def _compute_dynamic_features(self, df_sales, df_stock) -> dict:
        sales = df_sales['sales_quantity'].values.astype(float)
        stock = df_stock['stock_quantity'].values.astype(float)

        sales_last_month = int(sales[-1])
        avg_sales_3m = float(sales.mean())
        sales_trend = float(sales[-1] / sales[-2]) if len(sales) >= 2 and sales[-2] > 0 else 1.0

        current_stock = int(stock[-1])
        avg_stock_3m = float(stock.mean())
        stock_trend = float(stock[-1] / stock[-2]) if len(stock) >= 2 and stock[-2] > 0 else 1.0

        return {
            'sales_last_month': sales_last_month,
            'current_stock': current_stock,
            'sales_trend': sales_trend,
            'stock_trend': stock_trend,
            'avg_sales_3m': avg_sales_3m,
            'avg_stock_3m': avg_stock_3m,
        }


    # ========================================================
    # ONEHOT + ПОРЯДОК
    # ========================================================
    def _apply_onehot(self, features: dict) -> pd.DataFrame:
        numeric = {k: v for k, v in features.items() if k not in OHE_COLS}
        categ = {k: v for k, v in features.items() if k in OHE_COLS}

        df_cat = pd.DataFrame([categ], columns=OHE_COLS)
        ohe_arr = self.ohe.transform(df_cat)
        ohe_names = self.ohe.get_feature_names_out(OHE_COLS)
        ohe_dict = dict(zip(ohe_names, ohe_arr[0].astype(int)))

        all_features = {**numeric, **ohe_dict}
        df_result = pd.DataFrame([all_features])

        # Гарантируем наличие всех 75 колонок в правильном порядке
        for col in self.honest_features:
            if col not in df_result.columns:
                df_result[col] = 0

        return df_result[self.honest_features]

    # ========================================================
    # КЕШИ И СПРАВОЧНИКИ
    # ========================================================
    def _load_atc_level4_counts(self) -> dict:
        """Кеш: сколько уникальных СМНН имеют каждый ATC-level4."""
        query = text("""
            SELECT 
                atc_level4_mode, 
                COUNT(*) as cnt
            FROM cleaned_data.drug_products_agg
            WHERE atc_level4_mode IS NOT NULL AND atc_level4_mode != 'Unkno'
            GROUP BY atc_level4_mode
        """)
        with self.engine.connect() as conn:
            df = pd.read_sql(query, conn)
        return dict(zip(df['atc_level4_mode'], df['cnt']))

    def _load_country_groups(self) -> dict:
        query = text("SELECT country_name, country_group FROM ref_data.country_groups")
        try:
            with self.engine.connect() as conn:
                df = pd.read_sql(query, conn)
            return dict(zip(df['country_name'], df['country_group']))
        except Exception as e:
            logger.warning(f"country_groups не загружен: {e}")
            return {}

    def _load_unit_canon(self) -> dict:
        query = text("""
            SELECT
                okei_code, 
                unit_type, 
                etalon_name
            FROM ref_data.unit_canon
        """)
        try:
            with self.engine.connect() as conn:
                df = pd.read_sql(query, conn)
            return {
                int(row['okei_code']): (row['unit_type'], row['etalon_name'])
                for _, row in df.iterrows()
            }
        except Exception as e:
            logger.warning(f"unit_canon не загружен: {e}")
            return {}

    # def _load_dynamic_medians(self) -> dict:
    #     query = text("""
    #         WITH last_3m AS (
    #             SELECT sales_quantity, stock_quantity
    #             FROM synthetic_data.drug_sales_2
    #             JOIN synthetic_data.drug_stock_2 USING (smnn_code, month)
    #             ORDER BY month DESC LIMIT 3
    #         )
    #         SELECT
    #             PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY sales_quantity) AS m1,
    #             PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY sales_quantity) AS m2,
    #             PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY stock_quantity) AS m3,
    #             PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY stock_quantity) AS m4
    #         FROM last_3m
    #     """)
    #     with self.engine.connect() as conn:
    #         row = conn.execute(query).fetchone()
    #     return {
    #         'sales_last_month': int(row[0] or 0),
    #         'avg_sales_3m': float(row[1] or 0),
    #         'current_stock': int(row[2] or 0),
    #         'avg_stock_3m': float(row[3] or 0),
    #         'sales_trend': 1.0,
    #         'stock_trend': 1.0,
    #     }

    def _load_dynamic_medians(self) -> dict:
        query = text("""
            WITH last_3m AS (
                SELECT sales_quantity, stock_quantity
                FROM synthetic_data.drug_sales_2
                JOIN synthetic_data.drug_stock_2 USING (smnn_code, month)
                ORDER BY month DESC LIMIT 3
            )
            SELECT
                PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY sales_quantity) AS m1,
                PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY sales_quantity) AS m2,
                PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY stock_quantity) AS m3,
                PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY stock_quantity) AS m4
            FROM last_3m
        """)
        try:
            with self.engine.connect() as conn:
                row = conn.execute(query).fetchone()
            return {
                'sales_last_month': int(row[0] or 0),
                'avg_sales_3m': float(row[1] or 0),
                'current_stock': int(row[2] or 0),
                'avg_stock_3m': float(row[3] or 0),
                'sales_trend': 1.0,
                'stock_trend': 1.0,
            }
        except Exception as e:
            logger.warning(f"Не удалось загрузить медианы динамики: {e}")
            return {
                'sales_last_month': 0,
                'avg_sales_3m': 0.0,
                'current_stock': 0,
                'avg_stock_3m': 0.0,
                'sales_trend': 1.0,
                'stock_trend': 1.0,
            }

    def invalidate_cache(self, smnn_code: str) -> bool:
        """Принудительно удалить признаки из кэша."""
        return invalidate_features(smnn_code)

    def flush_cache(self) -> bool:
        """Очистить весь кэш (использовать с осторожностью!)."""
        return flush_all()



# ============================================================
# СИНГЛТОН
# ============================================================
_builder_instance: Optional[FeatureBuilder] = None

def init_feature_builder(db_engine, ohe_path='models/onehot_encoder_v1.pkl', metadata_path='models/metadata_v1.json'):
    global _builder_instance
    _builder_instance = FeatureBuilder(db_engine, ohe_path, metadata_path)

def build_features(smnn_code: str) -> Optional[pd.DataFrame]:
    if _builder_instance is None:
        raise RuntimeError("FeatureBuilder не инициализирован. Вызовите init_feature_builder() при старте.")
    return _builder_instance.build_features(smnn_code)

def get_builder() -> FeatureBuilder:
    if _builder_instance is None:
        raise RuntimeError("FeatureBuilder не инициализирован")
    return _builder_instance