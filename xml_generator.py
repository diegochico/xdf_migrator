"""
XDF Migration Tool XML Generator

This module generates the output XDF file with all migration updates applied.
"""

import logging
import copy
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Optional, List

from config import Config
from exceptions import XDFMigrationError
from models import XDFElement, AxisInfo, ElementType
from utils import timing_decorator, extract_clean_title, create_xpath_for_element


logger = logging.getLogger(__name__)


class XMLGenerator:
    """Generates output XDF files with migration updates applied."""

    def __init__(self, parser):
        """
        Initialize XML generator.

        Args:
            parser: XDFParser instance with parsed data
        """
        self.parser = parser
        self._migrated_axes: List[AxisInfo] = []

        logger.info("XML Generator initialized")

    @timing_decorator
    def generate_migrated_xdf(self, output_path: str) -> bool:
        """
        Generate XDF file with all migration updates applied.

        Args:
            output_path: Path for output XDF file

        Returns:
            True if generation successful

        Raises:
            XDFMigrationError: If generation fails
        """
        try:
            logger.info(f"Generating migrated XDF: {output_path}")

            # Create new XML tree by deep copying original structure
            new_root = copy.deepcopy(self.parser.xml_root)

            # Update header information
            self._update_xdf_header(new_root)

            # Update migrated element addresses
            migrated_count = self._update_migrated_elements(new_root)

            # Update axis addresses within tables
            axis_updates = self._update_axis_addresses(new_root)

            # Apply axis link relationship updates
            link_updates = self.parser.axis_manager.apply_axis_link_updates_to_xml(new_root)

            # Write the XML file
            self._write_xml_file(new_root, output_path)

            logger.info(f"✅ XDF generated successfully")
            logger.info(f"Elements updated: {migrated_count}")
            logger.info(f"Axis addresses updated: {axis_updates}")
            logger.info(f"Axis links updated: {link_updates}")
            logger.info(f"File saved: {output_path}")

            return True

        except Exception as e:
            raise XDFMigrationError(f"Failed to generate XDF: {e}") from e

    def _update_xdf_header(self, root: ET.Element) -> None:
        """Update XDF header with migration information."""
        try:
            header = root.find('XDFHEADER')
            if header is None:
                return

            # Update description
            desc_elem = header.find('description')
            if desc_elem is not None:
                original_desc = desc_elem.text or ""
                desc_elem.text = f"MIGRATED XDF v1.0 - {original_desc}"

            # Update author
            author_elem = header.find('author')
            if author_elem is not None:
                original_author = author_elem.text or ""
                author_elem.text = f"{original_author} + XDF Migration Tool v1.0 by DiegoChico"

            logger.debug("Updated XDF header")

        except Exception as e:
            logger.warning(f"Failed to update XDF header: {e}")

    def _update_migrated_elements(self, root: ET.Element) -> int:
        """Update addresses for all migrated elements."""
        migrated_count = 0

        for element in self.parser.elements:
            if not element.is_migrated:
                continue

            try:
                if self._update_element_in_xml(root, element):
                    migrated_count += 1
                    # Add confidence information to title
                    self._add_confidence_to_title(root, element)
            except Exception as e:
                logger.error(f"Error updating element {element.title}: {e}")

        return migrated_count

    def _update_element_in_xml(self, root: ET.Element, element: XDFElement) -> bool:
        """Update a single element in the XML."""
        try:
            # Find the XML element by unique ID
            xpath = create_xpath_for_element(element.element_type, element.unique_id)
            xml_element = root.find(xpath)

            if xml_element is None:
                logger.error(f"Could not find XML element with ID {element.unique_id}")
                return False

            # Update the uniqueid to reflect new address
            new_unique_id = element.new_address.hex
            xml_element.set('uniqueid', new_unique_id)

            # Add confidence as attribute
            xml_element.set('confidence', f"{element.confidence_score:.3f}")

            # Update embedded data addresses based on element type
            success = self._update_element_embedded_data(xml_element, element)

            if element.element_type == ElementType.TABLE:
                # Get the clean table title for matching
                table_title = extract_clean_title(xml_element)
                self._update_table_axis_addresses(xml_element, table_title)

            if success:
                logger.debug(f"Updated element {element.title}: "
                           f"{element.original_address.hex} -> {element.new_address.hex}")

            return success

        except Exception as e:
            logger.error(f"Error updating element {element.unique_id} in XML: {e}")
            return False

    def _update_element_embedded_data(self, xml_element: ET.Element, element: XDFElement) -> bool:
        """Update embedded data addresses for element."""
        try:
            if element.element_type == ElementType.TABLE:
                return self._update_table_embedded_data(xml_element, element)
            else:
                return self._update_simple_embedded_data(xml_element, element)

        except Exception as e:
            logger.error(f"Error updating embedded data for {element.title}: {e}")
            return False

    def _update_table_embedded_data(self, xml_element: ET.Element, element: XDFElement) -> bool:
        """Update embedded data for table element."""
        # Update Z-axis embedded data (main table data)
        z_axis = self._find_axis_by_id(xml_element, 'z')
        if z_axis is not None:
            embedded_data = z_axis.find('EMBEDDEDDATA')
            if embedded_data is not None:
                embedded_data.set('mmedaddress', element.new_address.hex)

        # Also update X and Y axis addresses if they were migrated
        self._update_table_axis_addresses(xml_element, element)

        return True

    def _update_simple_embedded_data(self, xml_element: ET.Element, element: XDFElement) -> bool:
        """Update embedded data for constants and flags."""
        embedded_data = xml_element.find('EMBEDDEDDATA')
        if embedded_data is not None:
            embedded_data.set('mmedaddress', element.new_address.hex)
            return True
        return False

    def _find_axis_by_id(self, table_element: ET.Element, axis_id: str) -> Optional[ET.Element]:
        """Find axis by ID within table element."""
        for axis in table_element.findall(f'.//{Config.XML_TAG_XDFAXIS}'):
            if axis.get('id') == axis_id:
                return axis
        return None

    def _update_axis_addresses(self, root: ET.Element) -> int:
        """Update axis addresses within tables using migrated axis data."""
        updates_count = 0

        # Get axis elements from parser
        axis_elements = self.parser.extract_axis_elements()

        for axis_info in axis_elements:
            if not axis_info.is_migrated:
                continue

            try:
                if self._update_single_axis_address(root, axis_info):
                    updates_count += 1
            except Exception as e:
                logger.error(f"Error updating axis {axis_info.display_name}: {e}")

        return updates_count

    def _update_single_axis_address(self, root: ET.Element, axis_info: AxisInfo) -> bool:
        """Update address for a single axis."""
        try:
            # Find the parent table element
            parent_element = axis_info.parent_element
            xpath = create_xpath_for_element(parent_element.element_type, parent_element.unique_id)
            table_element = root.find(xpath)

            if table_element is None:
                logger.warning(f"Could not find parent table for axis {axis_info.display_name}")
                return False

            # Find the specific axis
            axis_element = self._find_axis_by_id(table_element, axis_info.axis_id)
            if axis_element is None:
                logger.warning(f"Could not find axis {axis_info.axis_id} in table")
                return False

            # Update embedded data address
            embedded_data = axis_element.find('EMBEDDEDDATA')
            if embedded_data is not None:
                old_address = embedded_data.get('mmedaddress', 'unknown')
                embedded_data.set('mmedaddress', axis_info.new_address.hex)

                logger.info(f"Updated axis {axis_info.display_name} address: "
                           f"{old_address} -> {axis_info.new_address.hex}")
                return True

            return False

        except Exception as e:
            logger.error(f"Error updating axis {axis_info.display_name}: {e}")
            return False

    def _update_table_axis_addresses(self, table_element: ET.Element, element: XDFElement):
        """
        Update axis addresses (X, Y, Z) within a table element using migrated axes info.
        This method handles direct axis address migration similar to v4_FIXED.
        """
        try:
            table_title = extract_clean_title(table_element)
            
            # Find all axes in this table
            axes = table_element.findall('XDFAXIS')
            for axis in axes:
                axis_id = axis.get('id', '')
                axis_embedded = axis.find('EMBEDDEDDATA')
                if axis_embedded is not None:
                    current_address = axis_embedded.get('mmedaddress')
                    if current_address:
                        try:
                            current_addr_int = int(current_address, 16)
                            
                            # Find migrated axis info
                            for migrated_axis in getattr(self, '_migrated_axes', []):
                                # Match by parent title, axis ID, and original address
                                if (migrated_axis.parent_title == table_title and
                                    migrated_axis.axis_id == axis_id and
                                    migrated_axis.original_address.value == current_addr_int and
                                    migrated_axis.is_migrated):
                                    
                                    new_address = migrated_axis.new_address.value
                                    axis_embedded.set('mmedaddress', f"0x{new_address:X}")
                                    logger.info(
                                        f"Updated axis {table_title}.{axis_id} address: "
                                        f"0x{current_addr_int:X} -> 0x{new_address:X}")
                                    break
                        except ValueError as e:
                            logger.warning(f"Invalid address format in {table_title}.{axis_id}: {current_address}")
                            continue
                            
        except Exception as e:
            logger.error(f"Error updating table axis addresses: {e}")

    def _add_confidence_to_title(self, root: ET.Element, element: XDFElement) -> None:
        """Add confidence score to element title."""
        try:
            # Find XML element by new uniqueid
            new_unique_id = element.new_address.hex
            xpath = create_xpath_for_element(element.element_type, new_unique_id)
            xml_element = root.find(xpath)

            if xml_element is None:
                return

            # Update title with confidence
            self._update_title_with_confidence(xml_element, element.confidence_score)

        except Exception as e:
            logger.error(f"Error adding confidence to title for {element.title}: {e}")

    def _update_title_with_confidence(self, xml_element: ET.Element, confidence: float) -> None:
        """Update element title with confidence score."""
        # Check if title is in attribute
        if xml_element.get('title'):
            current_title = xml_element.get('title')
            if '(conf:' not in current_title:  # Don't add if already present
                new_title = f"{current_title} (conf: {confidence:.2f})"
                xml_element.set('title', new_title)
        else:
            # Check title sub-element
            title_elem = xml_element.find('title')
            if title_elem is not None and title_elem.text:
                current_title = title_elem.text
                if '(conf:' not in current_title:
                    title_elem.text = f"{current_title} (conf: {confidence:.2f})"

    def _write_xml_file(self, root: ET.Element, output_path: str) -> None:
        """Write XML tree to file with proper formatting."""
        try:
            # Create output directory if needed
            output_file = Path(output_path)
            output_file.parent.mkdir(parents=True, exist_ok=True)

            # Create tree and format
            tree = ET.ElementTree(root)
            ET.indent(tree, space="  ", level=0)

            # Write with XML declaration and UTF-8 encoding
            tree.write(output_path, encoding="utf-8", xml_declaration=True)

            logger.debug(f"XML file written: {output_path}")

        except Exception as e:
            raise XDFMigrationError(f"Failed to write XML file: {e}") from e

    def set_migrated_axes(self, axis_elements: List[AxisInfo]) -> None:
        """Set the migrated axis elements for XML generation."""
        self._migrated_axes = axis_elements
        logger.debug(f"Set {len(axis_elements)} migrated axes for XML generation")

    def validate_output_xml(self, xml_path: str) -> List[str]:
        """
        Validate generated XML for consistency.

        Args:
            xml_path: Path to XML file to validate

        Returns:
            List of validation errors (empty if valid)
        """
        errors = []

        try:
            # Parse the generated XML
            tree = ET.parse(xml_path)
            root = tree.getroot()

            # Validate migrated elements have correct addresses
            for element in self.parser.elements:
                if not element.is_migrated:
                    continue

                xpath = create_xpath_for_element(element.element_type, element.new_address.hex)
                xml_element = root.find(xpath)

                if xml_element is None:
                    errors.append(f"Migrated element {element.title} not found in output XML")
                    continue

                # Validate embedded data addresses
                if element.element_type == ElementType.TABLE:
                    z_axis = self._find_axis_by_id(xml_element, 'z')
                    if z_axis:
                        embedded_data = z_axis.find('EMBEDDEDDATA')
                        if embedded_data:
                            address = embedded_data.get('mmedaddress')
                            if address != element.new_address.hex:
                                errors.append(f"Address mismatch for {element.title}: "
                                            f"expected {element.new_address.hex}, got {address}")

            logger.info(f"XML validation completed: {len(errors)} errors found")

        except Exception as e:
            errors.append(f"XML validation failed: {e}")

        return errors

    def create_migration_summary_xml(self, output_path: str) -> bool:
        """
        Create an XML summary of the migration process.

        Args:
            output_path: Path for summary XML file

        Returns:
            True if summary created successfully
        """
        try:
            # Create root element
            summary_root = ET.Element("MigrationSummary", version="5.0")

            # Add statistics
            stats_elem = ET.SubElement(summary_root, "Statistics")
            stats_elem.set("totalElements", str(len(self.parser.elements)))
            stats_elem.set("migratedElements", str(len(self.parser.get_migrated_elements())))
            stats_elem.set("successRate", f"{self.parser.get_migrated_elements().__len__() / len(self.parser.elements) * 100:.1f}%")

            # Add migrated elements
            elements_elem = ET.SubElement(summary_root, "MigratedElements")

            for element in self.parser.get_migrated_elements():
                elem_node = ET.SubElement(elements_elem, "Element")
                elem_node.set("title", element.title)
                elem_node.set("type", element.element_type.value)
                elem_node.set("originalAddress", element.original_address.hex)
                elem_node.set("newAddress", element.new_address.hex)
                elem_node.set("offset", str(element.get_migration_offset()))
                elem_node.set("confidence", f"{element.confidence_score:.3f}")
                elem_node.set("isAxisObject", str(element.is_axis_object))

            # Write summary file
            tree = ET.ElementTree(summary_root)
            ET.indent(tree, space="  ", level=0)
            tree.write(output_path, encoding="utf-8", xml_declaration=True)

            logger.info(f"Migration summary XML created: {output_path}")
            return True

        except Exception as e:
            logger.error(f"Failed to create migration summary: {e}")
            return False
