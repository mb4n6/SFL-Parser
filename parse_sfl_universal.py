#!/usr/bin/env python3
"""
parse_sfl_universal.py - Universal Parser for macOS .sfl3 and .sfl4 files

Developed by: HfPolBW (University of Police Baden-Württemberg)
Purpose: Training and educational purposes
Version: 1.0
Date: October 2025

Supports:
  - RecentDocuments (recently opened documents)
  - RecentApplications (recently opened applications)
  - FavoriteItems (Finder sidebar favorites)
  - FavoriteVolumes (favorite volumes)
  - FavoriteServers (favorite servers)
  - ProjectsItems (Finder tags/labels)
  - iCloudItems (iCloud entries)

Usage:
  python3 parse_sfl_universal.py file.sfl4
  python3 parse_sfl_universal.py file.sfl4 -o output.json --csv output.csv
  python3 parse_sfl_universal.py file.sfl3 -v  # Verbose mode
  python3 parse_sfl_universal.py *.sfl* --batch  # Process all files
"""
import argparse, plistlib, json, csv, sys, base64, re, os
from typing import Any, Dict, List, Tuple, Optional
from plistlib import UID

def decode_nsarchiver(pl: Dict[str, Any]) -> Any:
    """Decodes NSKeyedArchiver plist structure."""
    objects = pl.get("$objects", [])
    top = pl.get("$top", {})
    if not objects or "root" not in top:
        return pl

    def deref(o):
        """Dereferences a UID to its actual object."""
        if isinstance(o, UID):
            idx = o.data if hasattr(o, 'data') else int(o)
            if 0 <= idx < len(objects):
                return objects[idx]
            return f"<invalid UID {idx}>"
        return o

    def decode(o):
        """Recursively decodes an object."""
        o = deref(o)
        if isinstance(o, dict):
            # NSDictionary: has NS.keys and NS.objects
            if "NS.keys" in o and "NS.objects" in o:
                keys = [decode(k) for k in o["NS.keys"]]
                vals = [decode(v) for v in o["NS.objects"]]
                return dict(zip(keys, vals))
            # Regular dict
            return {decode(k): decode(v) for k, v in o.items() if not k.startswith('$')}
        if isinstance(o, list):
            return [decode(x) for x in o]
        return o

    root_uid = top["root"]
    root = deref(root_uid)
    return decode(root)

def detect_sfl_type(filename: str) -> str:
    """Detects SFL file type based on filename."""
    fname = os.path.basename(filename).lower()
    if "recentdocuments" in fname:
        return "RecentDocuments"
    elif "recentapplications" in fname:
        return "RecentApplications"
    elif "favoriteitems" in fname:
        return "FavoriteItems"
    elif "favoritevolumes" in fname:
        return "FavoriteVolumes"
    elif "favoriteservers" in fname:
        return "FavoriteServers"
    elif "projectsitems" in fname:
        return "ProjectsItems"
    elif "iclouditems" in fname:
        return "iCloudItems"
    else:
        return "Unknown"

def parse_bookmark_for_path(bookmark_blob: bytes) -> Tuple[Optional[str], Optional[str]]:
    """Extracts path and filename from file bookmarks."""
    try:
        # Check bookmark signature
        if len(bookmark_blob) < 48 or bookmark_blob[:4] != b'book':
            return None, None
        
        # Extract all readable strings from bookmark
        strings = []
        i = 0
        while i < len(bookmark_blob):
            # Look for printable ASCII or UTF-8 characters
            if 32 <= bookmark_blob[i] <= 126 or bookmark_blob[i] >= 128:
                start = i
                while i < len(bookmark_blob) and (32 <= bookmark_blob[i] <= 126 or bookmark_blob[i] >= 128):
                    i += 1
                if i > start:
                    try:
                        s = bookmark_blob[start:i].decode('utf-8')
                        if len(s) >= 2:
                            strings.append(s)
                    except:
                        pass
            else:
                i += 1
        
        filename = None
        username = None
        folder_components = []
        
        # UUID pattern for filtering
        uuid_pattern = re.compile(r'^[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}$', re.IGNORECASE)
        
        # Known system strings to filter out
        system_strings = {
            'Macintosh HD', 
            'NSURLBookmarkQuarantineMountedNetworkVolumesKey',
            'NSURLDocumentIdentifierKey',
            'NSKeyedArchiver',
            'file:///'
        }
        
        # Parse strings and identify components
        for s in strings:
            # Skip system strings and UUIDs
            if s in system_strings or uuid_pattern.match(s):
                continue
            
            # Skip hex hashes
            if len(s) == 64 and all(c in '0123456789abcdef' for c in s.lower()):
                continue
            
            # Skip too short strings
            if len(s) < 2:
                continue
            
            # Identify filename (has extension)
            if '.' in s and '/' not in s:
                ext = s.rsplit('.', 1)[1]
                if 1 <= len(ext) <= 10 and ext.replace('-', '').isalnum():
                    filename = s
                    continue
            
            # Identify username (lowercase, no path separators)
            if (s.islower() or s[0].islower()) and len(s) >= 4 and s.isalnum():
                if username is None:
                    username = s
                    continue
            
            # Identify folder names
            known_folders = ['Users', 'Documents', 'Desktop', 'Downloads', 'Pictures', 'Library', 
                             'Applications', 'System', 'Volumes', 'private', 'Utilities']
            if s in known_folders:
                folder_components.append(s)
                continue
            
            # Other capitalized components (likely folder names)
            if s[0].isupper() and '/' not in s and len(s) >= 3:
                if not any(c in s for c in ['*', '?', '"', '<', '>', '|', '\x00']):
                    folder_components.append(s)
        
        # Reconstruct path
        path_parts = []
        
        # Add base path
        if 'Users' in folder_components:
            path_parts.append('Users')
            if username:
                path_parts.append(username)
        elif 'System' in folder_components:
            path_parts.append('System')
        elif 'Applications' in folder_components:
            path_parts.append('Applications')
        
        # Add other folder components
        for comp in folder_components:
            if comp not in path_parts and comp != 'Users':
                path_parts.append(comp)
        
        # Add filename
        if filename:
            path_parts.append(filename)
        
        # Build full path
        if path_parts:
            full_path = '/' + '/'.join(path_parts)
            return full_path, filename
        elif filename:
            return None, filename
            
    except Exception:
        pass
    
    return None, None

def parse_item(item: Dict[str, Any], sfl_type: str, verbose: bool = False) -> Dict[str, Any]:
    """Parses a single item based on SFL type."""
    row: Dict[str, Any] = {}
    
    # Basic properties
    row["uuid"] = item.get("uuid", "")
    vis = item.get("visibility", 0)
    visibility_map = {0: "Visible", 1: "Hidden", 2: "Pinned"}
    row["visibility"] = visibility_map.get(vis, str(vis))
    
    # Name property (for servers, tags, etc.)
    name = item.get("Name")
    if name:
        row["name"] = name
        row["type"] = "Named Item"
        
        # Detect special types
        if sfl_type == "FavoriteServers":
            row["type"] = "Server"
            if name.startswith("smb://"):
                row["server_protocol"] = "SMB"
            elif name.startswith("afp://"):
                row["server_protocol"] = "AFP"
            elif name.startswith("ftp://"):
                row["server_protocol"] = "FTP"
            row["url"] = name
        elif sfl_type == "ProjectsItems":
            row["type"] = "Finder Tag"
            row["tag_name"] = name
    
    # URL property
    url = item.get("URL")
    if url:
        row["url"] = url
    
    # Bookmark data
    blob = item.get("Bookmark")
    if isinstance(blob, (bytes, bytearray)):
        row["bookmark_size"] = len(blob)
        
        # For file-based items, try to extract path
        if sfl_type in ["RecentDocuments", "RecentApplications", "FavoriteItems", "iCloudItems"]:
            try:
                full_path, filename = parse_bookmark_for_path(bytes(blob))
                if full_path:
                    row["path"] = full_path
                if filename:
                    row["filename"] = filename
                    row["type"] = "File" if not filename.endswith('.app') else "Application"
            except Exception as e:
                if verbose:
                    row["error"] = str(e)
        
        # For other types, extract relevant info
        elif sfl_type == "FavoriteVolumes":
            try:
                text = blob.decode('utf-8', errors='ignore')
                if 'com.apple.LSSharedFileList.IsComputer' in text:
                    row["type"] = "Computer"
                    row["name"] = "This Computer"
                elif 'Macintosh HD' in text or 'APFS' in text:
                    row["type"] = "Volume"
                    # Search for volume name
                    matches = re.findall(r'([A-Z][a-zA-Z0-9 ]+(?:HD|SSD|Drive)?)', text)
                    if matches:
                        row["name"] = matches[0]
            except:
                pass
    
    # Custom properties
    custom_props = item.get("CustomItemProperties")
    if custom_props and verbose:
        row["custom_properties"] = str(custom_props)
    
    return row

def format_item_display(row: Dict[str, Any], index: int, verbose: bool = False) -> str:
    """Formats an item for display."""
    has_data = row.get('path') or row.get('name') or row.get('filename') or row.get('url')
    status = "✓" if has_data else "⚠"
    
    # Primary display name
    display_name = row.get('filename') or row.get('name') or '(unknown)'
    output = [f"{status} [{index:2d}] {display_name}"]
    
    # Type-specific icons and details
    item_type = row.get('type', '')
    if item_type == "Server":
        protocol = row.get('server_protocol', 'SMB')
        output.append(f"      🌐 {protocol} Server: {row.get('url', 'N/A')}")
    elif item_type == "Finder Tag":
        output.append(f"      🏷️  Tag: {row.get('tag_name', 'N/A')}")
    elif item_type == "Computer":
        output.append(f"      💻 {row.get('name', 'This Computer')}")
    elif item_type == "Volume":
        output.append(f"      💾 Volume: {row.get('name', 'N/A')}")
    elif row.get('path'):
        icon = "📄" if item_type != "Application" else "⚙️"
        output.append(f"      {icon} {row['path']}")
    elif row.get('url'):
        output.append(f"      🔗 {row['url']}")
    
    # Verbose information
    if verbose or not has_data:
        if row.get('uuid'):
            output.append(f"      📖 {row['uuid'][:20]}...")
        output.append(f"      👁  {row.get('visibility', 'N/A')}")
        if row.get('bookmark_size'):
            output.append(f"      📊 {row['bookmark_size']} Bytes")
    
    if row.get('error'):
        output.append(f"      ❌ {row['error']}")
    
    return '\n'.join(output)

def parse_sfl_file(filepath: str, verbose: bool = False):
    """Parses a single SFL file."""
    # Load plist
    try:
        with open(filepath, "rb") as f:
            pl = plistlib.load(f)
    except FileNotFoundError:
        print(f"❌ File not found: {filepath}", file=sys.stderr)
        return None
    except Exception as e:
        print(f"❌ Error loading {filepath}: {e}", file=sys.stderr)
        return None

    # Decode NSKeyedArchiver
    decoded = decode_nsarchiver(pl)
    
    # Extract items
    raw_items = decoded.get("items")
    if isinstance(raw_items, dict) and "NS.objects" in raw_items:
        raw_items = raw_items["NS.objects"]
    if not isinstance(raw_items, list):
        print(f"❌ No items found in {filepath}.", file=sys.stderr)
        return None

    # Detect type and format
    sfl_type = detect_sfl_type(filepath)
    file_ext = os.path.splitext(filepath)[1]
    
    # Print header
    print(f"\n{'='*80}")
    print(f"  MacOS Shared File List Parser")
    print(f"{'='*80}")
    print(f"  File: {os.path.basename(filepath)}")
    print(f"  Type: {sfl_type}")
    print(f"  Format: {file_ext}")
    print(f"  Items: {len(raw_items)}")
    print(f"{'='*80}\n")
    
    # Parse each item
    rows = []
    for idx, it in enumerate(raw_items, 1):
        row = parse_item(it, sfl_type, verbose)
        row["index"] = idx
        rows.append(row)
        
        print(format_item_display(row, idx, verbose))
        print()
    
    # Summary
    print(f"{'='*80}")
    success_count = sum(1 for r in rows if r.get('path') or r.get('name') or r.get('filename') or r.get('url'))
    print(f"✓ Processed: {success_count}/{len(rows)} items successfully parsed")
    print(f"{'='*80}\n")
    
    return {
        "filepath": filepath,
        "sfl_type": sfl_type,
        "items": rows
    }

def main():
    """Main function."""
    ap = argparse.ArgumentParser(
        description="Universal parser for macOS .sfl3 and .sfl4 files",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s file.sfl4
  %(prog)s file.sfl4 -o output.json
  %(prog)s file.sfl4 --csv output.csv
  %(prog)s *.sfl* --batch -o all_results.json
  %(prog)s file.sfl3 -v  # Verbose mode
        """
    )
    ap.add_argument("files", nargs="+", help="SFL file(s) to parse")
    ap.add_argument("-o", "--out", help="JSON output file")
    ap.add_argument("--csv", help="CSV output file")
    ap.add_argument("-v", "--verbose", action="store_true", help="Show debug information")
    ap.add_argument("--batch", action="store_true", help="Process multiple files")
    args = ap.parse_args()

    all_results = []
    
    # Process each file
    for filepath in args.files:
        if not os.path.exists(filepath):
            print(f"⚠️  Skipping non-existent file: {filepath}\n")
            continue
            
        result = parse_sfl_file(filepath, args.verbose)
        if result:
            all_results.append(result)
    
    # Export JSON
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(all_results, f, indent=2, ensure_ascii=False)
        print(f"\n✓ JSON saved: {args.out}")
    
    # Export CSV (combines all files)
    if args.csv:
        fieldnames = ["file", "index", "type", "name", "filename", "path", "url", 
                      "server_protocol", "tag_name", "uuid", "visibility", "bookmark_size"]
        with open(args.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
            w.writeheader()
            for result in all_results:
                for item in result["items"]:
                    row_data = {"file": os.path.basename(result["filepath"])}
                    row_data.update({k: item.get(k, "") for k in fieldnames[1:]})
                    w.writerow(row_data)
        print(f"✓ CSV saved: {args.csv}")
    
    print(f"\n✓ {len(all_results)} file(s) successfully processed\n")

if __name__ == "__main__":
    main()
