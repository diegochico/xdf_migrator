"""
XDF Migration Tool v1.0 - Main Application

This is the main entry point for the XDF Migration Tool with comprehensive
axis linking support and production-ready architecture.

Usage:
    python main.py <source_xdf> <source_bin> <target_bin> <output_xdf>

Example:
    python main.py 8E0909518AK.xdf 8E0909518AK.bin 8E0909518AL.bin 8E0909518AL_migrated.xdf
"""

import os
import sys
import argparse
import logging
from pathlib import Path

from migration_engine import migrate_xdf, MigrationEngine
from utils import setup_logging
from exceptions import XDFMigrationError
from config import Config


def create_argument_parser() -> argparse.ArgumentParser:
    """Create and configure argument parser."""
    parser = argparse.ArgumentParser(
        description="XDF Migration Tool v1.0 by DiegoChico",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s source.xdf source.bin target.bin output.xdf
  %(prog)s --log-level INFO source.xdf source.bin target.bin output.xdf
  %(prog)s --validate source.xdf source.bin target.bin output.xdf

For more information, see the documentation.
        """
    )

    # Required arguments
    parser.add_argument('source_xdf', 
                       help='Path to source XDF file')
    parser.add_argument('source_bin', 
                       help='Path to source binary file')
    parser.add_argument('target_bin', 
                       help='Path to target binary file')
    parser.add_argument('output_xdf', 
                       help='Path for output XDF file')

    # Optional arguments
    parser.add_argument('--log-level', 
                       choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
                       default='INFO',
                       help='Set logging level (default: INFO)')

    parser.add_argument('--log-file',
                       default=Config.LOG_FILE,
                       help=f'Path to log file (default: {Config.LOG_FILE})')

    parser.add_argument('--validate',
                       action='store_true',
                       help='Validate output XML after generation')

    parser.add_argument('--create-summary',
                       action='store_true',
                       help='Create migration summary XML file')
    
    parser.add_argument('--search-radius',
                       type=lambda x: int(x,0),
                       default=0x8000,
                       help='Default search radius in bytes (hex or dec) (default: 0x8000)')
    
    parser.add_argument('--extended-radius',
                       type=lambda x: int(x,0),
                       default=0x20000,
                       help='Extended search radius in bytes (hex or dec) (default: 0x20000)')
    
    parser.add_argument('--max-matches',
                       type=int,
                       default=20,
                       help='Maximum number of pattern matches to consider (default: 20)')

    parser.add_argument('--version',
                       action='version',
                       version='XDF Migration Tool v1.0 by DiegoChico',)

    return parser


def validate_input_files(args) -> bool:
    """
    Validate that all input files exist and are readable.

    Args:
        args: Parsed command line arguments

    Returns:
        True if all files are valid
    """
    files_to_check = [
        (args.source_xdf, "Source XDF file"),
        (args.source_bin, "Source binary file"), 
        (args.target_bin, "Target binary file")
    ]

    all_valid = True

    for file_path, description in files_to_check:
        path = Path(file_path)

        if not path.exists():
            print(f"Error: {description} not found: {file_path}")
            all_valid = False
        elif not path.is_file():
            print(f"Error: {description} is not a file: {file_path}")
            all_valid = False
        elif not os.access(path, os.R_OK):
            print(f"Error: {description} is not readable: {file_path}")
            all_valid = False

    return all_valid


def setup_application_logging(log_file: str, log_level: str) -> None:
    """Setup application logging with specified level."""
    log_level_map = {
        'DEBUG': logging.DEBUG,
        'INFO': logging.INFO,
        'WARNING': logging.WARNING,
        'ERROR': logging.ERROR
    }

    level = log_level_map.get(log_level, logging.INFO)
    setup_logging(log_file, level)


def run_migration_with_validation(args) -> bool:
    """
    Run migration with optional validation.

    Args:
        args: Parsed command line arguments

    Returns:
        True if migration successful
    """
    try:
        # Create migration engine for advanced features
        engine = MigrationEngine()

        # Load files
        if not engine.load_files(args.source_xdf, args.source_bin, args.target_bin):
            print("❌ Failed to load input files")
            return False

        # Execute migration
        if not engine.execute_migration():
            print("❌ Migration process failed")
            return False

        # Generate output XDF
        if not engine.generate_output_xdf(args.output_xdf):
            print("❌ Failed to generate output XDF")
            return False

        # Optional validation
        if args.validate:
            errors = engine.xml_generator.validate_output_xml(args.output_xdf)
            if errors:
                print(f"⚠️  Output validation found {len(errors)} issues:")
                for error in errors[:5]:  # Show first 5 errors
                    print(f"  - {error}")
                if len(errors) > 5:
                    print(f"  ... and {len(errors) - 5} more issues")
            else:
                print("✅ Output validation passed")

        # Optional summary creation
        if args.create_summary:
            summary_path = args.output_xdf.replace('.xdf', '_summary.xml')
            if engine.xml_generator.create_migration_summary_xml(summary_path):
                print(f"📋 Migration summary created: {summary_path}")

        # Print final report
        report = engine.get_migration_report()
        print_migration_report(report)

        return True

    except XDFMigrationError as e:
        print(f"❌ Migration error: {e}")
        return False
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        return False


def print_migration_report(report: dict) -> None:
    """Print formatted migration report."""
    stats = report['statistics']

    print("\n" + "="*60)
    print("MIGRATION REPORT")
    print("="*60)
    print(f"Total elements processed: {stats['total_elements']}")
    print(f"Successful migrations: {stats['successful_migrations']}")
    print(f"Success rate: {stats['success_rate']:.1f}%")
    print(f"Axis objects migrated: {stats['axis_objects_migrated']}")
    print(f"Total axes processed: {stats['total_axes']}")
    print(f"Axis migrations: {stats['successful_axis_migrations']}")
    print(f"Axis success rate: {stats['axis_success_rate']:.1f}%")
    print(f"Axis relationships: {report['relationships']}")

    if stats['successful_migrations'] > 0:
        print("\n✅ MIGRATION COMPLETED SUCCESSFULLY!")
        print("🔗 Axis linking relationships preserved and updated")
        print("📁 Complete XDF structure integrity maintained")
    else:
        print("\n❌ MIGRATION FAILED")
        print("Check the log file for detailed error information")


def main() -> int:
    """
    Main application entry point.

    Returns:
        Exit code (0 for success, 1 for failure)
    """
    # Parse command line arguments
    parser = create_argument_parser()
    args = parser.parse_args()
    # Override Config values from CLI
    Config.DEFAULT_SEARCH_RADIUS = args.search_radius
    Config.EXTENDED_SEARCH_RADIUS = args.extended_radius
    Config.MAX_PATTERN_MATCHES = args.max_matches

    try:
        # Setup logging
        setup_application_logging(args.log_file, args.log_level)
        logger = logging.getLogger(__name__)

        # Print banner
        print("="*60)
        print("XDF Migration Tool v1.0")
        print("Comprehensive axis linking support")
        print("="*60)

        # Validate input files
        if not validate_input_files(args):
            return 1

        # Display configuration
        print(f"Source XDF: {args.source_xdf}")
        print(f"Source Binary: {args.source_bin}")
        print(f"Target Binary: {args.target_bin}")
        print(f"Output XDF: {args.output_xdf}")
        print(f"Log Level: {args.log_level}")
        print(f"Log File: {args.log_file}")

        # Run migration
        success = run_migration_with_validation(args)

        if success:
            print(f"\n🎉 MIGRATION COMPLETED SUCCESSFULLY!")
            print(f"📁 Output saved: {args.output_xdf}")
            print(f"📋 Debug log: {args.log_file}")
            return 0
        else:
            print(f"\n❌ MIGRATION FAILED")
            print(f"📋 Check debug log for details: {args.log_file}")
            return 1

    except KeyboardInterrupt:
        print("\n⚠️  Migration interrupted by user")
        return 1
    except Exception as e:
        print(f"\n❌ Fatal error: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
