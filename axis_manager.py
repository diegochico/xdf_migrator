"""
XDF Migration Tool Axis Manager

This module manages axis linking relationships and updates.
"""

import logging
import re
import xml.etree.ElementTree as ET
from typing import Dict, List, Optional, Set

from config import Config
from exceptions import AxisLinkError
from models import AxisLinkInfo, ElementType, ObjectLinkRelationship, XDFElement, Address
from utils import extract_clean_title, timing_decorator


logger = logging.getLogger(__name__)


class AxisLinkingManager:
    """Manages axis linking relationships and updates throughout migration."""

    def __init__(self):
        """Initialize axis linking manager."""
        self.relationships: Dict[str, ObjectLinkRelationship] = {}
        self.all_objects: Dict[str, XDFElement] = {}  # uniqueid -> XDFElement
        self.title_to_id_map: Dict[str, str] = {}  # Clean title -> uniqueid

        logger.info("Axis Linking Manager initialized")

    @timing_decorator
    def parse_axis_relationships(self, xml_root: ET.Element) -> None:
        """
        Parse all axis linking relationships from XDF.

        Args:
            xml_root: Root XML element

        Raises:
            AxisLinkError: If parsing fails
        """
        try:
            logger.info("=== PARSING AXIS LINKING RELATIONSHIPS ===")

            # Multi-pass parsing for comprehensive relationship analysis
            self._catalog_all_objects(xml_root)
            self._find_axis_links(xml_root)
            self._mark_referenced_objects()

            logger.info(f"Found {len(self.relationships)} objects with axis links")
            logger.info(f"Total objects cataloged: {len(self.all_objects)}")

        except Exception as e:
            raise AxisLinkError(f"Failed to parse axis relationships: {e}") from e

    def _catalog_all_objects(self, xml_root: ET.Element) -> None:
        """Catalog all XDF objects for reference lookup."""
        logger.debug("Cataloging all XDF objects...")

        # Catalog each element type
        catalogers = [
            (Config.XML_TAG_XDFTABLE, ElementType.TABLE),
            (Config.XML_TAG_XDFCONSTANT, ElementType.CONSTANT),
            (Config.XML_TAG_XDFFLAG, ElementType.FLAG)
        ]

        for xml_tag, element_type in catalogers:
            count = self._catalog_elements_by_type(xml_root, xml_tag, element_type)
            logger.debug(f"Cataloged {count} {element_type.value}s")

    def _catalog_elements_by_type(self, xml_root: ET.Element, xml_tag: str, 
                                 element_type) -> int:
        """Catalog elements of specific type."""
        count = 0

        for elem in xml_root.findall(f'.//{xml_tag}'):
            try:
                unique_id = elem.get('uniqueid', '')
                if not unique_id:
                    continue

                title = extract_clean_title(elem)
                if not title:
                    continue

                # Skip excluded titles for constants
                if (element_type.value == 'constant' and 
                    title.startswith(Config.EXCLUDED_TITLE_PREFIX)):
                    continue

                # Create minimal XDFElement for cataloging
                xdf_element = XDFElement(
                    element_type=element_type,
                    xml_element=elem,
                    unique_id=unique_id,
                    title=title,
                    original_address=Address(0)  # Will be filled during migration
                )

                self.all_objects[unique_id] = xdf_element
                self.title_to_id_map[title] = unique_id

                logger.debug(f"Cataloged {element_type.value}: {unique_id} -> '{title}'")
                count += 1

            except Exception as e:
                logger.error(f"Error cataloging {element_type.value}: {e}")
                continue

        return count

    def _find_axis_links(self, xml_root: ET.Element) -> None:
        """Find axis linking relationships in XDFTABLE elements."""
        logger.debug("Finding axis linking relationships...")

        for table_elem in xml_root.findall(f'.//{Config.XML_TAG_XDFTABLE}'):
            try:
                self._process_table_axis_links(table_elem)
            except Exception as e:
                logger.error(f"Error processing table axis links: {e}")
                continue

    def _process_table_axis_links(self, table_elem: ET.Element) -> None:
        """Process axis links for a single table."""
        unique_id = table_elem.get('uniqueid', '')
        title = extract_clean_title(table_elem)

        if not unique_id or not title:
            return

        relationship = ObjectLinkRelationship(
            main_id=unique_id,
            main_title=title
        )

        found_links = False

        # Process each axis in the table
        for axis in table_elem.findall(f'.//{Config.XML_TAG_XDFAXIS}'):
            axis_link = self._create_axis_link_info(axis, title)
            if axis_link:
                relationship.add_axis_link(axis_link)
                found_links = True
                logger.info(f"Found axis link: {title} -> axis '{axis_link.axis_id}' -> "
                           f"{axis_link.linked_object_id} ('{axis_link.linked_object_title}')")

        if found_links:
            self.relationships[title] = relationship
            logger.debug(f"Registered relationship for '{title}' with {len(relationship.axes)} axis links")

    def _create_axis_link_info(self, axis: ET.Element, parent_title: str) -> Optional[AxisLinkInfo]:
        """Create axis link info from XML axis element."""
        axis_id = axis.get('id', '')
        if not axis_id:
            return None

        # Look for embedinfo with linkobjid
        embedinfo = axis.find('embedinfo')
        if embedinfo is None:
            return None

        linkobjid = embedinfo.get('linkobjid', '')
        embedinfo_type = embedinfo.get('type', '')

        if not linkobjid:
            return None

        # Find the linked object title
        linked_title = self._find_linked_object_title(linkobjid)
        if not linked_title:
            logger.warning(f"Could not find title for linked object {linkobjid} "
                          f"referenced by {parent_title}")
            return None

        # Create address for the link (this will be updated during migration)
        original_address = Address(int(linkobjid, 16) if linkobjid.startswith('0x') else int(linkobjid, 16))

        return AxisLinkInfo(
            axis_id=axis_id,
            original_address=original_address,
            linked_object_id=linkobjid,
            linked_object_title=linked_title,
            embedinfo_type=embedinfo_type
        )

    def _find_linked_object_title(self, linkobjid: str) -> str:
        """Find title of object referenced by linkobjid."""
        if linkobjid in self.all_objects:
            return self.all_objects[linkobjid].title
        return ""

    def _mark_referenced_objects(self) -> None:
        """Mark objects that are referenced by axis links."""
        logger.debug("Marking objects referenced as axis links...")

        for main_title, relationship in self.relationships.items():
            for axis_id, axis_link in relationship.axes.items():
                linked_id = axis_link.linked_object_id

                if linked_id in self.all_objects:
                    self.all_objects[linked_id].is_axis_object = True
                    self.all_objects[linked_id].linked_by.add(relationship.main_id)
                    logger.debug(f"Marked {linked_id} as axis object, "
                               f"linked by {relationship.main_id}")

    def update_axis_links_after_migration(self, migrated_elements: List[XDFElement]) -> None:
        """
        Update axis linking relationships after migration is complete.

        Args:
            migrated_elements: List of migrated elements

        Raises:
            AxisLinkError: If update fails
        """
        try:
            logger.info("=== UPDATING AXIS LINKS AFTER MIGRATION ===")

            # Create mapping of old uniqueid to new uniqueid
            id_migration_map = self._create_id_migration_map(migrated_elements)

            # Update relationships with new IDs
            updated_relationships = self._update_relationship_ids(id_migration_map)

            logger.info(f"Updated {updated_relationships} axis link relationships")

        except Exception as e:
            raise AxisLinkError(f"Failed to update axis links after migration: {e}") from e

    def _create_id_migration_map(self, migrated_elements: List[XDFElement]) -> Dict[str, str]:
        """Create mapping of old to new unique IDs."""
        id_migration_map = {}

        for element in migrated_elements:
            if element.is_migrated:
                new_id = element.new_address.hex
                id_migration_map[element.unique_id] = new_id
                logger.debug(f"ID migration: {element.unique_id} -> {new_id} ('{element.title}')")

        return id_migration_map

    def _update_relationship_ids(self, id_migration_map: Dict[str, str]) -> int:
        """Update relationship IDs with migration map."""
        updated_count = 0

        for main_title, relationship in self.relationships.items():
            for axis_id, axis_link in relationship.axes.items():
                old_linkobjid = axis_link.linked_object_id

                if old_linkobjid in id_migration_map:
                    new_address_str = id_migration_map[old_linkobjid]
                    axis_link.new_address = Address.from_hex_string(new_address_str)
                    updated_count += 1

                    logger.info(f"Updated axis link: {main_title} -> axis '{axis_id}' -> "
                               f"{old_linkobjid} => {new_address_str}")
                else:
                    logger.warning(f"No migration found for linked object {old_linkobjid} "
                                 f"referenced by {main_title}")

        return updated_count

    @timing_decorator
    def apply_axis_link_updates_to_xml(self, xml_root: ET.Element) -> int:
        """
        Apply axis link updates to the output XML.

        Args:
            xml_root: Root XML element to update

        Returns:
            Number of updates applied

        Raises:
            AxisLinkError: If XML updates fail
        """
        try:
            logger.info("=== APPLYING AXIS LINK UPDATES TO XML ===")
            updates_applied = 0

            for main_title, relationship in self.relationships.items():
                try:
                    updates = self._update_relationship_in_xml(xml_root, main_title, relationship)
                    updates_applied += updates
                except Exception as e:
                    logger.error(f"Error updating relationship {main_title}: {e}")
                    continue

            logger.info(f"Applied {updates_applied} axis link updates to XML")
            return updates_applied

        except Exception as e:
            raise AxisLinkError(f"Failed to apply XML updates: {e}") from e

    def _update_relationship_in_xml(self, xml_root: ET.Element, main_title: str, 
                                   relationship: ObjectLinkRelationship) -> int:
        """Update a single relationship in XML."""
        # Find the main object in XML (handle confidence tags in titles)
        main_element = self._find_element_by_title_fuzzy(xml_root, main_title, 
                                                        Config.XML_TAG_XDFTABLE)
        if main_element is None:
            logger.warning(f"Could not find main element '{main_title}' in output XML")
            return 0

        updates_count = 0

        # Update each axis link
        for axis_id, axis_link in relationship.axes.items():
            if not axis_link.is_migrated:
                logger.warning(f"No new address for {main_title} axis '{axis_id}'")
                continue

            if self._update_axis_link_in_xml(main_element, main_title, axis_id, axis_link):
                updates_count += 1

        return updates_count

    def _update_axis_link_in_xml(self, main_element: ET.Element, main_title: str, 
                                axis_id: str, axis_link: AxisLinkInfo) -> bool:
        """Update single axis link in XML."""
        # Find the specific axis within the main element
        axis_element = None
        for axis in main_element.findall(f'.//{Config.XML_TAG_XDFAXIS}'):
            if axis.get('id') == axis_id:
                axis_element = axis
                break

        if axis_element is None:
            logger.warning(f"Could not find axis '{axis_id}' in element '{main_title}'")
            return False

        # Find embedinfo within axis
        embedinfo = axis_element.find('embedinfo')
        if embedinfo is None:
            logger.warning(f"No embedinfo found in axis '{axis_id}' of '{main_title}'")
            return False

        # Update the linkobjid
        old_linkobjid = embedinfo.get('linkobjid', '')
        new_linkobjid = axis_link.new_address.hex
        embedinfo.set('linkobjid', new_linkobjid)

        logger.info(f"Applied XML update: {main_title} axis '{axis_id}' linkobjid: "
                   f"{old_linkobjid} -> {new_linkobjid}")
        return True

    def _find_element_by_title_fuzzy(self, xml_root: ET.Element, target_title: str, 
                                    element_tag: str) -> Optional[ET.Element]:
        """Find XML element by title, ignoring confidence tags."""
        for element in xml_root.findall(f'.//{element_tag}'):
            current_title = extract_clean_title(element)
            if current_title == target_title:
                return element
        return None

    def print_relationship_summary(self) -> None:
        """Print comprehensive summary of axis relationships."""
        logger.info("\n" + "="*80)
        logger.info("AXIS LINKING RELATIONSHIPS SUMMARY")
        logger.info("="*80)

        if not self.relationships:
            logger.info("No axis linking relationships found.")
            return

        # Print detailed relationships
        for main_title, relationship in self.relationships.items():
            logger.info(f"\nMAIN OBJECT: {main_title} (ID: {relationship.main_id})")

            for axis_id, axis_link in relationship.axes.items():
                status = "✅ UPDATED" if axis_link.is_migrated else "❌ NOT UPDATED"
                old_id = axis_link.linked_object_id
                new_id = axis_link.new_address.hex if axis_link.new_address else "N/A"

                logger.info(f"  Axis '{axis_id}': {old_id} -> {new_id} "
                           f"('{axis_link.linked_object_title}') {status}")

        # Print statistics
        self._print_relationship_statistics()

    def _print_relationship_statistics(self) -> None:
        """Print relationship statistics."""
        total_links = sum(len(rel.axes) for rel in self.relationships.values())
        updated_links = sum(len(rel.get_migrated_axes()) for rel in self.relationships.values())

        logger.info(f"\nSTATISTICS:")
        logger.info(f"  Objects with axis links: {len(self.relationships)}")
        logger.info(f"  Total axis links: {total_links}")
        logger.info(f"  Successfully updated: {updated_links}")

        if total_links > 0:
            success_rate = (updated_links / total_links) * 100
            logger.info(f"  Update success rate: {success_rate:.1f}%")
        else:
            logger.info("  Update success rate: N/A")

    def get_relationship_by_title(self, title: str) -> Optional[ObjectLinkRelationship]:
        """Get relationship by main object title."""
        return self.relationships.get(title)

    def get_axis_objects(self) -> List[XDFElement]:
        """Get all objects that are referenced as axes."""
        return [obj for obj in self.all_objects.values() if obj.is_axis_object]

    def validate_relationships(self) -> List[str]:
        """
        Validate all relationships for consistency.

        Returns:
            List of validation errors
        """
        errors = []

        for main_title, relationship in self.relationships.items():
            # Validate main object exists
            if relationship.main_id not in self.all_objects:
                errors.append(f"Main object {relationship.main_id} not found for relationship {main_title}")

            # Validate linked objects exist
            for axis_id, axis_link in relationship.axes.items():
                if axis_link.linked_object_id not in self.all_objects:
                    errors.append(f"Linked object {axis_link.linked_object_id} not found "
                                f"for {main_title}.{axis_id}")

        return errors
