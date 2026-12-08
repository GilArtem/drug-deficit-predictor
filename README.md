# 💊 Прогноз дефицита лекарственных средств

**Drug Deficit Predictor** — Веб-сервис для прогнозирования риска дефицита лекарственных препаратов на основе открытых данных реестра ЕСКЛП Минздрава РФ и ML-модели.

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg)](https://fastapi.tiangolo.com/)
[![PostgreSQL 17](https://img.shields.io/badge/PostgreSQL-17-336791.svg)](https://www.postgresql.org/)
[![Docker](https://img.shields.io/badge/Docker-ready-2496ED.svg)](https://www.docker.com/)
> **Важно:** обучающая целевая переменная `deficit_risk` формируется на основе синтетических данных. Поэтому результат модели является экспериментальной оценкой риска в рамках разработанного проекта, а не подтверждённым прогнозом фактического дефицита на реальном фармацевтическом рынке.

---

## Содержание

- [Назначение проекта](#назначение-проекта)
- [Архитектура и поток данных](#архитектура-и-поток-данных)
- [Источники данных](#источники-данных)
- [Хранилище данных](#хранилище-данных)
- [Подготовка данных](#подготовка-данных)
- [Обучение модели](#обучение-модели)
- [Feature Store и обновление признаков](#feature-store-и-обновление-признаков)
- [Работа API](#работа-api)
- [Технологический стек](#технологический-стек)
- [Структура проекта](#структура-проекта)
- [Запуск проекта](#запуск-проекта)
- [Регламентное обновление данных](#регламентное-обновление-данных)
- [Ограничения и дальнейшее развитие](#ограничения-и-дальнейшее-развитие)

---

## Назначение проекта

Drug Deficit Predictor предназначен для поиска лекарственных препаратов и получения оценки риска дефицита для выбранной позиции.

Основные возможности:

- поиск лекарственных препаратов по торговому наименованию или международному непатентованному наименованию (МНН);
- получение информации о препарате, лекарственной форме, дозировке и производителях;
- формирование признаков для выбранного кода СМНН;
- классификация риска по трём классам;
- отображение вероятностей классов, ключевых характеристик и рекомендаций;
- использование Redis для быстрого получения заранее подготовленных признаков.

Классы целевой переменной:

| Значение | Класс |
|---:|---|
| `0` | Низкий риск |
| `1` | Средний риск |
| `2` | Высокий риск |

---

## Архитектура и поток данных

В проекте существуют два связанных, но разных контура:

1. **Контур подготовки данных и обучения** — загрузка и обработка справочников, подготовка синтетических данных, создание обучающей выборки и обучение модели.
2. **Контур эксплуатации** — регулярное обновление признаков, синхронизация с Redis и получение прогнозов через FastAPI.

Общая последовательность:

```mermaid
flowchart TD
    A["Портал НСИ Минздрава России<br/>ЕСКЛП"] --> B["CSV-файлы справочников"]
    B --> C["src/load_raw_data.py"]
    C --> D[("PostgreSQL<br/>raw_data.*")]
    D --> E["notebooks/01_eda.ipynb<br/>анализ данных"]
    D --> F["notebooks/02_preprocessing.ipynb"]
    R[("ref_data.*<br/>эталонные справочники")] --> F
    F --> G[("cleaned_data.drug_products_cleaned")]
    G --> H["notebooks/03_agg_drug_products.ipynb"]
    H --> I[("cleaned_data.drug_products_agg")]

    I --> J["notebooks/04_synthetic_data_generation.ipynb"]
    J --> K[("synthetic_data.drug_sales_2<br/>synthetic_data.drug_stock_2")]
    J --> L[("synthetic_data.drug_features_2")]
    L --> M["notebooks/05_model_experiments_and_training.ipynb"]
    M --> N["Random Forest + OneHotEncoder"]
    N --> O["models/*.pkl + metadata_v1.json"]

    I --> P["src/update_feature_store.py"]
    K --> P
    P --> Q[("features_layer.drug_features_historical<br/>+ archive")]

    Q --> S["src/sync_to_redis.py"]
    K --> S
    G --> S
    S --> T[("Redis<br/>Online Feature Store")]

    U["Браузер"] --> V["FastAPI"]
    V --> W["SearchService / RiskService"]
    W --> X["FeatureBuilder"]
    X <--> T
    X --> Q
    X --> G
    X --> K
    W --> Y["Model Loader<br/>Random Forest"]
    O --> Y
    Y --> Z["Класс риска, вероятности,<br/>характеристики и рекомендации"]
    Z --> U
```

PostgreSQL — отдельная удалённая база данных. В Docker Compose запускаются контейнер FastAPI и Redis; отдельный контейнер PostgreSQL в текущей конфигурации не используется.

---

## Источники данных

### 1. Справочники ЕСКЛП

Источник справочной информации — [портал нормативно-справочной информации Минздрава России](https://nsi.rosminzdrav.ru/).

Данные ЕСКЛП используются для получения характеристик лекарственных препаратов, в том числе:

- код СМНН;
- торговое наименование;
- МНН;
- лекарственная форма и дозировка;
- производитель;
- страна производителя;
- код ATC;
- признаки ЖНВЛП и наркотических/психотропных препаратов;
- регистрационные сведения и другие атрибуты.

Загруженные исходные данные сохраняются в PostgreSQL в схеме `raw_data`. После очистки и нормализации результат записывается в `cleaned_data`.

### 2. Синтетические данные

Синтетические данные используются для моделирования динамики продаж и складских остатков, а также для формирования целевой переменной при обучении модели.

Они являются **отдельным источником данных** и не относятся к выгрузке ЕСКЛП.

В PostgreSQL для них выделена схема `synthetic_data`. В частности, проект использует таблицы:

- `drug_sales_2` — синтетическая динамика продаж;
- `drug_stock_2` — синтетическая динамика складских остатков;
- `drug_features_2` — подготовленная обучающая таблица с признаками и `deficit_risk`.

Синтетические данные позволяют разработать и проверить ML-процесс, но не заменяют реальные сведения о продажах и остатках.

---

## Хранилище данных

Проект использует PostgreSQL с логическим разделением данных по схемам.

| Схема | Назначение | Примеры таблиц |
|---|---|---|
| `raw_data` | Исходные данные ЕСКЛП | `drug_products` |
| `cleaned_data` | Очищенные и нормализованные справочные данные | `drug_products_cleaned`, `drug_products_agg` |
| `ref_data` | Справочники нормализации | `producer_canon`, `country_groups`, `unit_canon` |
| `synthetic_data` | Синтетические продажи, остатки и обучающая выборка | `drug_sales_2`, `drug_stock_2`, `drug_features_2` |
| `features_layer` | Offline Feature Store и история его состояний | `drug_features_historical`, `drug_features_historical_archive` |

### Роль основных таблиц

- `raw_data.drug_products` — исходные записи о лекарственных препаратах из ЕСКЛП.
- `cleaned_data.drug_products_cleaned` — очищенные записи, используемые API и расчётом признаков.
- `cleaned_data.drug_products_agg` — агрегированные характеристики препаратов по СМНН.
- `synthetic_data.drug_sales_2` и `synthetic_data.drug_stock_2` — синтетические временные ряды продаж и остатков.
- `synthetic_data.drug_features_2` — обучающая выборка ML-модели.
- `features_layer.drug_features_historical` — актуальные предварительно рассчитанные признаки для работы FeatureBuilder.
- `features_layer.drug_features_historical_archive` — архив предыдущих состояний Offline Feature Store.

---

## Подготовка данных

Подготовка данных выполняется в Jupyter Notebook и SQL-запросах к PostgreSQL.

### Очистка и нормализация

В `notebooks/02_preprocessing.ipynb` выполняются операции над исходными данными ЕСКЛП:

- отбор актуальных записей;
- анализ пропусков и дубликатов;
- нормализация наименований производителей через `ref_data.producer_canon`;
- нормализация стран и единиц измерения с использованием справочников;
- обработка и разбор кодов ATC;
- подготовка дополнительных признаков и полей, необходимых для дальнейшей агрегации.

Результат сохраняется в `cleaned_data.drug_products_cleaned`.

### Агрегация

В `notebooks/03_agg_drug_products.ipynb` очищенные записи агрегируются по коду СМНН.

Результат сохраняется в `cleaned_data.drug_products_agg`. Эта таблица содержит агрегированные характеристики, которые используются при построении признаков и обновлении Feature Store.

### Генерация синтетических данных

В `notebooks/04_synthetic_data_generation.ipynb` на основе агрегированных данных формируются синтетические временные ряды продаж и остатков.

Промежуточные данные сохраняются в Parquet-файлы, после чего загружаются в PostgreSQL:

- `synthetic_data.drug_sales_2`;
- `synthetic_data.drug_stock_2`;
- `synthetic_data.drug_features_2`.

`drug_features_2` используется как обучающая выборка и содержит целевую переменную `deficit_risk`.

---

## Обучение модели

Обучение выполняется в `notebooks/05_model_experiments_and_training.ipynb`.

### Подготовка выборки

1. Из `synthetic_data.drug_features_2` загружаются признаки и целевая переменная `deficit_risk`.
2. Идентификаторы и целевая переменная исключаются из матрицы признаков.
3. Данные разделяются на обучающую, валидационную и тестовую выборки.
4. Категориальные признаки преобразуются с помощью `OneHotEncoder`.
5. Для учёта дисбаланса классов используются веса наблюдений.

### Модель

В проекте используется `RandomForestClassifier` из `scikit-learn`.

Модель решает задачу многоклассовой классификации и возвращает вероятности принадлежности объекта к каждому из трёх классов риска с помощью `predict_proba`.

### Сохранение артефактов

После обучения ноутбук сохраняет в каталоге `models/` три файла:

| Файл | Назначение |
|---|---|
| `random_forest_v1.pkl` | Обученная модель Random Forest |
| `onehot_encoder_v1.pkl` | Обученный OneHotEncoder |
| `metadata_v1.json` | Версия модели, список признаков, классы, метрики и параметры обучения |

Это **файловые ML-артефакты**, а не таблицы PostgreSQL.

Для работы API все три файла должны присутствовать в `models/` на машине, где запускается приложение. Если обучение выполняется на другой машине, артефакты необходимо отдельно перенести на сервер.

---

## Feature Store и обновление признаков

Feature Store разделён на два уровня.

### Offline Feature Store — PostgreSQL

Offline Feature Store хранит предварительно рассчитанные признаки и историю предыдущих состояний.

Основная таблица:

`features_layer.drug_features_historical`

Архив:

`features_layer.drug_features_historical_archive`

Ежедневное обновление выполняет `src/update_feature_store.py`.

Скрипт:

1. открывает транзакцию PostgreSQL;
2. копирует текущее содержимое основной таблицы в архив;
3. очищает основную таблицу;
4. объединяет агрегированные статические признаки из `cleaned_data.drug_products_agg` с агрегированной динамикой из `synthetic_data.drug_sales_2` и `synthetic_data.drug_stock_2`;
5. записывает актуальные строки в `features_layer.drug_features_historical`.

Операции выполняются в одной транзакции: при ошибке изменения откатываются.

### Online Feature Store — Redis

Redis используется для быстрого получения готового вектора признаков по коду СМНН.

Синхронизацию выполняет `src/sync_to_redis.py`.

Скрипт:

1. получает список СМНН из `features_layer.drug_features_historical`;
2. инициализирует `FeatureBuilder`;
3. для каждого СМНН строит полный вектор признаков;
4. сохраняет признаки в Redis с TTL, заданным настройкой `REDIS_TTL`.

Redis не заменяет PostgreSQL: это оперативный слой для ускорения доступа к признакам. Если признаков в кеше нет или Redis недоступен, `FeatureBuilder` может получить данные из PostgreSQL и построить признаки заново.

### FeatureBuilder

Компонент `app/core/feature_builder.py` отвечает за формирование входных признаков для модели.

Он использует:

- `features_layer.drug_features_historical` — предварительно рассчитанные статические агрегаты;
- `cleaned_data.drug_products_cleaned` — очищенные записи для расчёта остальных статических и категориальных характеристик;
- `cleaned_data.drug_products_agg` — агрегированные данные для ATC-характеристик;
- `ref_data` — справочники стран и единиц измерения;
- `synthetic_data.drug_sales_2` и `synthetic_data.drug_stock_2` — динамические признаки продаж и остатков;
- обученный `onehot_encoder_v1.pkl` — кодирование категориальных признаков.

Вектор признаков формируется в порядке, согласованном с метаданными обученной модели.

---

## Работа API

Backend реализован на FastAPI. При старте приложения:

1. создаётся подключение к PostgreSQL;
2. инициализируется `FeatureBuilder`;
3. загружается `OneHotEncoder` и метаданные;
4. загружается обученная модель Random Forest;
5. проверяется доступность компонентов.

Если обязательные компоненты не могут быть инициализированы, приложение не должно переходить в рабочее состояние.

### Основные эндпоинты

| Метод и путь | Назначение |
|---|---|
| `GET /api/health` | Проверка состояния PostgreSQL, модели и FeatureBuilder |
| `GET /api/search?q=...` | Поиск препаратов по торговому названию или МНН |
| `GET /api/risk/{smnn_code}` | Получение прогноза риска для СМНН |
| `GET /docs` | Swagger UI с документацией API |
| `GET /` | Веб-интерфейс проекта |

### Сценарий получения прогноза

1. Пользователь вводит название препарата в веб-интерфейсе.
2. Frontend отправляет запрос `GET /api/search`.
3. Backend ищет совпадения в `cleaned_data.drug_products_cleaned`.
4. Пользователь выбирает препарат из результатов поиска.
5. Frontend отправляет `GET /api/risk/{smnn_code}`.
6. `risk_service` получает справочную информацию о препарате и вызывает `FeatureBuilder`.
7. `FeatureBuilder` сначала пытается получить признаки из Redis.
8. При отсутствии кеша признаки формируются с использованием PostgreSQL.
9. `OneHotEncoder` преобразует категориальные признаки.
10. Random Forest выполняет `predict_proba`.
11. Backend формирует ответ с классом риска, вероятностями, снимком ключевых признаков, информацией о производителях и рекомендациями.
12. Результат возвращается frontend.

Если для препарата отсутствуют данные о динамике продаж и остатков, API возвращает информацию о препарате и статические характеристики, но не формирует полноценный прогноз риска.

---

## Технологический стек

| Категория | Технологии | Назначение |
|---|---|---|
| Язык | Python 3.10 | Основная логика проекта |
| Обработка данных | pandas, NumPy | Очистка, преобразование и агрегация |
| ML | scikit-learn | Random Forest, OneHotEncoder, метрики |
| Дополнительные эксперименты | XGBoost, CatBoost | Сравнение моделей в ноутбуке |
| Backend | FastAPI, Pydantic | REST API и валидация ответов |
| База данных | PostgreSQL | Хранение исходных, подготовленных и агрегированных данных |
| Кеш / Online Feature Store | Redis | Быстрый доступ к признакам |
| Работа с БД | SQLAlchemy, psycopg2 | SQL-запросы и транзакции |
| Артефакты | joblib | Сохранение и загрузка модели и энкодера |
| Контейнеризация | Docker, Docker Compose | Запуск API и Redis |
| Планировщик | cron | Регулярное обновление Offline и Online Feature Store |
| Frontend | HTML, CSS, JavaScript | Пользовательский интерфейс |
| Анализ данных | Jupyter Notebook, Matplotlib, Seaborn | Исследование и подготовка данных |

---

## Структура проекта

```text
drug-deficit-predictor/
│
├── app/
│   ├── core/
│   │   ├── db.py                 # Подключение и проверки PostgreSQL
│   │   ├── feature_builder.py    # Формирование признаков
│   │   ├── model_loader.py       # Загрузка модели и predict_proba
│   │   └── redis_client.py       # Работа с Redis
│   │
│   ├── routers/
│   │   ├── search.py             # Эндпоинт поиска
│   │   └── risk.py               # Эндпоинт прогноза
│   │
│   ├── services/
│   │   ├── search_service.py     # Логика поиска
│   │   ├── risk_service.py       # Логика расчёта риска
│   │   └── recommendation.py     # Формирование рекомендаций
│   │
│   ├── schemas/
│   │   └── response.py           # Pydantic-схемы ответов API
│   │
│   ├── static/
│   │   ├── index.html            # Страница приложения
│   │   ├── app.js                # Клиентская логика
│   │   └── style.css             # Стили интерфейса
│   │
│   ├── config.py                 # Настройки приложения
│   └── main.py                   # Точка входа FastAPI
│
├── notebooks/
│   ├── 01_eda.ipynb
│   ├── 02_preprocessing.ipynb
│   ├── 03_agg_drug_products.ipynb
│   ├── 04_synthetic_data_generation.ipynb
│   └── 05_model_experiments_and_training.ipynb
│
├── data/
│   ├──raw/
│   │   ├── drug_products.csv
│   │   ├── interchange_groups.csv
│   │   ├── interchange_members.csv
│   │   ├── mnn_reference.csv
│   │   └── unit_reference.csv
│
├── docs/
│   ├── report.pdf                # Отчет 
│   ├── architecture.png          # Схема архитектуры проекта 
│   └── presentation.pdf          # Презентация
│
├── src/
│   ├── update_feature_store.py   # Обновление Offline Feature Store
│   └── sync_to_redis.py          # Синхронизация признаков в Redis
│
├── models/
│   ├── random_forest_v1.pkl      # Обученная модель
│   ├── onehot_encoder_v1.pkl     # Обученный энкодер
│   └── metadata_v1.json          # Метаданные модели
│
├── tests/
│   ├── test_api.py
│   └── test_feature_builder.py
│
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env
├── .gitignore
├── .dockerignore
└── README.md
```

Файлы в `models/` создаются на этапе обучения и должны быть отдельно размещены на сервере. Они не копируются в Docker image: каталог `./models` подключается в контейнер как volume.

---

## Запуск проекта

### Предварительные требования

- Python 3.10+ для локальной разработки и выполнения ноутбуков;
- Docker Engine и Docker Compose v2 для контейнерного запуска;
- доступ к удалённой PostgreSQL;
- подготовленные таблицы PostgreSQL, используемые приложением;
- Redis (при контейнерном запуске создаётся Docker Compose);
- три ML-артефакта в каталоге `models/`.

### 1. Клонирование репозитория

```bash
git clone https://github.com/GilArtem/drug-deficit-predictor.git
cd drug-deficit-predictor
```

### 2. Настройка окружения

Создайте `.env` в корне проекта. Минимально необходимы параметры подключения к PostgreSQL:

```dotenv
#  APP
DEBUG=false 
LOG_LEVEL=INFO
APP_NAME=Drug Deficit Predictor
APP_VERSION=1.0.0

# PostgreSQL 
DB_HOST=<postgres-host>
DB_PORT=<database-port>
DB_NAME=<database-name>
DB_USER=<database-user>
DB_PASSWORD=<database-password>

# POOL
DB_POOL_SIZE=20
DB_MAX_OVERFLOW=10
DB_POOL_TIMEOUT=30
DB_POOL_RECYCLE=1800

# CORS
CORS_ORIGINS=*

# Redis (Online Feature Store)
REDIS_HOST=redis 
REDIS_PORT=6379   
REDIS_DB=0
REDIS_TTL=64800 
```
Не добавляйте `.env` с реальными паролями в Git. Используйте собственный файл окружения на каждой машине.

### 3. Подготовка ML-артефактов

Перед запуском API убедитесь, что в `models/` находятся:

```text
models/
├── random_forest_v1.pkl
├── onehot_encoder_v1.pkl
└── metadata_v1.json
```

Если артефакты ещё не созданы, выполните соответствующий обучающий ноутбук `notebooks/05_model_experiments_and_training.ipynb` в настроенном окружении с доступом к PostgreSQL.

Если ноутбук выполнялся на локальном компьютере, перенесите созданные файлы в `models/` на сервер.

### 4. Запуск через Docker Compose

```bash
docker compose up -d --build
```

Проверить состояние контейнеров:

```bash
docker compose ps
```

Посмотреть логи API:

```bash
docker compose logs -f api
```

Посмотреть логи Redis:

```bash
docker compose logs -f redis
```

### 5. Проверка работы

- Веб-интерфейс: `http://host:8000/`
- Swagger UI: `http://host:8000/docs`
- Health-check: `http://host:8000/api/health`

Остановка:

```bash
docker compose down
```

### Локальный запуск без Docker

Для разработки можно запустить API локально:

```bash
python -m venv .venv
```

Активация окружения:

```bash
# Linux / macOS
source .venv/bin/activate

# Windows PowerShell
.venv\Scripts\Activate.ps1
```

Установка зависимостей и запуск:

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

При локальном запуске должны быть доступны PostgreSQL, Redis (если используется) и файлы модели в каталоге `models/`.

---

## Регламентное обновление данных

На сервере обновление выполняется системным `cron`.

Текущие задания:

```cron
30 4 * * * cd /home/gilao/prjcts/drug_deficit_predictor && docker compose exec -T api python -m src.update_feature_store >> /home/gilao/prjcts/drug_deficit_predictor/logs/update_feature_store.log 2>&1

0 6 * * * cd /home/gilao/prjcts/drug_deficit_predictor && docker compose exec -T api python -m src.sync_to_redis >> /home/gilao/prjcts/drug_deficit_predictor/logs/sync_redis.log 2>&1
```

| Время | Задача | Результат |
|---|---|---|
| 04:30 | `src.update_feature_store` | Обновление Offline Feature Store в PostgreSQL и сохранение предыдущего состояния в архив |
| 06:00 | `src.sync_to_redis` | Построение векторов признаков и их запись в Redis |

**Важно:** команды используют `docker compose exec`, поэтому контейнер `api` должен быть запущен к моменту выполнения заданий. Эти cron-задачи не запускают обучение модели и не пересоздают `.pkl`-артефакты.

---

## Ограничения и дальнейшее развитие

1. **Синтетические данные.** Целевая переменная `deficit_risk` формируется на синтетических продажах и остатках. Метрики модели характеризуют качество на этой выборке и не доказывают качество прогноза на реальном рынке.
2. **Реальные данные о продажах и остатках.** Для практического применения необходимо подключить достоверные оперативные данные и проверить переносимость модели на них.
3. **Согласованность признаков.** Порядок, состав и число признаков при обучении должны полностью совпадать. Изменение `FeatureBuilder`, `OneHotEncoder` или обучающей выборки требует проверки совместимости артефактов.
4. **Актуальность кеша.** После обновления Offline Feature Store необходимо выполнить синхронизацию Redis, чтобы API использовал актуальные признаки.
5. **Отсутствие динамики.** Если для СМНН нет данных о продажах или остатках, API не рассчитывает полноценный класс риска и возвращает соответствующее пояснение.
6. Интеграция систем мониторинга и визуализации (Grafana/Prometheus). Настройка дашбордов для отслеживания состояния API-слоя, метрик кэша (Redis) и распределения прогнозов модели в реальном времени.
---

## Ссылки

- Репозиторий: https://github.com/GilArtem/drug-deficit-predictor/tree/master
- ЕСКЛП / НСИ Минздрава России: https://nsi.rosminzdrav.ru/
- FastAPI: https://fastapi.tiangolo.com/
- PostgreSQL: https://www.postgresql.org/docs/
- Redis: https://redis.io/docs/
- scikit-learn: https://scikit-learn.org/stable/

## 👥 Создатель

- **Разработчик:** Артем Гиль
- **e-mail:** gilart97@gmail.com

