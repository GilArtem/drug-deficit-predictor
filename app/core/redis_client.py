"""
app/core/redis_client.py
Клиент для работы с Redis (Online Feature Store).

Назначение:
- Кэширование признаков СМНН для быстрого доступа
- Паттерн: сначала проверяем Redis, потом БД
- Fallback: если Redis недоступен, работаем через PostgreSQL

Использование:
    from app.core.redis_client import get_redis_client, get_features, set_features
    
    # Получить признаки из кэша
    features = get_features("21.20.10.221-000003-1-00057-0000000000000")
    
    # Сохранить в кэш
    set_features("21.20.10.221-000003-1-00057-0000000000000", features_dict)
"""

import json
import logging
import redis
from typing import Optional, Dict, Any
from redis.exceptions import ConnectionError, TimeoutError, RedisError
from app.config import get_settings

logger = logging.getLogger(__name__)

# Глобальный синглтон
_redis_client: Optional[redis.Redis] = None


def get_redis_client() -> Optional[redis.Redis]:
    """
    Возвращает синглтон Redis клиента.
    При первом вызове создаёт подключение.
    Если подключение не удалось — возвращает None.
    """
    global _redis_client
    
    if _redis_client is not None:
        return _redis_client
    
    settings = get_settings()
    
    try:
        _redis_client = redis.Redis(
            host=settings.redis_host,
            port=settings.redis_port,
            db=settings.redis_db,
            decode_responses=True,  # Автоматически декодировать bytes → str
            socket_timeout=2,       # Таймаут на операцию
            socket_connect_timeout=2,  # Таймаут на подключение
            retry_on_timeout=True,  # Повтор при таймауте
        )
        
        # Проверяем подключение
        _redis_client.ping()
        logger.info(f"✅ Redis подключен: {settings.redis_host}:{settings.redis_port}")
        return _redis_client
        
    except (ConnectionError, TimeoutError) as e:
        logger.warning(f"⚠️ Redis недоступен: {e}. Работаем без кэша.")
        _redis_client = None
        return None
    except RedisError as e:
        logger.error(f"❌ Ошибка Redis: {e}")
        _redis_client = None
        return None


def get_features(smnn_code: str) -> Optional[Dict[str, Any]]:
    """
    Получить признаки СМНН из Redis кэша.
    
    Args:
        smnn_code: код СМНН
    
    Returns:
        Dict с признаками или None
    """
    client = get_redis_client()
    if client is None:
        return None
    
    try:
        key = f"smnn:{smnn_code}"
        data = client.get(key)
        
        if data is None:
            logger.debug(f"Cache miss: {smnn_code}")
            return None
        
        # Десериализуем JSON
        features = json.loads(data)
        logger.debug(f"Cache hit: {smnn_code}")
        return features
        
    except (RedisError, json.JSONDecodeError) as e:
        logger.warning(f"Ошибка чтения из Redis: {e}")
        return None


def set_features(smnn_code: str, features: Dict[str, Any], ttl: Optional[int] = None) -> bool:
    """
    Сохранить признаки СМНН в Redis кэш.
    
    Args:
        smnn_code: код СМНН
        features: словарь с признаками
        ttl: время жизни в секундах (по умолчанию из настроек)
    
    Returns:
        True если успешно, False иначе
    """
    client = get_redis_client()
    if client is None:
        return False
    
    try:
        key = f"smnn:{smnn_code}"
        data = json.dumps(features, ensure_ascii=False)
        
        settings = get_settings()
        if ttl is None:
            ttl = settings.redis_ttl
        
        client.setex(key, ttl, data)
        logger.debug(f"Сохранено в кэш: {smnn_code} (TTL={ttl}s)")
        return True
        
    except (RedisError, json.JSONEncodeError) as e:
        logger.warning(f"Ошибка записи в Redis: {e}")
        return False


def invalidate_features(smnn_code: str) -> bool:
    """
    Удалить признаки СМНН из кэша.
    
    Args:
        smnn_code: код СМНН
    
    Returns:
        True если удалено, False иначе
    """
    client = get_redis_client()
    if client is None:
        return False
    
    try:
        key = f"smnn:{smnn_code}"
        result = client.delete(key)
        logger.info(f"Инвалидирован кэш: {smnn_code}")
        return result > 0
        
    except RedisError as e:
        logger.warning(f"Ошибка инвалидации: {e}")
        return False


def flush_all() -> bool:
    """
    Очистить весь кэш Redis.
    
    Returns:
        True если успешно, False иначе
    """
    client = get_redis_client()
    if client is None:
        return False
    
    try:
        client.flushdb()
        logger.warning("⚠️ Весь кэш Redis очищен!")
        return True
        
    except RedisError as e:
        logger.error(f"Ошибка очистки кэша: {e}")
        return False


def get_cache_stats() -> Dict[str, Any]:
    """
    Получить статистику кэша.
    
    Returns:
        Dict с метриками или пустой dict при ошибке
    """
    client = get_redis_client()
    if client is None:
        return {"status": "unavailable"}
    
    try:
        info = client.info("stats")
        keys_count = client.dbsize()
        
        return {
            "status": "ok",
            "keys_count": keys_count,
            "hits": info.get("keyspace_hits", 0),
            "misses": info.get("keyspace_misses", 0),
            "hit_rate": f"{info.get('keyspace_hits', 0) / max(1, info.get('keyspace_hits', 0) + info.get('keyspace_misses', 0)) * 100:.1f}%",
        }
        
    except RedisError as e:
        logger.error(f"Ошибка получения статистики: {e}")
        return {"status": "error", "message": str(e)}


def reset_client() -> None:
    """
    Сбросить глобальный клиент (для тестов).
    """
    global _redis_client
    if _redis_client is not None:
        _redis_client.close()
    _redis_client = None