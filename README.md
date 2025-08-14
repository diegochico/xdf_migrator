# XDF Migration Tool v1.0

A tool for migrating XDF (XML Data Format). This tool provides pattern-based migration with confidence scoring, XML structure preservation, and detailed logging.

## Features

### Core Capabilities
- **Comprehensive Axis Linking**: Support for axis linking relationships between XDF elements
- **Pattern-Based Migration**: Advanced binary pattern matching with confidence scoring
- **XML Structure Preservation**: Maintains complete XDF structure integrity during migration
- **Detailed Logging**: Comprehensive logging with configurable levels
- **Error Handling**: Robust exception handling with meaningful error messages

### Migration Types
- **Tables**: Full table migration with multi-axis support (X, Y, Z)
- **Constants**: Individual constant value migration
- **Flags**: Flag bit pattern migration with fuzzy matching
- **Axis Elements**: Dedicated axis data migration using physical values

### Advanced Features
- **Proximity Search**: Intelligent address proximity-based matching
- **Confidence Scoring**: Multi-factor confidence assessment for migration decisions
- **Validation**: Comprehensive input and output validation
- **Summary Reports**: Detailed migration statistics and reporting

## Architecture

The tool is built with a modular architecture for maintainability and extensibility:

```
├── main.py              # Main application entry point
├── migration_engine.py  # Core migration orchestration
├── xdf_parser.py        # XDF file parsing with axis support
├── binary_analyzer.py   # Advanced binary analysis and pattern matching
├── xml_generator.py     # Output XDF generation with updates
├── axis_manager.py      # Axis linking relationship management
├── models.py            # Data models and structures
├── utils.py             # Utility functions and helpers
├── config.py            # Configuration and constants
├── exceptions.py        # Custom exception classes
└── requirements.txt     # Dependencies (standard library only)
```

## Installation

### Requirements
- Python 3.8 or higher
- No external dependencies (uses standard library only)

### Setup
1. Clone or download the tool files
2. Ensure all Python files are in the same directory
3. Make sure Python 3.8+ is installed

```bash
# Verify Python version
python --version

# Make main.py executable (optional)
chmod +x main.py
```

## Usage

### Basic Usage

```bash
python main.py <source_xdf> <source_bin> <target_bin> <output_xdf>
```

### Example

```bash
python main.py 8E0909518AK.xdf 8E0909518AK.bin 8E0909518AL.bin 8E0909518AL_migrated.xdf
```

### Advanced Usage

```bash
# With validation and summary
python main.py --validate --create-summary --log-level DEBUG source.xdf source.bin target.bin output.xdf

# Custom log file
python main.py --log-file migration.log source.xdf source.bin target.bin output.xdf

# Info level logging (less verbose)
python main.py --log-level INFO source.xdf source.bin target.bin output.xdf
```

### Command Line Options

- `--log-level {DEBUG,INFO,WARNING,ERROR}`: Set logging verbosity (default: INFO)
- `--log-file PATH`: Custom path for log file (default: xdf_migration_axis.log)
- `--validate`: Validate output XML after generation
- `--create-summary`: Create additional migration summary XML
- `--version`: Show version information
- `--help`: Show help message

## Configuration

### Migration Thresholds

The tool uses different confidence thresholds for different element types:

| Element Type | Default Threshold | Axis Object Threshold |
|-------------|------------------|----------------------|
| Tables      | 0.5              | 0.4                  |
| Constants   | 0.3              | 0.2                  |
| Flags       | 0.2              | 0.1                  |

### Search Parameters

- **Default Search Radius**: 32KB (0x8000)
- **Extended Search Radius**: 128KB (0x20000)  
- **Maximum Pattern Matches**: 20
- **Pattern Sizes**: 4-16 bytes (configurable per element type)

## Output

### Generated Files

1. **Migrated XDF**: Main output file with all migrations applied
2. **Log File**: Detailed migration process log
3. **Summary XML** (optional): Migration statistics and element details

### Migration Report

The tool provides a comprehensive report including:

- Total elements processed
- Successful migration count and percentage
- Axis object migration statistics
- Axis relationship preservation status
- Detailed element-by-element results

### Example Output

```
============================================================
MIGRATION REPORT
============================================================
Total elements processed: 245
Successful migrations: 238
Success rate: 97.1%
Axis objects migrated: 45
Total axes processed: 156
Axis migrations: 152
Axis success rate: 97.4%
Axis relationships: 23

✅ MIGRATION COMPLETED SUCCESSFULLY!
🔗 Axis linking relationships preserved and updated
📁 Complete XDF structure integrity maintained
```

## Error Handling

### Common Issues

1. **File Not Found**: Ensure all input files exist and are readable
2. **Invalid XDF Format**: Check that the source XDF file is valid XML
3. **Binary Size Mismatch**: Verify binary files match expected formats
4. **Low Confidence Matches**: Review confidence thresholds if many elements fail

### Debug Information

Enable DEBUG logging for detailed information:

```bash
python main.py --log-level DEBUG source.xdf source.bin target.bin output.xdf
```

This provides:
- Pattern extraction details
- Search algorithm progress
- Confidence calculation breakdown
- XML update operations
- Validation results

## Best Practices

### Input Preparation

1. **Backup Original Files**: Always keep backups of source files
2. **Validate Input XDF**: Ensure source XDF is well-formed XML
3. **Check Binary Compatibility**: Verify binary files are correct format
4. **File Permissions**: Ensure read access to inputs, write access to output directory

### Migration Optimization

1. **Use Appropriate Log Level**: INFO for normal use, DEBUG for troubleshooting
2. **Enable Validation**: Use `--validate` to check integrity of the XDF output file
3. **Review Confidence Scores**: Low scores may indicate migration issues
4. **Check Axis Relationships**: Verify axis links are preserved correctly

### Output Verification

1. **Review Migration Report**: Check success rates and statistics
2. **Validate Critical Elements**: Manually verify important table/axis migrations
3. **Test Output XDF**: Load migrated XDF in target application
4. **Compare Key Values**: Spot-check critical parameter values

## Troubleshooting

### Migration Failures

**Low Success Rate (<90%)**:
- Check binary file compatibility
- Review confidence thresholds in config.py
- Enable DEBUG logging for detailed analysis

**Axis Link Failures**:
- Verify source XDF has proper axis relationships
- Check that linked objects are present in XDF
- Review axis migration success rate

**XML Generation Errors**:
- Ensure output directory is writable
- Check for special characters in file paths
- Verify sufficient disk space

### Performance Issues

**Slow Migration**:
- Reduce search radius for fast migration
- Lower maximum pattern matches
- Use INFO level logging instead of DEBUG

**Memory Usage**:
- Process smaller XDF files in batches
- Close unnecessary applications
- Monitor system memory during migration

## Development

### Code Structure

The codebase follows production best practices:

- **Modular Design**: Separated concerns with clear interfaces
- **Type Hints**: Full type annotation for better IDE support
- **Error Handling**: Comprehensive exception handling
- **Logging**: Structured logging throughout
- **Documentation**: Detailed docstrings and comments

### Testing

Run basic functionality tests:

```bash
# Test with sample files
python main.py --validate test_source.xdf test_source.bin test_target.bin test_output.xdf

# Check help system
python main.py --help

# Verify version
python main.py --version
```

### Extending

To add new features:

1. Add configuration to `config.py`
2. Define models in `models.py` 
3. Implement logic in appropriate module
4. Add error handling in `exceptions.py`
5. Update main application in `main.py`

## License

This tool is provided as-is for XDF migration purposes. Please ensure you have appropriate rights to modify and migrate your XDF files.

## Support

For issues and questions:

1. Check this README for common solutions
2. Review debug logs for specific error details
3. Verify input files are correct format
4. Test with smaller/simpler XDF files first

## Version History

### v1.0 (Current)
- Complete architectural redesign for production use
- Comprehensive axis linking relationship support
- Advanced pattern matching with confidence scoring
- Modular codebase with proper separation of concerns
- Enhanced error handling and validation
- Detailed logging and reporting
- Command-line interface with full option support

---

**XDF Migration Tool v1.0** -
