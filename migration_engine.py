"""
XDF Migration Tool Engine

This module provides the main migration engine that orchestrates the entire migration process.
"""

import logging
from pathlib import Path
from typing import List, Optional, Dict

from config import Config, LogMessages
from exceptions import XDFMigrationError, FileError
from models import (XDFElement, AxisInfo, MigrationStats, SearchParameters, 
                   Pattern, ElementType, Address, MatchCandidate)
from utils import (validate_file_exists, setup_logging, timing_decorator, 
                  format_migration_summary, calculate_proximity_bonus)
from binary_analyzer import BinaryAnalyzer
from xdf_parser import XDFParser
from xml_generator import XMLGenerator


logger = logging.getLogger(__name__)


class MigrationEngine:
    """Main migration engine that orchestrates the entire XDF migration process."""

    def __init__(self):
        """Initialize migration engine."""
        self.parser: Optional[XDFParser] = None
        self.source_analyzer: Optional[BinaryAnalyzer] = None
        self.target_analyzer: Optional[BinaryAnalyzer] = None
        self.xml_generator: Optional[XMLGenerator] = None
        self.stats = MigrationStats()

        logger.info("Migration Engine initialized")

    @timing_decorator
    def load_files(self, xdf_path: str, source_bin_path: str, target_bin_path: str) -> bool:
        """
        Load all required files for migration.

        Args:
            xdf_path: Path to XDF file
            source_bin_path: Path to source binary file
            target_bin_path: Path to target binary file

        Returns:
            True if all files loaded successfully

        Raises:
            FileError: If any file cannot be loaded
        """
        try:
            logger.info(LogMessages.MIGRATION_START.format(version="5.0"))
            logger.info(f"XDF file: {xdf_path}")
            logger.info(f"Source binary: {source_bin_path}")
            logger.info(f"Target binary: {target_bin_path}")

            # Load and parse XDF file
            self.parser = XDFParser()
            if not self.parser.parse_xdf_file(xdf_path):
                raise FileError("Failed to parse XDF file")

            # Load binary files
            self._load_binary_files(source_bin_path, target_bin_path)

            # Initialize XML generator
            self.xml_generator = XMLGenerator(self.parser)

            logger.info(LogMessages.FILES_LOADED.format(
                xdf=xdf_path, source=source_bin_path, target=target_bin_path))

            return True

        except Exception as e:
            raise FileError(f"Failed to load files: {e}") from e

    def _load_binary_files(self, source_path: str, target_path: str) -> None:
        """Load source and target binary files."""
        # Load source binary
        source_file = validate_file_exists(source_path)
        with open(source_file, 'rb') as f:
            source_data = f.read()

        self.source_analyzer = BinaryAnalyzer(source_data)
        logger.info(f"Source binary loaded: {len(source_data):,} bytes")

        # Load target binary
        target_file = validate_file_exists(target_path)
        with open(target_file, 'rb') as f:
            target_data = f.read()

        self.target_analyzer = BinaryAnalyzer(target_data)
        logger.info(f"Target binary loaded: {len(target_data):,} bytes")

    @timing_decorator
    def execute_migration(self) -> bool:
        """
        Execute the complete migration process.

        Returns:
            True if migration successful

        Raises:
            XDFMigrationError: If migration fails
        """
        try:
            if not self._validate_prerequisites():
                return False

            logger.info("\n=== STARTING COMPREHENSIVE MIGRATION PROCESS ===")

            # Phase 1: Migrate main elements (tables, constants, flags)
            main_migration_success = self._migrate_main_elements()

            # Phase 2: Migrate axis elements
            axis_migration_success = self._migrate_axis_elements()

            # Phase 3: Update axis linking relationships
            self._update_axis_relationships()

            # Update final statistics
            self._finalize_statistics()

            success = main_migration_success or axis_migration_success

            if success:
                logger.info("\n🎉 MIGRATION COMPLETED SUCCESSFULLY! 🎉")
                self._print_migration_summary()
            else:
                logger.error("\n❌ MIGRATION FAILED")

            return success

        except Exception as e:
            raise XDFMigrationError(f"Migration execution failed: {e}") from e

    def _validate_prerequisites(self) -> bool:
        """Validate that all prerequisites are met."""
        if not self.parser:
            logger.error("XDF parser not initialized")
            return False

        if not self.source_analyzer:
            logger.error("Source binary analyzer not initialized")
            return False

        if not self.target_analyzer:
            logger.error("Target binary analyzer not initialized")
            return False

        if not self.parser.elements:
            logger.error("No elements parsed from XDF")
            return False

        return True

    @timing_decorator
    def _migrate_main_elements(self) -> bool:
        """Migrate main elements (tables, constants, flags)."""
        logger.info("\n=== MIGRATING MAIN ELEMENTS ===")

        elements = self.parser.elements
        successful_migrations = 0
        axis_objects_migrated = 0

        for i, element in enumerate(elements, 1):
            logger.info(f"\n[{i}/{len(elements)}] " + 
                       LogMessages.ELEMENT_PROCESSED.format(
                           type=element.element_type.value,
                           title=element.title,
                           address=element.original_address.value))

            if element.is_axis_object:
                logger.info(f"🔗 AXIS OBJECT - Referenced by: {element.linked_by}")

            # Migrate individual element
            if self._migrate_single_element(element):
                successful_migrations += 1
                if element.is_axis_object:
                    axis_objects_migrated += 1
                    logger.info("🔗 AXIS OBJECT SUCCESSFULLY MIGRATED")
            else:
                if element.is_axis_object:
                    logger.error("🚨 AXIS OBJECT MIGRATION FAILED - This may break references!")

        # Update statistics
        self.stats.total_elements = len(elements)
        self.stats.successful_migrations = successful_migrations
        self.stats.axis_objects_migrated = axis_objects_migrated

        logger.info(f"\nMain elements migration: {successful_migrations}/{len(elements)} successful")
        return successful_migrations > 0

    def _migrate_single_element(self, element: XDFElement) -> bool:
        """Migrate a single element."""
        try:
            # Extract pattern from source binary
            pattern = self._extract_element_pattern(element)
            if pattern.is_empty():
                logger.warning("❌ Could not extract pattern, skipping...")
                return False

            element.pattern = pattern
            logger.info(f"Pattern extracted: {pattern.hex_string}")

            # Search for matches in target binary
            candidates = self._find_migration_candidates(element, pattern)
            if not candidates:
                logger.warning("❌ No matches found")
                return False

            logger.info(f"Found {len(candidates)} potential matches")

            # Select best candidate
            best_candidate = self._select_best_candidate(element, candidates)
            if not best_candidate:
                logger.warning("❌ No suitable match found")
                return False

            # Apply migration
            element.set_migration_result(best_candidate.address, best_candidate.total_score)

            offset = element.get_migration_offset()
            logger.info(LogMessages.MIGRATION_SUCCESS.format(
                new_address=element.new_address.value,
                offset=offset))
            logger.info(f"Confidence: {element.confidence_score:.3f}")

            return True

        except Exception as e:
            logger.error(f"Error migrating element {element.title}: {e}")
            return False

    def _extract_element_pattern(self, element: XDFElement) -> Pattern:
        """Extract pattern for element from source binary."""
        # Calculate appropriate pattern size
        if element.element_type == ElementType.FLAG:
            pattern_size = Config.FLAG_PATTERN_SIZE
        else:
            # For tables and constants, calculate based on element data
            pattern_size = self._calculate_element_pattern_size(element)

        return self.source_analyzer.extract_pattern(
            element.original_address, 
            pattern_size, 
            element.element_type
        )

    def _calculate_element_pattern_size(self, element: XDFElement) -> int:
        """Calculate appropriate pattern size for element."""
        if element.element_type == ElementType.TABLE:
            # For tables, try to get size from XML
            return self._calculate_table_pattern_size_from_xml(element)
        elif element.element_type == ElementType.CONSTANT:
            # For constants, use smaller pattern
            return min(8, Config.DEFAULT_PATTERN_SIZE)
        else:
            return Config.DEFAULT_PATTERN_SIZE

    def _calculate_table_pattern_size_from_xml(self, element: XDFElement) -> int:
        """Calculate table pattern size from XML data."""
        try:
            xml_element = element.xml_element

            # Find Z-axis for dimensions
            z_axis = None
            for axis in xml_element.findall(f'.//{Config.XML_TAG_XDFAXIS}'):
                if axis.get('id') == 'z':
                    z_axis = axis
                    break

            if z_axis is None:
                return Config.DEFAULT_PATTERN_SIZE

            embedded_data = z_axis.find('EMBEDDEDDATA')
            if embedded_data is None:
                return Config.DEFAULT_PATTERN_SIZE

            # Extract dimensions
            rows = int(embedded_data.get('mmedrowcount', '1'))
            cols = int(embedded_data.get('mmedcolcount', '1'))
            element_bits = int(embedded_data.get('mmedelementsizebits', '16'))

            # Calculate total size
            total_elements = rows * cols
            bytes_per_element = element_bits // 8
            total_size = total_elements * bytes_per_element

            # Return reasonable pattern size
            return max(Config.MIN_PATTERN_SIZE, 
                      min(Config.MAX_PATTERN_SIZE, total_size))

        except Exception:
            return Config.DEFAULT_PATTERN_SIZE

    def _find_migration_candidates(self, element: XDFElement, pattern: Pattern) -> List:
        """Find migration candidates for element."""
        # Create search parameters
        search_params = SearchParameters(
            search_center=element.original_address,
            search_radius=Config.DEFAULT_SEARCH_RADIUS,
            max_matches=Config.MAX_PATTERN_MATCHES
        )

        # Search in target binary
        candidates = self.target_analyzer.search_pattern(pattern, search_params)

        # If no matches found nearby, expand search
        if not candidates:
            search_params.search_radius = Config.EXTENDED_SEARCH_RADIUS
            candidates = self.target_analyzer.search_pattern(pattern, search_params)

        # NEW: If still no matches and element has math equation, try fuzzy matching
        if not candidates and hasattr(element, 'math_equation') and element.math_equation:
            logger.info("🔍 Attempting fuzzy matching using math equation...")
            candidates = self._find_fuzzy_math_candidates(element, pattern, search_params)

        # Store candidates in element
        for candidate in candidates:
            element.add_match_candidate(
                candidate.address, 
                candidate.confidence, 
                candidate.proximity_bonus
            )

        return candidates

    def _find_fuzzy_math_candidates(self, element: XDFElement, original_pattern: Pattern, 
                                search_params: SearchParameters) -> List:
        """Find candidates using math equation-based fuzzy matching."""
        try:
            # Extract math equation from element
            math_equation = element.math_equation  # e.g., "X * 0.250000"
            
            # Convert original pattern to physical values using math equation
            original_physical_values = self._pattern_to_physical_values(
                original_pattern.data, math_equation)
            
            logger.info(f"Original physical values: {original_physical_values[:5]}...")  # Show first 5
            
            # Search for similar physical value patterns in target binary
            candidates = self._search_by_physical_values(
                original_physical_values, math_equation, search_params, element)
            
            logger.info(f"Found {len(candidates)} fuzzy math candidates")
            return candidates
            
        except Exception as e:
            logger.error(f"Error in fuzzy math matching: {e}")
            return []

    def _pattern_to_physical_values(self, pattern_data: bytes, math_equation: str) -> List[float]:
        """Convert binary pattern to physical values using math equation."""
        physical_values = []
        
        # Assume 16-bit values (adjust based on your element size)
        for i in range(0, len(pattern_data), 2):
            if i + 1 < len(pattern_data):
                # Convert 2 bytes to 16-bit integer (little endian)
                raw_value = int.from_bytes(pattern_data[i:i+2], byteorder='little')
                
                # Apply math equation
                physical_value = self._apply_math_equation(math_equation, raw_value)
                physical_values.append(physical_value)
        
        return physical_values

    def _apply_math_equation(self, equation: str, raw_value: int) -> float:
        """Apply math equation to convert raw value to physical value."""
        try:
            # Replace X with actual value and evaluate
            # e.g., "X * 0.250000" becomes "1234 * 0.250000"
            expression = equation.replace('X', str(raw_value))
            return eval(expression)
        except Exception:
            return float(raw_value)  # Fallback

    def _search_by_physical_values(self, target_physical_values: List[float], 
                                math_equation: str, search_params: SearchParameters,
                                element: XDFElement) -> List:
        """Search target binary for patterns with similar physical values."""
        candidates = []
        pattern_size = len(target_physical_values) * 2  # Assume 16-bit values
        
        start, end = search_params.get_search_range(self.target_analyzer._size, pattern_size)
        
        # Define similarity threshold (e.g., within 5% of original values)
        similarity_threshold = 0.05  # 5%
        
        for address in range(start, end, 2):  # Step by 2 for 16-bit alignment
            if address + pattern_size > self.target_analyzer._size:
                break
                
            # Extract candidate pattern
            candidate_data = self.target_analyzer._data[address:address + pattern_size]
            if len(candidate_data) < pattern_size:
                continue
                
            # Convert candidate to physical values
            candidate_physical = self._pattern_to_physical_values(candidate_data, math_equation)
            
            # Calculate similarity score
            similarity = self._calculate_physical_similarity(
                target_physical_values, candidate_physical, similarity_threshold)
            
            if similarity > 0.7:  # 70% similarity threshold
                candidate_address = Address(address)
                confidence = similarity * 0.8  # Slightly lower confidence for fuzzy matches
                
                # Calculate proximity bonus
                proximity_bonus = 0.0
                if search_params.search_center:
                    proximity_bonus = calculate_proximity_bonus(
                        search_params.search_center, candidate_address)
                
                candidate = MatchCandidate(candidate_address, confidence, proximity_bonus)
                candidates.append(candidate)
                
                logger.info(f"Fuzzy match at 0x{address:X} with {similarity:.1%} similarity")
        
        # Sort by total score and limit results
        candidates.sort(key=lambda c: c.total_score, reverse=True)
        return candidates[:search_params.max_matches]

    def _calculate_physical_similarity(self, values1: List[float], values2: List[float], 
                                    threshold: float) -> float:
        """Calculate similarity between two lists of physical values."""
        if len(values1) != len(values2):
            return 0.0
        
        matches = 0
        total = len(values1)
        
        for v1, v2 in zip(values1, values2):
            if v1 == 0 and v2 == 0:
                matches += 1
            elif v1 != 0:
                relative_diff = abs(v1 - v2) / abs(v1)
                if relative_diff <= threshold:
                    matches += 1
            elif abs(v1 - v2) <= 1.0:  # Absolute threshold for small values
                matches += 1
        
        return matches / total
    


    def _select_best_candidate(self, element: XDFElement, candidates: List) -> Optional:
        """Select the best migration candidate."""
        if not candidates:
            return None

        # Get confidence threshold for element type
        threshold = Config.get_confidence_threshold(
            element.element_type.value, 
            element.is_axis_object
        )

        # Find best candidate above threshold
        best_candidate = max(candidates, key=lambda c: c.total_score)

        if best_candidate.total_score >= threshold:
            return best_candidate

        logger.warning(f"Best candidate score {best_candidate.total_score:.3f} below threshold {threshold}")
        return None
    
    def _print_axis_migration_summary(self, axis_elements: List[AxisInfo]) -> None:
        """Print detailed axis migration summary."""
        logger.info(f"\n=== AXIS MIGRATION DETAILED SUMMARY ===")
        
        successful = [a for a in axis_elements if a.is_migrated]
        failed = [a for a in axis_elements if not a.is_migrated]
        
        logger.info(f"Total axes processed: {len(axis_elements)}")
        logger.info(f"Successfully migrated: {len(successful)}")
        logger.info(f"Failed migrations: {len(failed)}")
        
        if successful:
            logger.info(f"\n✅ SUCCESSFUL MIGRATIONS:")
            for axis in successful:
                offset = axis.new_address.offset_from(axis.original_address)
                logger.info(f"  {axis.display_name}: {axis.original_address.hex} -> {axis.new_address.hex} (offset: {offset:+d})")
        
        if failed:
            logger.info(f"\n❌ FAILED MIGRATIONS:")
            for axis in failed:
                logger.info(f"  {axis.display_name}: {axis.original_address.hex} (no match found)")

    @timing_decorator
    def _migrate_axis_elements(self) -> bool:
        """Migrate axis elements using pattern-based matching."""
        logger.info("\n=== MIGRATING AXIS ELEMENTS ===")

        # Extract axis elements from parsed tables
        axis_elements = self.parser.extract_axis_elements()

        if not axis_elements:
            logger.info("No axis elements found for migration")
            return True

        logger.info(f"Found {len(axis_elements)} axis elements to migrate")

        successful_migrations = 0

        for i, axis_info in enumerate(axis_elements, 1):
            logger.info(f"\n[{i}/{len(axis_elements)}] Processing axis: {axis_info.display_name}")
            logger.info(f"Original address: {axis_info.original_address.hex}")

            if self._migrate_single_axis(axis_info):
                successful_migrations += 1

        # Update statistics
        self.stats.total_axes = len(axis_elements)
        self.stats.successful_axis_migrations = successful_migrations

        # Pass migrated axes to XML generator
        if self.xml_generator:
            self.xml_generator.set_migrated_axes(axis_elements)

        # Print axis detailed summary
        self._print_axis_migration_summary(axis_elements)
        return successful_migrations > 0

    def _migrate_single_axis(self, axis_info: AxisInfo) -> bool:
        """Migrate a single axis element with improved matching."""
        try:
            logger.info(f"Migrating axis: {axis_info.display_name}")
            logger.info(f"  Address: {axis_info.original_address.hex}")
            logger.info(f"  Element bits: {axis_info.element_bits}")
            logger.info(f"  Count: {axis_info.count}")
            logger.info(f"  Equation: {axis_info.equation}")

            # Try physical value matching first if equation is not trivial
            if axis_info.equation and axis_info.equation.strip().upper() not in ['X', '']:
                if self._try_physical_value_matching(axis_info):
                    return True
                    
            # Fall back to pattern matching
            return self._try_pattern_matching(axis_info)

        except Exception as e:
            logger.error(f"Error migrating axis {axis_info.display_name}: {e}")
            return False

    def _try_physical_value_matching(self, axis_info: AxisInfo) -> bool:
        """Try to match axis using physical values."""
        try:
            logger.info(f"Attempting physical value matching for {axis_info.display_name}")
            
            # Extract physical values from source
            source_values = self.source_analyzer.extract_axis_physical_values(
                axis_info.original_address,
                axis_info.element_bits,
                axis_info.count,
                axis_info.equation,
                axis_info.stride_bits
            )
            
            if not source_values:
                logger.warning("Could not extract source physical values")
                return False
                
            logger.info(f"Source physical values: {source_values[:5]}..." if len(source_values) > 5 else f"Source physical values: {source_values}")
            
            # Search for matching physical values in target
            search_params = SearchParameters(
                search_center=axis_info.original_address,
                search_radius=Config.DEFAULT_SEARCH_RADIUS // 2,
                max_matches=10,
                tolerance=0.1  # 10% tolerance
            )
            
            candidates = self.target_analyzer.search_axis_by_physical_values(
                source_values,
                axis_info.element_bits,
                axis_info.equation,
                search_params,
                axis_info.stride_bits
            )
            
            if candidates:
                best_candidate = max(candidates, key=lambda c: c.total_score)
                if best_candidate.total_score >= 0.6:  # Lower threshold for physical matching
                    axis_info.new_address = best_candidate.address
                    offset = axis_info.new_address.offset_from(axis_info.original_address)
                    
                    logger.info(f"✅ Physical match found: {axis_info.new_address.hex} (offset: {offset:+d})")
                    logger.info(f"Physical match confidence: {best_candidate.total_score:.3f}")
                    return True
            
            return False
            
        except Exception as e:
            logger.error(f"Error in physical value matching: {e}")
            return False

    def _try_pattern_matching(self, axis_info: AxisInfo) -> bool:
        """Try to match axis using pattern matching."""
        try:
            logger.info(f"Attempting pattern matching for {axis_info.display_name}")
            
            # Calculate pattern size for axis
            pattern_size = self._calculate_axis_pattern_size(axis_info)

            # Extract pattern from source binary
            pattern = self.source_analyzer.extract_pattern(
                axis_info.original_address,
                pattern_size,
                ElementType.AXIS
            )

            if pattern.is_empty():
                logger.info("❌ Failed to extract pattern")
                return False

            logger.info(f"Pattern extracted: {pattern.hex_string}")

            # Search for matches
            search_params = SearchParameters(
                search_center=axis_info.original_address,
                search_radius=Config.DEFAULT_SEARCH_RADIUS // 2,
                max_matches=Config.MAX_PATTERN_MATCHES
            )

            candidates = self.target_analyzer.search_pattern(pattern, search_params)

            # Expand search if needed
            if not candidates:
                search_params.search_radius = Config.EXTENDED_SEARCH_RADIUS // 2
                candidates = self.target_analyzer.search_pattern(pattern, search_params)

            if not candidates:
                logger.info("❌ No pattern matches found")
                return False

            logger.info(f"Found {len(candidates)} potential pattern matches")

            # Select best candidate (lower threshold for axes)
            best_candidate = max(candidates, key=lambda c: c.total_score)

            if best_candidate.total_score >= 0.3:  # Lower threshold for pattern matching
                axis_info.new_address = best_candidate.address
                offset = axis_info.new_address.offset_from(axis_info.original_address)

                logger.info(f"✅ Pattern match found: {axis_info.new_address.hex} (offset: {offset:+d})")
                logger.info(f"Pattern match confidence: {best_candidate.total_score:.3f}")
                return True
            else:
                logger.info(f"❌ No suitable pattern match (best score: {best_candidate.total_score:.3f})")
                return False
                
        except Exception as e:
            logger.error(f"Error in pattern matching: {e}")
            return False

    def _calculate_axis_pattern_size(self, axis_info: AxisInfo) -> int:
        """Calculate appropriate pattern size for axis data."""
        element_bytes = axis_info.element_bits // 8
        total_size = axis_info.count * element_bytes
        return max(Config.MIN_PATTERN_SIZE, min(Config.MAX_PATTERN_SIZE, total_size))

    def _update_axis_relationships(self) -> None:
        """Update axis linking relationships after migration."""
        logger.info("\n=== UPDATING AXIS RELATIONSHIPS ===")

        try:
            # Update axis links using migrated elements
            migrated_elements = self.parser.get_migrated_elements()
            self.parser.axis_manager.update_axis_links_after_migration(migrated_elements)

        except Exception as e:
            logger.error(f"Error updating axis relationships: {e}")

    def _finalize_statistics(self) -> None:
        """Finalize migration statistics."""
        self.stats.total_elements = len(self.parser.elements)
        self.stats.successful_migrations = len(self.parser.get_migrated_elements())
        self.stats.axis_objects_migrated = len([e for e in self.parser.get_migrated_elements() 
                                              if e.is_axis_object])

    def _print_migration_summary(self) -> None:
        """Print comprehensive migration summary."""
        logger.info("\n" + format_migration_summary(self.stats))
        self.parser.axis_manager.print_relationship_summary()

    @timing_decorator
    def generate_output_xdf(self, output_path: str) -> bool:
        """
        Generate the output XDF file with all migrations applied.

        Args:
            output_path: Path for output XDF file

        Returns:
            True if generation successful

        Raises:
            XDFMigrationError: If generation fails
        """
        try:
            if not self.xml_generator:
                raise XDFMigrationError("XML generator not initialized")

            logger.info(f"\nGenerating output XDF: {output_path}")

            success = self.xml_generator.generate_migrated_xdf(output_path)

            if success:
                logger.info(f"✅ XDF generated successfully: {output_path}")
            else:
                logger.error(f"❌ Failed to generate XDF: {output_path}")

            return success

        except Exception as e:
            raise XDFMigrationError(f"Failed to generate output XDF: {e}") from e

    def get_migration_report(self) -> Dict:
        """
        Get comprehensive migration report.

        Returns:
            Dictionary containing migration report data
        """
        migrated_elements = self.parser.get_migrated_elements() if self.parser else []

        return {
            'statistics': {
                'total_elements': self.stats.total_elements,
                'successful_migrations': self.stats.successful_migrations,
                'success_rate': self.stats.success_rate,
                'axis_objects_migrated': self.stats.axis_objects_migrated,
                'total_axes': self.stats.total_axes,
                'successful_axis_migrations': self.stats.successful_axis_migrations,
                'axis_success_rate': self.stats.axis_success_rate
            },
            'migrated_elements': [
                {
                    'title': elem.title,
                    'type': elem.element_type.value,
                    'original_address': elem.original_address.hex,
                    'new_address': elem.new_address.hex if elem.new_address else None,
                    'offset': elem.get_migration_offset(),
                    'confidence': elem.confidence_score,
                    'is_axis_object': elem.is_axis_object
                }
                for elem in migrated_elements
            ],
            'relationships': len(self.parser.axis_manager.relationships) if self.parser else 0
        }


def migrate_xdf(source_xdf: str, source_bin: str, target_bin: str, output_xdf: str) -> bool:
    """
    High-level function to perform complete XDF migration.

    Args:
        source_xdf: Path to source XDF file
        source_bin: Path to source binary file  
        target_bin: Path to target binary file
        output_xdf: Path for output XDF file

    Returns:
        True if migration successful

    Raises:
        XDFMigrationError: If migration fails
    """
    try:
        # Setup logging
        setup_logging()

        # Create and run migration engine
        engine = MigrationEngine()

        # Load files
        if not engine.load_files(source_xdf, source_bin, target_bin):
            return False

        # Execute migration
        if not engine.execute_migration():
            return False

        # Generate output
        if not engine.generate_output_xdf(output_xdf):
            return False

        logger.info(f"\n🎉 COMPLETE MIGRATION SUCCESS! 🎉")
        logger.info(f"Output saved: {output_xdf}")

        return True

    except Exception as e:
        logger.error(f"Migration failed: {e}")
        return False
