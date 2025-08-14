"""
XDF Migration Tool Binary Analyzer

This module provides advanced binary analysis capabilities for pattern matching and data extraction.
"""

import logging
import struct
import re
from typing import List

from config import Config, ValidationRules
from exceptions import BinaryAnalysisError
from models import Address, Pattern, ElementType, SearchParameters, MatchCandidate
from utils import timing_decorator, calculate_proximity_bonus


logger = logging.getLogger(__name__)


class BinaryAnalyzer:
    """Advanced binary analyzer with comprehensive pattern matching and validation."""

    def __init__(self, binary_data: bytes):
        """
        Initialize binary analyzer.

        Args:
            binary_data: Binary data to analyze

        Raises:
            BinaryAnalysisError: If binary data is invalid
        """
        if not isinstance(binary_data, bytes):
            raise BinaryAnalysisError("Binary data must be bytes object")

        if len(binary_data) == 0:
            raise BinaryAnalysisError("Binary data cannot be empty")

        self._data = binary_data
        self._size = len(binary_data)

        logger.info(f"Binary analyzer initialized with {self._size:,} bytes")

    @property
    def size(self) -> int:
        """Get size of binary data."""
        return self._size

    def is_valid_address(self, address: Address, required_size: int = 1) -> bool:
        """
        Check if address is valid for reading specified size.

        Args:
            address: Address to check
            required_size: Required readable size

        Returns:
            True if address is valid
        """
        return (0 <= address.value < self._size and 
                address.value + required_size <= self._size)

    @timing_decorator
    def extract_pattern(self, address: Address, pattern_size: int, 
                       element_type: ElementType = ElementType.TABLE) -> Pattern:
        """
        Extract pattern from binary data at specified address.

        Args:
            address: Address to extract from
            pattern_size: Size of pattern to extract
            element_type: Type of element for context-specific extraction

        Returns:
            Pattern object

        Raises:
            BinaryAnalysisError: If pattern extraction fails
        """
        try:
            if not self.is_valid_address(address, pattern_size):
                logger.warning(f"Address {address.hex} out of bounds")
                return Pattern(b"", 0, element_type)

            # Adjust extraction size based on element type
            if element_type == ElementType.FLAG:
                # For flags, extract minimal context for better matching
                extract_size = min(Config.FLAG_PATTERN_SIZE, pattern_size)
            else:
                extract_size = min(pattern_size, self._size - address.value)

            if extract_size < 1:
                return Pattern(b"", 0, element_type)

            pattern_data = self._data[address.value:address.value + extract_size]
            pattern = Pattern(pattern_data, extract_size, element_type)

            logger.debug(f"Extracted pattern from {address.hex}: {pattern.hex_string}")
            return pattern

        except Exception as e:
            raise BinaryAnalysisError(f"Failed to extract pattern from {address.hex}: {e}")

    def extract_axis_data(self, address: Address, element_bits: int, count: int, 
                         stride_bits: int = 0) -> bytes:
        """
        Extract axis data considering element size and stride.

        Args:
            address: Starting address
            element_bits: Size of each element in bits
            count: Number of elements
            stride_bits: Stride between elements in bits

        Returns:
            Extracted axis data

        Raises:
            BinaryAnalysisError: If extraction fails
        """
        try:
            if not self.is_valid_address(address):
                logger.warning(f"Axis address {address.hex} out of bounds")
                return b""

            element_bytes = element_bits // 8
            stride_bytes = stride_bits // 8 if stride_bits > 0 else element_bytes

            if stride_bytes == element_bytes:
                # Contiguous data
                total_size = count * element_bytes
                end_addr = min(address.value + total_size, self._size)
                return self._data[address.value:end_addr]
            else:
                # Non-contiguous data with stride
                extracted = b""
                for i in range(count):
                    elem_addr = address.value + (i * stride_bytes)
                    if elem_addr + element_bytes > self._size:
                        break
                    extracted += self._data[elem_addr:elem_addr + element_bytes]
                return extracted

        except Exception as e:
            raise BinaryAnalysisError(f"Failed to extract axis data from {address.hex}: {e}")

    def extract_axis_physical_values(self, address: Address, element_bits: int, count: int, 
                                   equation: str, stride_bits: int = 0) -> List[float]:
        """
        Extract axis data and convert to physical values using math equation.

        Args:
            address: Starting address
            element_bits: Size of each element in bits
            count: Number of elements
            equation: Math equation for conversion
            stride_bits: Stride between elements

        Returns:
            List of physical values

        Raises:
            BinaryAnalysisError: If extraction or conversion fails
        """
        try:
            axis_data = self.extract_axis_data(address, element_bits, count, stride_bits)
            if not axis_data:
                return []

            element_bytes = element_bits // 8
            expected_data_size = count * element_bytes

            if len(axis_data) < expected_data_size:
                logger.warning(f"Insufficient axis data: got {len(axis_data)} bytes, expected {expected_data_size}")
                return []

            physical_values = []
            for i in range(count):
                start_idx = i * element_bytes
                end_idx = start_idx + element_bytes

                if end_idx > len(axis_data):
                    break

                element_data = axis_data[start_idx:end_idx]
                raw_value = self._bytes_to_int(element_data, element_bytes)
                physical_value = self._apply_math_equation(equation, raw_value)
                physical_values.append(physical_value)

            return physical_values

        except Exception as e:
            raise BinaryAnalysisError(f"Failed to extract axis physical values: {e}")

    def _bytes_to_int(self, data: bytes, element_bytes: int) -> int:
        """Convert bytes to integer based on element size."""
        if element_bytes == 1:
            return data[0]
        elif element_bytes == 2:
            return struct.unpack('<H', data)[0]  # Little-endian unsigned short
        elif element_bytes == 4:
            return struct.unpack('<I', data)[0]  # Little-endian unsigned int
        else:
            # For other sizes, interpret as little-endian
            return int.from_bytes(data, byteorder='little', signed=False)

    def _apply_math_equation(self, equation: str, raw_value: int) -> float:
        """Apply math equation to convert raw value to physical value."""
        try:
            equation = equation.strip()
            if not equation or equation.upper() == 'X':
                return float(raw_value)

            # Replace X with raw value (case insensitive)
            safe_equation = equation.replace('X', str(raw_value)).replace('x', str(raw_value))

            # Remove potentially dangerous characters
            safe_equation = re.sub(r'[^0-9+\-*/(). ]', '', safe_equation)

            # Evaluate equation safely
            result = eval(safe_equation, {'__builtins__': {}})
            return float(result)

        except Exception as e:
            logger.error(f"Error applying math equation '{equation}' to value {raw_value}: {e}")
            return float(raw_value)

    @timing_decorator
    def search_pattern(self, pattern: Pattern, search_params: SearchParameters) -> List[MatchCandidate]:
        """
        Search for pattern in binary data with comprehensive matching.

        Args:
            pattern: Pattern to search for
            search_params: Search parameters

        Returns:
            List of match candidates

        Raises:
            BinaryAnalysisError: If search fails
        """
        try:
            if pattern.is_empty():
                return []

            matches = []
            start, end = search_params.get_search_range(self._size, pattern.size)

            logger.debug(f"Searching pattern in range 0x{start:X} to 0x{end:X}")

            # Search for exact matches first
            for i in range(start, end + 1):
                if self._data[i:i + pattern.size] == pattern.data:
                    address = Address(i)
                    confidence = self.validate_element_data(address, pattern.element_type, pattern.size)

                    # Calculate proximity bonus if search center is specified
                    proximity_bonus = 0.0
                    if search_params.search_center:
                        proximity_bonus = calculate_proximity_bonus(
                            search_params.search_center, address)

                    candidate = MatchCandidate(address, confidence, proximity_bonus)
                    matches.append(candidate)

                    if len(matches) >= search_params.max_matches:
                        break

            # If no exact matches and it's a flag, try fuzzy matching
            if not matches and pattern.element_type == ElementType.FLAG and pattern.size == 1:
                flag_matches = self._search_flag_pattern_fuzzy(
                    pattern.data[0], start, end, search_params.max_matches // 2)
                matches.extend(flag_matches)

            # Sort by total score (confidence + proximity bonus)
            matches.sort(reverse=True)
            logger.debug(f"Found {len(matches)} pattern matches")

            return matches[:search_params.max_matches]

        except Exception as e:
            raise BinaryAnalysisError(f"Pattern search failed: {e}")

    def _search_flag_pattern_fuzzy(self, target_byte: int, start: int, end: int, 
                                  max_matches: int) -> List[MatchCandidate]:
        """Search for flag pattern with bit-level tolerance."""
        matches = []

        for i in range(start, min(end + 1, self._size)):
            byte_val = self._data[i]

            # Count different bits
            xor_result = target_byte ^ byte_val
            different_bits = bin(xor_result).count('1')

            if different_bits <= ValidationRules.FLAG_BIT_TOLERANCE:
                address = Address(i)
                # Lower confidence for fuzzy matches
                confidence = max(0.1, 0.5 - (different_bits * 0.1))
                candidate = MatchCandidate(address, confidence)
                matches.append(candidate)

                if len(matches) >= max_matches:
                    break

        return matches

    def validate_element_data(self, address: Address, element_type: ElementType, 
                            pattern_size: int, is_axis_object: bool = False) -> float:
        """
        Validate element data with type-specific logic and axis awareness.

        Args:
            address: Address to validate
            element_type: Type of element
            pattern_size: Size of pattern
            is_axis_object: Whether this is an axis object

        Returns:
            Confidence score (0.0 to 1.0+)
        """
        try:
            if not self.is_valid_address(address, pattern_size):
                return 0.0

            confidence = 0.0

            # Axis objects get slight confidence boost
            if is_axis_object:
                confidence += 0.1
                logger.debug(f"Axis object bonus: +0.1 confidence")

            if element_type == ElementType.FLAG:
                confidence += self._validate_flag_data(address)
            elif element_type == ElementType.CONSTANT:
                confidence += self._validate_constant_data(address)
            elif element_type == ElementType.TABLE:
                confidence += self._validate_table_data(address, pattern_size)

            return confidence

        except Exception:
            return 0.0

    def _validate_flag_data(self, address: Address) -> float:
        """Validate flag data pattern."""
        if not self.is_valid_address(address):
            return 0.0

        confidence = 0.0
        flag_byte = self._data[address.value]

        # Flags typically aren't 0x00 or 0xFF (unless intentional)
        if ValidationRules.FLAG_MIN_VALUE <= flag_byte <= ValidationRules.FLAG_MAX_VALUE:
            confidence += 0.4

        # Check surrounding bytes for context
        if (address.value > 0 and address.value + 1 < self._size):
            prev_byte = self._data[address.value - 1]
            next_byte = self._data[address.value + 1]

            # Flag bytes often in sequences or have patterns
            if prev_byte != flag_byte or next_byte != flag_byte:
                confidence += 0.3

        confidence += 0.3  # Base confidence for flags
        return confidence

    def _validate_constant_data(self, address: Address) -> float:
        """Validate constant data."""
        if not self.is_valid_address(address, 2):
            return 0.0

        confidence = 0.0

        # Read as 16-bit value
        value = struct.unpack('<H', self._data[address.value:address.value + 2])[0]

        # Check if value is in reasonable range
        min_val, max_val = ValidationRules.CONSTANT_REASONABLE_RANGE
        if min_val <= value <= max_val:
            confidence += 0.6

        # Check for non-zero value
        if value != 0:
            confidence += 0.2

        confidence += 0.2  # Base confidence
        return confidence

    def _validate_table_data(self, address: Address, pattern_size: int) -> float:
        """Validate table data pattern."""
        try:
            if not self.is_valid_address(address, pattern_size):
                return 0.0

            data = self._data[address.value:address.value + pattern_size]
            confidence = 0.0

            # Check for reasonable data patterns
            unique_values = len(set(data))
            if unique_values > ValidationRules.TABLE_MIN_DIVERSITY:
                confidence += 0.3

            # Check for non-zero data
            if any(b != 0 for b in data):
                confidence += 0.4

            # Check for reasonable byte distribution
            if len(data) >= 4:
                avg_val = sum(data) / len(data)
                if ValidationRules.TABLE_AVG_MIN < avg_val < ValidationRules.TABLE_AVG_MAX:
                    confidence += 0.3

            return confidence

        except Exception:
            return 0.0

    def search_axis_by_physical_values(self, target_values: List[float], element_bits: int, 
                                     equation: str, search_params: SearchParameters,
                                     stride_bits: int = 0) -> List[MatchCandidate]:
        """
        Search for axis locations based on physical values.

        Args:
            target_values: Target physical values to match
            element_bits: Size of each element in bits
            equation: Math equation for conversion
            search_params: Search parameters
            stride_bits: Stride between elements

        Returns:
            List of matching candidates

        Raises:
            BinaryAnalysisError: If search fails
        """
        try:
            if not target_values:
                return []

            element_bytes = element_bits // 8
            stride_bytes = stride_bits // 8 if stride_bits > 0 else element_bytes
            count = len(target_values)
            matches = []

            # Calculate search span
            total_span = (count - 1) * stride_bytes + element_bytes
            start, end = search_params.get_search_range(self._size, total_span)

            logger.debug(f"Searching for axis pattern: {count} values, "
                        f"element_bits={element_bits}, stride_bits={stride_bits}")

            search_step = element_bytes  # Search every element boundary

            for addr in range(start, end + 1, search_step):
                address = Address(addr)
                candidate_values = self.extract_axis_physical_values(
                    address, element_bits, count, equation, stride_bits)

                if len(candidate_values) != len(target_values):
                    continue

                # Calculate similarity
                if self._values_match(target_values, candidate_values, search_params.tolerance):
                    # Calculate confidence based on how well values match
                    confidence = self._calculate_values_similarity(target_values, candidate_values)

                    # Add proximity bonus
                    proximity_bonus = 0.0
                    if search_params.search_center:
                        proximity_bonus = calculate_proximity_bonus(
                            search_params.search_center, address)

                    candidate = MatchCandidate(address, confidence, proximity_bonus)
                    matches.append(candidate)

                    logger.debug(f"Found axis match at {address.hex}")

                    if len(matches) >= search_params.max_matches:
                        break

            matches.sort(reverse=True)
            logger.debug(f"Found {len(matches)} potential axis matches")
            return matches

        except Exception as e:
            raise BinaryAnalysisError(f"Axis physical values search failed: {e}")

    def _values_match(self, values1: List[float], values2: List[float], tolerance: float) -> bool:
        """Check if two lists of values match within tolerance."""
        if len(values1) != len(values2) or len(values1) == 0:
            return False

        total_diff = 0.0
        max_val = max(max(abs(v) for v in values1), max(abs(v) for v in values2), 1.0)

        for v1, v2 in zip(values1, values2):
            diff = abs(v1 - v2)
            total_diff += diff

        avg_diff = total_diff / len(values1)
        relative_diff = avg_diff / max_val

        return relative_diff <= tolerance

    def _calculate_values_similarity(self, values1: List[float], values2: List[float]) -> float:
        """Calculate similarity score between two value lists."""
        if not values1 or len(values1) != len(values2):
            return 0.0

        total_diff = 0.0
        max_val = max(max(abs(v) for v in values1), max(abs(v) for v in values2), 1.0)

        for v1, v2 in zip(values1, values2):
            diff = abs(v1 - v2) / max_val
            total_diff += diff

        avg_diff = total_diff / len(values1)
        return max(0.0, 1.0 - avg_diff)
