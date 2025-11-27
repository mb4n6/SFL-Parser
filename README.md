# macOS SFL Parser

**Universal parser for macOS Shared File List (.sfl3 and .sfl4) files**

---

## Authors

Hochschule für Polizei Baden-Württemberg (University of Police Baden-Württemberg)

---

## Overview

This toolkit provides two different ways to parse and analyze macOS Shared File List (SFL) files:

1. **GUI Application** - Easy-to-use graphical interface 
2. **Command Line Parser** - Direct command line tool for scripting

All tools support both `.sfl3` and `.sfl4` file formats and can extract:
- Recently opened documents
- Recently used applications
- Finder sidebar favorites
- Network servers
- Volumes and drives
- Finder tags
- iCloud items

---

## Quick Start

### Option 1: GUI Application (Recommended)
```bash
python3 sfl_parser_gui.py
```
- Most user-friendly option
- Drag & drop support
- Batch processing
- Export to HTML, JSON, CSV

### Option 2: Command Line
```bash
# Single file
python3 parse_sfl_universal.py file.sfl4

# Multiple files with export
python3 parse_sfl_universal.py *.sfl* --batch -o results.json --csv results.csv

# Verbose mode
python3 parse_sfl_universal.py file.sfl4 -v
```

---

## Understanding SFL Formats

### What are SFL files?

**Shared File Lists (SFL)** are binary files used by macOS to store:
- Recently opened files and applications
- Finder sidebar favorites
- Connected servers
- Tagged files
- iCloud integration data

**Location on macOS:**
```
~/Library/Application Support/com.apple.sharedfilelist/
```

### SFL3 Format

**Structure:** NSKeyedArchiver + CFURL Bookmarks  
**Key Features:**
- Binary Property List container
- NSKeyedArchiver serialization
- CFURL Bookmarks for file references
- Volume UUID-based tracking (robust)
- Security scopes for sandboxed apps
- UID-based object references

**Technical Details:**
```
Container: Binary plist (bplist00)
Archiver: NSKeyedArchiver (version 100000)
Items: Array of dictionaries containing:
  - uuid: Unique identifier
  - visibility: 0=Visible, 1=Hidden, 2=Pinned
  - Bookmark: CFURL bookmark data
  - CustomItemProperties: Optional metadata
```

**CFURL Bookmark Structure:**
```
Header: 'book' signature (4 bytes)
TOC (Table of Contents):
  - 0x0500: Path components
  - 0x1010: Volume UUID
  - 0x2000: Security extension
  - 0xF000: File metadata
Data Sections: Path, UUID, timestamps, etc.
```

### SFL4 Format
 
**Structure:** Enhanced SFL3 with additional properties  
**Key Improvements:**

1. **Explicit Properties:**
   - `Name` property for servers and tags
   - `URL` property for direct server access
   
2. **Extended Metadata:**
   - Finder tags integration
   - iCloud properties
   - Quarantine information
   - Container paths for sandboxed apps

3. **Enhanced Bookmarks:**
   - Additional TOC entries:
     - 0x3010: Finder tags
     - 0x4000: iCloud properties
     - 0x5000: Quarantine data
     - 0x6000: App-specific data

**Example SFL4 Item:**
```json
{
  "uuid": "ABC123...",
  "visibility": 0,
  "Name": "My Server",           // New in SFL4
  "URL": "smb://server.local/",  // New in SFL4
  "Bookmark": <extended_cfurl>,
  "CustomItemProperties": {
    "com.apple.LSSharedFileList.Quarantine": {...},
    "com.apple.finder.tags": {...}
  }
}
```

---

## Supported File Types

| Filename | Description | Content |
|----------|-------------|---------|
| `RecentDocuments.sfl4` | Recently opened files | File paths, names, timestamps |
| `RecentApplications.sfl4` | Recently used apps | Application paths and bundles |
| `FavoriteItems.sfl4` | Finder sidebar favorites | Folder paths |
| `FavoriteServers.sfl4` | Network servers | Server URLs (SMB/AFP/FTP) |
| `FavoriteVolumes.sfl3/.sfl4` | Mounted volumes | Volume names, UUIDs |
| `ProjectsItems.sfl4` | Finder tags | Tag names and colors |
| `iCloudItems.sfl4` | iCloud integration | iCloud drive status |

---

## Installation

### Requirements
- Python 3.6 or higher
- No external dependencies required!

**For GUI only:**
```bash
# Check if Tkinter is available
python3 -c "import tkinter; print('✓ Tkinter OK')"

# Install Tkinter if needed (Ubuntu/Debian)
sudo apt-get install python3-tk

# Install Tkinter if needed (macOS with Homebrew)
brew install python-tk
```

### No Installation Required
All scripts use only Python standard libraries:
- `plistlib` - Parse binary property lists
- `tkinter` - GUI framework (GUI only)
- `json`, `csv`, `os`, `sys`, `re` - Standard utilities

---

## Script Descriptions

### 1. sfl_parser_gui.py
**Graphical User Interface (Recommended)**

**Features:**
- Modern, user-friendly GUI
- Drag & drop file support
- Directory scanning (finds all SFL files)
- Batch processing
- Live progress display
- Export to HTML, JSON, CSV
- Built-in file viewer

**Use Cases:**
- Quick analysis of multiple files
- Visual overview of results
- Non-technical users
- Training demonstrations

**Usage:**
```bash
python3 sfl_parser_gui.py
```

### 3. parse_sfl_universal.py
**Direct Command Line Parser**

**Features:**
- Direct command line arguments
- Batch processing with wildcards
- Multiple output formats
- Verbose mode for debugging
- Shell scriptable

**Use Cases:**
- Automation and scripting
- Integration with other tools
- Forensic workflows
- Batch processing large datasets

**Usage:**
```bash
# Basic usage
python3 parse_sfl_universal.py file.sfl4

# With output files
python3 parse_sfl_universal.py file.sfl4 -o output.json --csv output.csv

# Batch processing
python3 parse_sfl_universal.py *.sfl* --batch -o all_results.json

# Verbose mode (shows UUIDs, bookmark sizes, etc.)
python3 parse_sfl_universal.py file.sfl4 -v

# Help
python3 parse_sfl_universal.py --help
```

**Command Line Options:**
```
positional arguments:
  files              SFL file(s) to parse

optional arguments:
  -h, --help         Show help message
  -o, --out FILE     JSON output file
  --csv FILE         CSV output file
  -v, --verbose      Show detailed information
  --batch            Process multiple files
```

### 4. start_sfl_parser.py
**Automatic Launcher**

Automatically detects available components and starts the best option:
1. Tries to start GUI (if Tkinter available)
2. Falls back to CLI (if GUI unavailable)

**Usage:**
```bash
python3 start_sfl_parser.py
```

---

## Output Formats

### JSON Format
```json
{
  "filepath": "/path/to/file.sfl4",
  "format": "SFL4",
  "file": "RecentDocuments.sfl4",
  "item_count": 10,
  "items": [
    {
      "index": 1,
      "uuid": "ABC-123...",
      "visibility": 0,
      "filename": "document.pdf",
      "path": "/Users/john/Documents/document.pdf",
      "bookmark_size": 920
    }
  ]
}
```

### CSV Format
```csv
file,index,type,name,filename,path,url,uuid,visibility,bookmark_size
RecentDocuments.sfl4,1,File,,document.pdf,/Users/.../document.pdf,,ABC...,Visible,920
FavoriteServers.sfl4,1,Server,My Server,,,,smb://server/,XYZ...,Visible,140
```

### HTML Format
- Beautiful formatted table
- Color-coded by type
- Icons for different item types
- Sortable columns
- Responsive design
- Ready to open in any browser

---

## License

MIT License.

*This tool was developed for training and educational purposes.*

---

For questions, issues, or contributions, please refer to the documentation provided with this toolkit.

**Happy Parsing!**

