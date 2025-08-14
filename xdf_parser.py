"""
XDF Migration Tool Parser

This module provides comprehensive XDF file parsing with axis linking support.
"""

import logging
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import List, Optional

from config import Config, ErrorMessages
from exceptions import ParseError, FileError
from models import XDFElement, ElementType, Address, AxisInfo, MigrationStats
from utils import (validate_file_exists, extract_clean_title, parse_address_string, 
                   calculate_pattern_size, safe_int_conversion, timing_decorator,
                   element_type_from_xml_tag)
from axis_manager import AxisLinkingManager


logger = logging.getLogger(__name__)


class XDFParser:
    """Comprehensive XDF parser with axis linking support."""

    def __init__(self):
        """Initialize XDF parser."""
        self.elements: List[XDFElement] = []
        self.xml_tree: Optional[ET.ElementTree] = None
        self.xml_root: Optional[ET.Element] = None
        self.axis_manager = AxisLinkingManager()
        self.stats = MigrationStats()

        logger.info("XDF Parser initialized")

    @timing_decorator
    def parse_xdf_file(self, xdf_path: str) -> bool:
        """
        Parse XDF file with comprehensive axis linking analysis.

        Args:
            xdf_path: Path to XDF file

        Returns:
            True if parsing successful

        Raises:
            FileError: If file cannot be read
            ParseError: If XML parsing fails
        """
        try:
            # Validate file exists
            file_path = validate_file_exists(xdf_path)
            logger.info(f"Parsing XDF file: {file_path}")

            # Parse XML while preserving structure
            try:
                self.xml_tree = ET.parse(file_path)
                self.xml_root = self.xml_tree.getroot()
            except ET.ParseError as e:
                raise ParseError(ErrorMessages.XML_PARSE_ERROR.format(error=str(e)))

            logger.info(f"XDF root element: {self.xml_root.tag}")

            # Parse axis relationships FIRST
            self.axis_manager.parse_axis_relationships(self.xml_root)

            # Parse all element types
            self._parse_all_elements()

            # Update statistics
            self.stats.total_elements = len(self.elements)

            logger.info(f"XDF parsing complete: {self.stats.total_elements} total elements")
            self.axis_manager.print_relationship_summary()

            return self.stats.total_elements > 0

        except (FileError, ParseError):
            raise
        except Exception as e:
            raise ParseError(f"Unexpected error parsing XDF: {e}") from e

    def _parse_all_elements(self) -> None:
        """Parse all XDF element types."""
        parsers = [
            (ElementType.TABLE, self._parse_tables),
            (ElementType.CONSTANT, self._parse_constants),
            (ElementType.FLAG, self._parse_flags)
        ]

        for element_type, parser_func in parsers:
            try:
                count = parser_func()
                logger.info(f"Parsed {count} {element_type.value}s")
            except Exception as e:
                logger.error(f"Error parsing {element_type.value}s: {e}")

    def _parse_tables(self) -> int:
        """Parse XDFTABLE elements with axis relationship awareness."""
        count = 0

        for table_elem in self.xml_root.findall(f'.//{Config.XML_TAG_XDFTABLE}'):
            try:
                element = self._parse_table_element(table_elem)
                if element:
                    self.elements.append(element)
                    count += 1
            except Exception as e:
                logger.error(f"Error parsing table {count}: {e}")
                continue

        return count

    def _parse_table_element(self, table_elem: ET.Element) -> Optional[XDFElement]:
        """Parse individual table element."""
        # Extract title
        title = extract_clean_title(table_elem)
        if not title or title.startswith(Config.EXCLUDED_TITLE_PREFIX):
            logger.debug(f"Skipping table with excluded title: {title}")
            return None

        # Extract unique ID
        unique_id = table_elem.get('uniqueid', '')
        if not unique_id:
            logger.warning(f"Table '{title}' missing uniqueid")
            return None

        # Find address from Z-axis embedded data
        address = self._extract_table_address(table_elem)
        if not address:
            logger.debug(f"Skipping table '{title}' with invalid address")
            return None
        
        # Extract math equation from Z-axis
        math_equation = self._extract_table_math_equation(table_elem)

        # Calculate pattern size
        pattern_size = self._calculate_table_pattern_size(table_elem)

        # Create XDF element
        element = XDFElement(
            element_type=ElementType.TABLE,
            xml_element=table_elem,
            unique_id=unique_id,
            title=title,
            original_address=address,
            math_equation=math_equation
        )

        # Check if this is an axis object
        self._apply_axis_object_info(element, unique_id)

        logger.debug(f"Parsed table: {title} at {address.hex}" +
                    (" [AXIS OBJECT]" if element.is_axis_object else ""))

        return element

    def _extract_table_math_equation(self, table_elem: ET.Element) -> Optional[str]:
        """Extract math equation from table's Z-axis."""
        try:
            # Find Z-axis
            z_axis = self._find_axis_by_id(table_elem, 'z')
            if not z_axis:
                return None

            # Find MATH element within Z-axis
            math_element = z_axis.find('MATH')
            if math_element is not None:
                equation = math_element.get('equation', '')
                logger.debug(f"Found math equation: {equation}")
                return equation if equation else None

            return None

        except Exception as e:
            logger.error(f"Error extracting math equation: {e}")
            return None

    def _extract_table_address(self, table_elem: ET.Element) -> Optional[Address]:
        """Extract address from XDFTABLE Z-axis."""
        try:
            # Find Z-axis
            z_axis = self._find_axis_by_id(table_elem, 'z')
            if not z_axis:
                return None

            # Find embedded data in Z-axis
            embedded_data = z_axis.find('EMBEDDEDDATA')
            if embedded_data is None:
                return None

            # Extract and parse address
            address_str = embedded_data.get('mmedaddress')
            return parse_address_string(address_str)

        except Exception as e:
            logger.error(f"Error extracting table address: {e}")
            return None

    def _calculate_table_pattern_size(self, table_elem: ET.Element) -> int:
        """Calculate appropriate pattern size for table."""
        try:
            z_axis = self._find_axis_by_id(table_elem, 'z')
            if not z_axis:
                return Config.DEFAULT_PATTERN_SIZE

            embedded_data = z_axis.find('EMBEDDEDDATA')
            if embedded_data is None:
                return Config.DEFAULT_PATTERN_SIZE

            # Extract dimensions
            rows = safe_int_conversion(embedded_data.get('mmedrowcount'), 1)
            cols = safe_int_conversion(embedded_data.get('mmedcolcount'), 1)
            element_bits = safe_int_conversion(embedded_data.get('mmedelementsizebits'), 16)

            # Calculate total size
            total_elements = rows * cols
            return calculate_pattern_size(element_bits, total_elements)

        except Exception:
            return Config.DEFAULT_PATTERN_SIZE

    def _parse_constants(self) -> int:
        """Parse XDFCONSTANT elements with axis relationship awareness."""
        count = 0

        for const_elem in self.xml_root.findall(f'.//{Config.XML_TAG_XDFCONSTANT}'):
            try:
                element = self._parse_constant_element(const_elem)
                if element:
                    self.elements.append(element)
                    count += 1
            except Exception as e:
                logger.error(f"Error parsing constant {count}: {e}")
                continue

        return count

    def _parse_constant_element(self, const_elem: ET.Element) -> Optional[XDFElement]:
        """Parse individual constant element."""
        # Extract title
        title = extract_clean_title(const_elem)
        if not title or title.startswith(Config.EXCLUDED_TITLE_PREFIX):
            return None

        # Extract unique ID
        unique_id = const_elem.get('uniqueid', '')
        if not unique_id:
            logger.warning(f"Constant '{title}' missing uniqueid")
            return None

        # Find address from embedded data
        address = self._extract_embedded_data_address(const_elem)
        if not address:
            logger.debug(f"Skipping constant '{title}' with invalid address")
            return None

        # Calculate pattern size for constants
        element_size = self._get_element_size_bits(const_elem)
        pattern_size = calculate_pattern_size(element_size, 1, min_size=2, max_size=8)

        # Extract math equation
        math_equation = self._extract_math_equation_from_element(const_elem)

        # Create XDF element
        element = XDFElement(
            element_type=ElementType.CONSTANT,
            xml_element=const_elem,
            unique_id=unique_id,
            title=title,
            original_address=address,
            math_equation=math_equation 
        )

        # Check if this is an axis object
        self._apply_axis_object_info(element, unique_id)

        logger.debug(f"Parsed constant: {title} at {address.hex}" +
                    (" [AXIS OBJECT]" if element.is_axis_object else ""))

        return element
    
    def _extract_math_equation_from_element(self, element: ET.Element) -> Optional[str]:
        """Extract math equation from any element."""
        try:
            math_element = element.find('.//MATH')
            if math_element is not None:
                return math_element.get('equation', '') or None
            return None
        except Exception:
            return None

    def _parse_flags(self) -> int:
        """Parse XDFFLAG elements with axis relationship awareness."""
        count = 0

        for flag_elem in self.xml_root.findall(f'.//{Config.XML_TAG_XDFFLAG}'):
            try:
                element = self._parse_flag_element(flag_elem)
                if element:
                    self.elements.append(element)
                    count += 1
            except Exception as e:
                logger.error(f"Error parsing flag {count}: {e}")
                continue

        return count

    def _parse_flag_element(self, flag_elem: ET.Element) -> Optional[XDFElement]:
        """Parse individual flag element."""
        # Extract title
        title = extract_clean_title(flag_elem)
        if not title:
            return None

        # Extract unique ID
        unique_id = flag_elem.get('uniqueid', '')
        if not unique_id:
            logger.warning(f"Flag '{title}' missing uniqueid")
            return None

        # Find address from embedded data
        address = self._extract_embedded_data_address(flag_elem)
        if not address:
            logger.debug(f"Skipping flag '{title}' with invalid address")
            return None


        # Extract math equation
        math_equation = self._extract_math_equation_from_element(flag_elem)

        # Create XDF element
        element = XDFElement(
            element_type=ElementType.FLAG,
            xml_element=flag_elem,
            unique_id=unique_id,
            title=title,
            original_address=address,
            math_equation=math_equation 
        )

        # Check if this is an axis object (unlikely for flags)
        self._apply_axis_object_info(element, unique_id)

        logger.debug(f"Parsed flag: {title} at {address.hex}" +
                    (" [AXIS OBJECT]" if element.is_axis_object else ""))

        return element

    def _extract_embedded_data_address(self, element: ET.Element) -> Optional[Address]:
        """Extract address from EMBEDDEDDATA element."""
        try:
            embedded_data = element.find('EMBEDDEDDATA')
            if embedded_data is None:
                return None

            address_str = embedded_data.get('mmedaddress')
            return parse_address_string(address_str)

        except Exception as e:
            logger.error(f"Error extracting embedded data address: {e}")
            return None

    def _get_element_size_bits(self, element: ET.Element) -> int:
        """Get element size in bits."""
        try:
            embedded_data = element.find('EMBEDDEDDATA')
            if embedded_data is not None:
                return safe_int_conversion(embedded_data.get('mmedelementsizebits'), 16)
            return 16  # Default
        except Exception:
            return 16  # Default

    def _find_axis_by_id(self, table_elem: ET.Element, axis_id: str) -> Optional[ET.Element]:
        """Find axis by ID within table element."""
        for axis in table_elem.findall(f'.//{Config.XML_TAG_XDFAXIS}'):
            if axis.get('id') == axis_id:
                return axis
        return None

    def _apply_axis_object_info(self, element: XDFElement, unique_id: str) -> None:
        """Apply axis object information from axis manager."""
        if unique_id in self.axis_manager.all_objects:
            axis_obj = self.axis_manager.all_objects[unique_id]
            element.is_axis_object = axis_obj.is_axis_object
            element.linked_by = axis_obj.linked_by.copy()

    def extract_axis_elements(self) -> List[AxisInfo]:
        """
        Extract all axis elements from parsed tables for migration.

        Returns:
            List of axis information objects
        """
        axis_elements = []

        for element in self.elements:
            if element.element_type != ElementType.TABLE:
                continue

            try:
                table_axes = self._extract_table_axes(element)
                axis_elements.extend(table_axes)
            except Exception as e:
                logger.error(f"Error extracting axes from {element.title}: {e}")

        logger.info(f"Extracted {len(axis_elements)} axis elements for migration")
        return axis_elements

    def _extract_table_axes(self, element: XDFElement) -> List[AxisInfo]:
        """Extract axis information from table element."""
        axes = []
        xml_element = element.xml_element

        for axis in xml_element.findall(Config.XML_TAG_XDFAXIS):
            try:
                axis_info = self._parse_axis_info(element, axis)
                if axis_info:
                    axes.append(axis_info)
            except Exception as e:
                logger.error(f"Error parsing axis in {element.title}: {e}")

        return axes

    def _parse_axis_info(self, parent_element: XDFElement, axis: ET.Element) -> Optional[AxisInfo]:
        """Parse axis information from XML axis element."""
        axis_id = axis.get('id', '')
        if not axis_id:
            return None

        embedded_data = axis.find('EMBEDDEDDATA')
        if embedded_data is None:
            logger.debug(f"No embedded data found for axis {axis_id} in {parent_element.title}")
            return None

        # Extract address
        address_str = embedded_data.get('mmedaddress', '')
        if not address_str:
            logger.debug(f"No address found for axis {axis_id} in {parent_element.title}")
            return None

        address = parse_address_string(address_str)
        if not address:
            logger.warning(f"Invalid address {address_str} for axis {axis_id} in {parent_element.title}")
            return None

        # Extract other parameters with better defaults
        element_bits = safe_int_conversion(embedded_data.get('mmedelementsizebits'), 8)
        col_count = safe_int_conversion(embedded_data.get('mmedcolcount'), 1)
        row_count = safe_int_conversion(embedded_data.get('mmedrowcount'), 1)
        
        # Handle stride_bits properly (can be negative)
        stride_str = embedded_data.get('mmedmajorstridebits', '0')
        try:
            stride_bits = int(stride_str)
            # Convert negative stride to positive for our calculations
            stride_bits = abs(stride_bits) if stride_bits != 0 else element_bits
        except ValueError:
            stride_bits = element_bits

        # Get math equation
        math_elem = axis.find('MATH')
        equation = 'X'  # Default
        if math_elem is not None:
            equation = math_elem.get('equation', 'X')
            if not equation:
                equation = 'X'

        logger.debug(f"Parsed axis {parent_element.title}.{axis_id}: "
                    f"addr={address.hex}, bits={element_bits}, count={max(col_count, row_count)}, "
                    f"stride={stride_bits}, eq='{equation}'")

        return AxisInfo(
            parent_element=parent_element,
            parent_title=parent_element.title,
            axis_id=axis_id,
            original_address=address,
            element_bits=element_bits,
            col_count=col_count,
            row_count=row_count,
            stride_bits=stride_bits,
            equation=equation,
            xml_axis=axis
        )

    def get_elements_by_type(self, element_type: ElementType) -> List[XDFElement]:
        """Get all elements of specified type."""
        return [elem for elem in self.elements if elem.element_type == element_type]

    def get_axis_objects(self) -> List[XDFElement]:
        """Get all elements that are axis objects."""
        return [elem for elem in self.elements if elem.is_axis_object]

    def get_migrated_elements(self) -> List[XDFElement]:
        """Get all successfully migrated elements."""
        return [elem for elem in self.elements if elem.is_migrated]

    def validate_parsed_elements(self) -> bool:
        """
        Validate all parsed elements.

        Returns:
            True if all elements are valid
        """
        all_valid = True

        for element in self.elements:
            # Basic validation
            if not element.title:
                element.add_validation_error("Empty title")
                all_valid = False

            if not element.unique_id:
                element.add_validation_error("Missing unique ID")
                all_valid = False

            if element.original_address.value < 0:
                element.add_validation_error("Invalid address")
                all_valid = False

        if not all_valid:
            logger.warning("Some elements failed validation")

        return all_valid
