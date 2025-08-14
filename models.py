"""
XDF Migration Tool Data Models

This module contains all data models and structures used in the XDF migration process.
"""

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple
from enum import Enum


class ElementType(Enum):
    """Enumeration of XDF element types."""
    TABLE = 'table'
    CONSTANT = 'constant'
    FLAG = 'flag'
    AXIS = 'axis'


class AxisId(Enum):
    """Enumeration of axis identifiers."""
    X = 'x'
    Y = 'y'
    Z = 'z'


@dataclass(frozen=True)
class Address:
    """Immutable address representation."""
    value: int

    def __post_init__(self):
        if self.value < 0:
            raise ValueError(f"Address cannot be negative: {self.value}")

    @property
    def hex(self) -> str:
        """Get hexadecimal representation."""
        return f"0x{self.value:X}"

    def offset_from(self, other: 'Address') -> int:
        """Calculate offset from another address."""
        return self.value - other.value

    @classmethod
    def from_hex_string(cls, hex_string: str) -> 'Address':
        """Create address from hex string."""
        if not hex_string:
            raise ValueError("Address string cannot be empty")

        try:
            if hex_string.startswith(('0x', '0X')):
                value = int(hex_string, 16)
            else:
                # Try hex first, then decimal
                try:
                    value = int(hex_string, 16)
                except ValueError:
                    value = int(hex_string, 10)

            return cls(value)
        except ValueError as e:
            raise ValueError(f"Invalid address format: {hex_string}") from e


@dataclass
class Pattern:
    """Binary pattern for matching."""
    data: bytes
    size: int
    element_type: ElementType

    def __post_init__(self):
        if len(self.data) != self.size:
            raise ValueError(f"Pattern data length {len(self.data)} != size {self.size}")

    @property
    def hex_string(self) -> str:
        """Get hex representation of pattern."""
        return self.data.hex().upper()

    def is_empty(self) -> bool:
        """Check if pattern is empty."""
        return self.size == 0 or len(self.data) == 0


@dataclass
class MatchCandidate:
    """A potential match for migration."""
    address: Address
    confidence: float
    proximity_bonus: float = 0.0

    @property
    def total_score(self) -> float:
        """Get total matching score."""
        return self.confidence + self.proximity_bonus

    def __lt__(self, other: 'MatchCandidate') -> bool:
        """Enable sorting by total score."""
        return self.total_score < other.total_score


@dataclass
class AxisLinkInfo:
    """Information about an axis link within a main object."""
    axis_id: str
    original_address: Address
    linked_object_id: str
    linked_object_title: str
    embedinfo_type: str
    new_address: Optional[Address] = None

    @property
    def is_migrated(self) -> bool:
        """Check if axis has been migrated."""
        return self.new_address is not None

    def get_migration_offset(self) -> Optional[int]:
        """Get migration offset if migrated."""
        if self.new_address:
            return self.new_address.offset_from(self.original_address)
        return None


@dataclass
class ObjectLinkRelationship:
    """Complete relationship information for a main object."""
    main_id: str
    main_title: str
    axes: Dict[str, AxisLinkInfo] = field(default_factory=dict)

    def add_axis_link(self, axis_link: AxisLinkInfo) -> None:
        """Add an axis link to this relationship."""
        self.axes[axis_link.axis_id] = axis_link

    def get_migrated_axes(self) -> List[AxisLinkInfo]:
        """Get list of successfully migrated axes."""
        return [axis for axis in self.axes.values() if axis.is_migrated]

    @property
    def migration_success_rate(self) -> float:
        """Calculate migration success rate for this relationship."""
        if not self.axes:
            return 0.0
        return len(self.get_migrated_axes()) / len(self.axes)


@dataclass
class XDFElement:
    """Enhanced XDF element with comprehensive migration support."""
    element_type: ElementType
    xml_element: ET.Element
    unique_id: str
    title: str
    original_address: Address
    pattern: Optional[Pattern] = None
    math_equation: Optional[str] = None 

    # Migration results
    new_address: Optional[Address] = None
    confidence_score: float = 0.0
    match_candidates: List[MatchCandidate] = field(default_factory=list)

    # Axis linking information
    is_axis_object: bool = False
    linked_by: Set[str] = field(default_factory=set)

    # Validation results
    validation_errors: List[str] = field(default_factory=list)

    @property
    def is_migrated(self) -> bool:
        """Check if element has been successfully migrated."""
        return self.new_address is not None

    def get_migration_offset(self) -> Optional[int]:
        """Get migration offset if migrated."""
        if self.new_address:
            return self.new_address.offset_from(self.original_address)
        return None

    def add_match_candidate(self, address: Address, confidence: float, proximity_bonus: float = 0.0) -> None:
        """Add a match candidate."""
        candidate = MatchCandidate(address, confidence, proximity_bonus)
        self.match_candidates.append(candidate)

    def get_best_candidate(self) -> Optional[MatchCandidate]:
        """Get the best match candidate by score."""
        if not self.match_candidates:
            return None
        return max(self.match_candidates, key=lambda c: c.total_score)

    def set_migration_result(self, new_address: Address, confidence: float) -> None:
        """Set the migration result."""
        self.new_address = new_address
        self.confidence_score = confidence

    def add_validation_error(self, error: str) -> None:
        """Add a validation error."""
        self.validation_errors.append(error)

    @property
    def is_valid(self) -> bool:
        """Check if element passed validation."""
        return len(self.validation_errors) == 0


@dataclass
class AxisInfo:
    """Information about an axis element for migration."""
    parent_element: XDFElement
    parent_title: str
    axis_id: str
    original_address: Address
    element_bits: int
    col_count: int = 1
    row_count: int = 1
    stride_bits: int = 0
    equation: str = 'X'
    xml_axis: Optional[ET.Element] = None
    new_address: Optional[Address] = None

    @property
    def count(self) -> int:
        """Get total element count."""
        return max(self.col_count, self.row_count)

    @property
    def is_migrated(self) -> bool:
        """Check if axis has been migrated."""
        return self.new_address is not None

    @property
    def display_name(self) -> str:
        """Get display name for logging."""
        return f"{self.parent_title}.{self.axis_id}"


@dataclass
class MigrationStats:
    """Statistics for migration operation."""
    total_elements: int = 0
    successful_migrations: int = 0
    axis_objects_migrated: int = 0
    total_axes: int = 0
    successful_axis_migrations: int = 0

    @property
    def success_rate(self) -> float:
        """Calculate overall success rate."""
        if self.total_elements == 0:
            return 0.0
        return (self.successful_migrations / self.total_elements) * 100

    @property
    def axis_success_rate(self) -> float:
        """Calculate axis migration success rate."""
        if self.total_axes == 0:
            return 0.0
        return (self.successful_axis_migrations / self.total_axes) * 100


@dataclass
class SearchParameters:
    """Parameters for binary search operations."""
    search_center: Optional[Address] = None
    search_radius: int = 0x8000
    max_matches: int = 20
    tolerance: float = 0.1

    def get_search_range(self, binary_size: int, pattern_size: int) -> Tuple[int, int]:
        """Calculate search range bounds."""
        if self.search_center:
            start = max(0, self.search_center.value - self.search_radius)
            end = min(binary_size - pattern_size, self.search_center.value + self.search_radius)
        else:
            start = 0
            end = binary_size - pattern_size

        return start, end
