"""
日志系统配置 - 基于Loguru（可选依赖）
支持控制台输出、文件轮转、级别过滤
"""

import sys
import os
import logging

try:
    from loguru import logger
    HAS_LOGURU = True
except ImportError:
    HAS_LOGURU = False
    logger = logging.getLogger(__name__)

try:
    from config.settings import settings
    HAS_SETTINGS = True
except ImportError:
    HAS_SETTINGS = False


def setup_logging():
    """
    初始化日志系统
    
    特性：
    1. 控制台彩色输出（开发环境）
    2. 文件自动轮转（按大小/时间）
    3. 不同模块可设置不同日志级别
    """
    
    if not HAS_LOGURU:
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s | %(levelname)-8s | %(name)s:%(funcName)s:%(lineno)d | %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        logging.info("Logging initialized (standard library mode)")
        return logging.getLogger()
    
    if not HAS_SETTINGS:
        log_level = "DEBUG"
        log_file_path = "./logs/app.log"
        log_rotation = "500 MB"
        log_retention = "10 days"
    else:
        log_level = settings.log_level
        log_file_path = settings.log_file_path
        log_rotation = settings.log_rotation
        log_retention = settings.log_retension if hasattr(settings, 'log_retension') else "10 days"
    
    logger.remove()
    
    logger.add(
        sys.stdout,
        level=log_level,
        format=(
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
            "<level>{message}</level>"
        ),
        colorize=True,
    )
    
    log_dir = os.path.dirname(log_file_path)
    if log_dir and not os.path.exists(log_dir):
        os.makedirs(log_dir, exist_ok=True)
    
    logger.add(
        log_file_path,
        rotation=log_rotation,
        retention=log_retention,
        compression="zip",
        encoding="utf-8",
        level="DEBUG",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} | {message}",
        enqueue=True,
        backtrace=True,
        diagnose=True,
    )
    
    error_log = log_file_path.replace(".app.log", ".error.log")
    logger.add(
        error_log,
        rotation="100 MB",
        retention="30 days",
        level="ERROR",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name} | {message}",
        enqueue=True,
    )
    
    logger.info("Log system initialized")
    return logger


def get_logger(name: str = None):
    """获取logger实例"""
    if HAS_LOGURU:
        if name:
            return logger.bind(name=name)
        return logger
    else:
        return logging.getLogger(name or __name__)


setup_logging()
