"""
XDF Migration Tool Utilities

This module contains utility functions and helpers used throughout the application.
"""

import logging
import re
import os
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Optional, Union, Any
from functools import wraps
import time

from config import Config, ErrorMessages
from exceptions import FileError, ValidationError
from models import Address, ElementType


def setup_logging(log_file: str = Config.LOG_FILE, log_level: int = Config.DEFAULT_LOG_LEVEL) -> logging.Logger:
    """
    Setup comprehensive logging configuration.

    Args:
        log_file: Path to log file
        log_level: Logging level

    Returns:
        Configured logger instance

    Raises:
        FileError: If log file cannot be created
    """
    try:
        # Ensure log directory exists
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)

        # Clear existing handlers
        root_logger = logging.getLogger()
        root_logger.handlers.clear()

        # Configure logging
        logging.basicConfig(
            level=log_level,
            format=Config.LOG_FORMAT,
            handlers=[
                logging.FileHandler(log_file, mode='w', encoding='utf-8'),
                logging.StreamHandler()
            ]
        )

        logger = logging.getLogger(__name__)
        logger.info(f"Logging initialized - Level: {logging.getLevelName(log_level)}, File: {log_file}")
        return logger

    except Exception as e:
        raise FileError(f"Failed to setup logging: {e}")


def validate_file_exists(file_path: Union[str, Path]) -> Path:
    """
    Validate that a file exists and is readable.

    Args:
        file_path: Path to file

    Returns:
        Validated Path object

    Raises:
        FileError: If file doesn't exist or isn't readable
    """
    path = Path(file_path)

    if not path.exists():
        raise FileError(ErrorMessages.FILE_NOT_FOUND.format(path=path))

    if not path.is_file():
        raise FileError(f"Path is not a file: {path}")

    if not os.access(path, os.R_OK):
        raise FileError(f"File is not readable: {file_path}")
    return str(path)


def extract_clean_title(element: ET.Element) -> str:
    """
    Extract clean title from XML element, removing confidence tags.

    Args:
        element: XML element

    Returns:
        Clean title string
    """
    # Try title attribute first
    title = element.get('title', '')

    if not title:
        # Try title sub-element
        title_elem = element.find('title')
        if title_elem is not None and title_elem.text:
            title = title_elem.text.strip()

    if not title:
        return ""

    # Remove confidence tag if present: "Title (conf: 0.85)" -> "Title"
    title = re.sub(Config.CONFIDENCE_TAG_PATTERN, '', title).strip()
    return title


def parse_address_string(address_str: Optional[str]) -> Optional[Address]:
    """
    Parse address string to Address object.

    Args:
        address_str: Address string (hex or decimal)

    Returns:
        Address object or None if invalid

    Raises:
        ValidationError: If address format is invalid
    """
    if not address_str:
        return None

    try:
        return Address.from_hex_string(address_str)
    except ValueError as e:
        raise ValidationError(str(e))


def calculate_pattern_size(element_bits: int, count: int, min_size: int = Config.MIN_PATTERN_SIZE, 
                          max_size: int = Config.MAX_PATTERN_SIZE) -> int:
    """
    Calculate appropriate pattern size for matching.

    Args:
        element_bits: Size of each element in bits
        count: Number of elements
        min_size: Minimum pattern size
        max_size: Maximum pattern size

    Returns:
        Calculated pattern size
    """
    element_bytes = element_bits // 8
    total_size = count * element_bytes
    return max(min_size, min(max_size, total_size))


def safe_int_conversion(value: Any, default: int = 0) -> int:
    """
    Safely convert value to integer with default fallback.

    Args:
        value: Value to convert
        default: Default value if conversion fails

    Returns:
        Integer value or default
    """
    try:
        return int(value) if value is not None else default
    except (ValueError, TypeError):
        return default


def safe_float_conversion(value: Any, default: float = 0.0) -> float:
    """
    Safely convert value to float with default fallback.

    Args:
        value: Value to convert
        default: Default value if conversion fails

    Returns:
        Float value or default
    """
    try:
        return float(value) if value is not None else default
    except (ValueError, TypeError):
        return default


def format_bytes_size(size: int) -> str:
    """
    Format byte size in human-readable format.

    Args:
        size: Size in bytes

    Returns:
        Formatted string (e.g., "1.5 MB")
    """
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size < 1024:
            return f"{size:.1f} {unit}" if unit != 'B' else f"{size} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def timing_decorator(func):
    """
    Decorator to measure and log function execution time.

    Args:
        func: Function to decorate

    Returns:
        Decorated function
    """
    @wraps(func)
    def wrapper(*args, **kwargs):
        start_time = time.time()
        try:
            result = func(*args, **kwargs)
            duration = time.time() - start_time
            logger = logging.getLogger(func.__module__)
            logger.debug(f"{func.__name__} completed in {duration:.3f}s")
            return result
        except Exception:
            duration = time.time() - start_time
            logger = logging.getLogger(func.__module__)
            logger.debug(f"{func.__name__} failed after {duration:.3f}s")
            raise
    return wrapper


def validate_xml_element(element: ET.Element, expected_tag: str) -> None:
    """
    Validate XML element has expected tag.

    Args:
        element: XML element to validate
        expected_tag: Expected tag name

    Raises:
        ValidationError: If element is invalid
    """
    if element is None:
        raise ValidationError(f"Element is None, expected {expected_tag}")

    if element.tag != expected_tag:
        raise ValidationError(f"Expected {expected_tag}, got {element.tag}")


def element_type_from_xml_tag(xml_tag: str) -> ElementType:
    """
    Convert XML tag to ElementType enum.

    Args:
        xml_tag: XML tag name

    Returns:
        ElementType enum value

    Raises:
        ValidationError: If tag is not recognized
    """
    tag_mapping = {
        Config.XML_TAG_XDFTABLE: ElementType.TABLE,
        Config.XML_TAG_XDFCONSTANT: ElementType.CONSTANT,
        Config.XML_TAG_XDFFLAG: ElementType.FLAG,
        Config.XML_TAG_XDFAXIS: ElementType.AXIS
    }

    if xml_tag not in tag_mapping:
        raise ValidationError(f"Unknown XML tag: {xml_tag}")

    return tag_mapping[xml_tag]


def create_xpath_for_element(element_type: ElementType, unique_id: str) -> str:
    """
    Create XPath expression for finding element by type and ID.

    Args:
        element_type: Type of element
        unique_id: Unique ID of element

    Returns:
        XPath expression string

    Raises:
        ValidationError: If element type is not supported
    """
    type_to_tag = {
        ElementType.TABLE: Config.XML_TAG_XDFTABLE,
        ElementType.CONSTANT: Config.XML_TAG_XDFCONSTANT,
        ElementType.FLAG: Config.XML_TAG_XDFFLAG
    }

    if element_type not in type_to_tag:
        raise ValidationError(f"Unsupported element type for XPath: {element_type}")

    tag = type_to_tag[element_type]
    return f".//{tag}[@uniqueid='{unique_id}']"


def calculate_proximity_bonus(original_address: Address, candidate_address: Address, 
                            max_bonus: float = 0.2, max_distance: int = 0x10000) -> float:
    """
    Calculate proximity bonus for address matching.

    Args:
        original_address: Original address
        candidate_address: Candidate address
        max_bonus: Maximum bonus value
        max_distance: Distance for maximum penalty

    Returns:
        Proximity bonus (0.0 to max_bonus)
    """
    distance = abs(candidate_address.value - original_address.value)
    if distance >= max_distance:
        return 0.0

    # Linear decay from max_bonus to 0
    return max_bonus * (1.0 - (distance / max_distance))


def format_migration_summary(stats) -> str:
    """
    Format migration statistics for display.

    Args:
        stats: MigrationStats object

    Returns:
        Formatted summary string
    """
    lines = [
        "=== MIGRATION SUMMARY ===",
        f"Total elements: {stats.total_elements}",
        f"Successful migrations: {stats.successful_migrations}",
        f"Success rate: {stats.success_rate:.1f}%",
        f"Axis objects migrated: {stats.axis_objects_migrated}",
        f"Total axes: {stats.total_axes}",
        f"Axis migrations: {stats.successful_axis_migrations}",
        f"Axis success rate: {stats.axis_success_rate:.1f}%"
    ]
    return "\n".join(lines)
