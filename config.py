"""
XDF Migration Tool Configuration

This module contains all configuration constants and settings for the XDF migration tool.
"""

import logging


class Config:
    """Configuration settings for XDF Migration Tool."""

    # Logging configuration
    DEFAULT_LOG_LEVEL = logging.DEBUG
    LOG_FORMAT = '%(asctime)s - %(levelname)s - %(name)s:%(funcName)s:%(lineno)d - %(message)s'
    LOG_FILE = 'xdf_migration.log'

    # Pattern matching constants
    CONFIDENCE_TAG_PATTERN = r'\s*\(conf:\s*[0-9.]+\)\s*$'
    EXCLUDED_TITLE_PREFIX = '!!!'

    # Element type constants
    ELEMENT_TYPE_TABLE = 'table'
    ELEMENT_TYPE_CONSTANT = 'constant'
    ELEMENT_TYPE_FLAG = 'flag'

    # XML tag constants
    XML_TAG_XDFTABLE = 'XDFTABLE'
    XML_TAG_XDFCONSTANT = 'XDFCONSTANT'
    XML_TAG_XDFFLAG = 'XDFFLAG'
    XML_TAG_XDFAXIS = 'XDFAXIS'

    # Migration thresholds
    CONFIDENCE_THRESHOLDS = {
        'table': {'default': 0.5, 'axis_object': 0.4},
        'constant': {'default': 0.3, 'axis_object': 0.2},
        'flag': {'default': 0.2, 'axis_object': 0.1}
    }
    FUZZY_SIMILARITY_THRESHOLD = 0.05  # 5% tolerance
    FUZZY_MATCH_CONFIDENCE = 0.7  # Minimum similarity for fuzzy match

    # Search parameters
    DEFAULT_SEARCH_RADIUS = 0x8000  # 32KB
    EXTENDED_SEARCH_RADIUS = 0x20000  # 128KB
    MAX_PATTERN_MATCHES = 20
    MAX_FLAG_MATCHES = 10

    # Pattern sizes
    DEFAULT_PATTERN_SIZE = 16
    MIN_PATTERN_SIZE = 4
    MAX_PATTERN_SIZE = 16
    FLAG_PATTERN_SIZE = 1

    # Validation parameters
    DEFAULT_AXIS_TOLERANCE = 0.1
    AXIS_MATCH_TOLERANCE = 0.5

    @classmethod
    def get_confidence_threshold(cls, element_type: str, is_axis_object: bool = False) -> float:
        """Get confidence threshold for element type."""
        thresholds = cls.CONFIDENCE_THRESHOLDS.get(element_type, {'default': 0.5, 'axis_object': 0.4})
        return thresholds['axis_object'] if is_axis_object else thresholds['default']


class ValidationRules:
    """Validation rules for different data types."""

    # Flag validation rules
    FLAG_MIN_VALUE = 1
    FLAG_MAX_VALUE = 254
    FLAG_BIT_TOLERANCE = 2

    # Table validation rules
    TABLE_MIN_DIVERSITY = 1  # Minimum number of different values
    TABLE_AVG_MIN = 0
    TABLE_AVG_MAX = 255

    # Constant validation rules
    CONSTANT_REASONABLE_RANGE = (-1000000, 1000000)


class ErrorMessages:
    """Centralized error messages."""

    FILE_NOT_FOUND = "File not found: {path}"
    XML_PARSE_ERROR = "XML parsing error: {error}"
    INVALID_ADDRESS = "Invalid address format: {address}"
    ELEMENT_NOT_FOUND = "Could not find XML element with ID {element_id}"
    PATTERN_EXTRACTION_FAILED = "Failed to extract pattern from address 0x{address:X}"
    MIGRATION_FAILED = "Migration process failed for element {element}"
    AXIS_UPDATE_FAILED = "Failed to update axis addresses for {element}"


class LogMessages:
    """Centralized log messages."""

    MIGRATION_START = "Starting XDF Migration Tool v{version}"
    FILES_LOADED = "Files loaded successfully - XDF: {xdf}, Source: {source}, Target: {target}"
    ELEMENT_PROCESSED = "Processing {type}: {title} at address 0x{address:X}"
    MIGRATION_SUCCESS = "✅ Migrated to: 0x{new_address:X} (offset: {offset:+d})"
    MIGRATION_SUMMARY = "Migration Summary - Total: {total}, Success: {success}, Rate: {rate:.1f}%"
