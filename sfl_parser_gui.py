#!/usr/bin/env python3
"""
sfl_parser_gui.py - GUI Application for MacOS SFL Parser

Developed by: HfPolBW (University of Police Baden-Württemberg)
Purpose: Training and educational purposes
Version: 1.0
Date: October 2025

Features:
- Select files or directories
- Automatic finding of .sfl3 and .sfl4 files
- Batch processing
- Export as HTML, JSON or CSV
- Progress display
- Modern, user-friendly interface

Usage:
    python3 sfl_parser_gui.py
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
import os
import json
import csv
import plistlib
import base64
import re
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple, Optional
from plistlib import UID

# ============================================================================
# PARSER FUNCTIONS (from parse_sfl_universal.py)
# ============================================================================

def decode_nsarchiver(pl: Dict[str, Any]) -> Any:
    """Decodes NSKeyedArchiver plist structure."""
    objects = pl.get("$objects", [])
    top = pl.get("$top", {})
    if not objects or "root" not in top:
        return pl

    def deref(o):
        if isinstance(o, UID):
            idx = o.data if hasattr(o, 'data') else int(o)
            if 0 <= idx < len(objects):
                return objects[idx]
            return f"<invalid UID {idx}>"
        return o

    def decode(o):
        o = deref(o)
        if isinstance(o, dict):
            if "NS.keys" in o and "NS.objects" in o:
                keys = [decode(k) for k in o["NS.keys"]]
                vals = [decode(v) for v in o["NS.objects"]]
                return dict(zip(keys, vals))
            return {decode(k): decode(v) for k, v in o.items() if not k.startswith('$')}
        if isinstance(o, list):
            return [decode(x) for x in o]
        return o

    root_uid = top["root"]
    root = deref(root_uid)
    return decode(root)

def detect_sfl_type(filename: str) -> str:
    """Detects SFL file type."""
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
    """Extracts path and filename aus File-Bookmarks."""
    try:
        if len(bookmark_blob) < 48 or bookmark_blob[:4] != b'book':
            return None, None
        
        strings = []
        i = 0
        while i < len(bookmark_blob):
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
        
        uuid_pattern = re.compile(r'^[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}$', re.IGNORECASE)
        system_strings = {
            'Macintosh HD', 'NSURLBookmarkQuarantineMountedNetworkVolumesKey',
            'NSURLDocumentIdentifierKey', 'NSKeyedArchiver', 'file:///'
        }
        
        for s in strings:
            if s in system_strings or uuid_pattern.match(s):
                continue
            if len(s) == 64 and all(c in '0123456789abcdef' for c in s.lower()):
                continue
            if len(s) < 2:
                continue
            
            if '.' in s and '/' not in s:
                ext = s.rsplit('.', 1)[1]
                if 1 <= len(ext) <= 10 and ext.replace('-', '').isalnum():
                    filename = s
                    continue
            
            if (s.islower() or s[0].islower()) and len(s) >= 4 and s.isalnum():
                if username is None:
                    username = s
                    continue
            
            known_folders = ['Users', 'Documents', 'Desktop', 'Downloads', 'Pictures', 'Library', 
                             'Applications', 'System', 'Volumes', 'private', 'Utilities']
            if s in known_folders:
                folder_components.append(s)
                continue
            
            if s[0].isupper() and '/' not in s and len(s) >= 3:
                if not any(c in s for c in ['*', '?', '"', '<', '>', '|', '\x00']):
                    folder_components.append(s)
        
        path_parts = []
        if 'Users' in folder_components:
            path_parts.append('Users')
            if username:
                path_parts.append(username)
        elif 'System' in folder_components:
            path_parts.append('System')
        elif 'Applications' in folder_components:
            path_parts.append('Applications')
        
        for comp in folder_components:
            if comp not in path_parts and comp != 'Users':
                path_parts.append(comp)
        
        if filename:
            path_parts.append(filename)
        
        if path_parts:
            full_path = '/' + '/'.join(path_parts)
            return full_path, filename
        elif filename:
            return None, filename
    except Exception:
        pass
    
    return None, None

def parse_item(item: Dict[str, Any], sfl_type: str) -> Dict[str, Any]:
    """Parst ein einzelnes Item."""
    row: Dict[str, Any] = {}
    row["uuid"] = item.get("uuid", "")
    vis = item.get("visibility", 0)
    visibility_map = {0: "Visible", 1: "Hidden", 2: "Pinned"}
    row["visibility"] = visibility_map.get(vis, str(vis))
    
    name = item.get("Name")
    if name:
        row["name"] = name
        row["type"] = "Named Item"
        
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
    
    url = item.get("URL")
    if url:
        row["url"] = url
    
    blob = item.get("Bookmark")
    if isinstance(blob, (bytes, bytearray)):
        row["bookmark_size"] = len(blob)
        
        if sfl_type in ["RecentDocuments", "RecentApplications", "FavoriteItems", "iCloudItems"]:
            try:
                full_path, filename = parse_bookmark_for_path(bytes(blob))
                if full_path:
                    row["path"] = full_path
                if filename:
                    row["filename"] = filename
                    row["type"] = "File" if not filename.endswith('.app') else "Application"
            except Exception:
                pass
        
        elif sfl_type == "FavoriteVolumes":
            try:
                text = blob.decode('utf-8', errors='ignore')
                if 'com.apple.LSSharedFileList.IsComputer' in text:
                    row["type"] = "Computer"
                    row["name"] = "This Computer"
                elif 'Macintosh HD' in text or 'APFS' in text:
                    row["type"] = "Volume"
                    matches = re.findall(r'([A-Z][a-zA-Z0-9 ]+(?:HD|SSD|Drive)?)', text)
                    if matches:
                        row["name"] = matches[0]
            except:
                pass
    
    return row

def parse_sfl_file(filepath: str) -> Optional[Dict[str, Any]]:
    """Parst eine einzelne SFL-Datei."""
    try:
        with open(filepath, "rb") as f:
            pl = plistlib.load(f)
    except Exception as e:
        return {"error": str(e), "filepath": filepath}

    decoded = decode_nsarchiver(pl)
    raw_items = decoded.get("items")
    if isinstance(raw_items, dict) and "NS.objects" in raw_items:
        raw_items = raw_items["NS.objects"]
    if not isinstance(raw_items, list):
        return {"error": "Keine Items gefunden", "filepath": filepath}

    sfl_type = detect_sfl_type(filepath)
    
    rows = []
    for idx, it in enumerate(raw_items, 1):
        row = parse_item(it, sfl_type)
        row["index"] = idx
        rows.append(row)
    
    return {
        "filepath": filepath,
        "filename": os.path.basename(filepath),
        "sfl_type": sfl_type,
        "items": rows,
        "item_count": len(rows)
    }

# ============================================================================
# EXPORT-FUNKTIONEN
# ============================================================================

def export_json(results: List[Dict], output_path: str):
    """Exportiert Ergebnisse als JSON."""
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

def export_csv(results: List[Dict], output_path: str):
    """Exportiert Ergebnisse als CSV."""
    fieldnames = ["file", "index", "type", "name", "filename", "path", "url", 
                  "server_protocol", "tag_name", "uuid", "visibility", "bookmark_size"]
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
        w.writeheader()
        for result in results:
            if "error" in result:
                continue
            for item in result["items"]:
                row_data = {"file": result["filename"]}
                row_data.update({k: item.get(k, "") for k in fieldnames[1:]})
                w.writerow(row_data)

def export_html(results: List[Dict], output_path: str):
    """Exportiert Ergebnisse als HTML."""
    html = """<!DOCTYPE html>
<html lang="de">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>SFL Parser - Results</title>
    <style>
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif;
            max-width: 1400px;
            margin: 0 auto;
            padding: 20px;
            background: #f5f5f7;
        }
        h1 {
            color: #1d1d1f;
            border-bottom: 3px solid #0071e3;
            padding-bottom: 10px;
        }
        .summary {
            background: white;
            border-radius: 12px;
            padding: 20px;
            margin: 20px 0;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
        }
        .file-section {
            background: white;
            border-radius: 12px;
            padding: 20px;
            margin: 20px 0;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
        }
        .file-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            border-bottom: 2px solid #f0f0f0;
            padding-bottom: 10px;
            margin-bottom: 15px;
        }
        .file-type {
            background: #0071e3;
            color: white;
            padding: 5px 15px;
            border-radius: 20px;
            font-size: 0.9em;
        }
        table {
            width: 100%;
            border-collapse: collapse;
            margin-top: 10px;
        }
        th, td {
            padding: 10px;
            text-align: left;
            border-bottom: 1px solid #f0f0f0;
        }
        th {
            background: #f5f5f7;
            font-weight: 600;
        }
        tr:hover {
            background: #f9f9f9;
        }
        .path {
            font-family: 'Courier New', monospace;
            font-size: 0.9em;
            color: #0071e3;
        }
        .error {
            background: #ffe6e6;
            color: #cc0000;
            padding: 10px;
            border-radius: 8px;
            margin: 10px 0;
        }
    </style>
</head>
<body>
    <h1>🔍 SFL Parser - Results</h1>
    <div class="summary">
        <h2>📊 Summary</h2>
"""
    
    total_files = len(results)
    total_items = sum(r.get("item_count", 0) for r in results if "error" not in r)
    errors = sum(1 for r in results if "error" in r)
    
    html += f"""
        <p><strong>Processed Data:</strong> {total_files}</p>
        <p><strong>Extracted Items:</strong> {total_items}</p>
        <p><strong>Error:</strong> {errors}</p>
        <p><strong>Created:</strong> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
    </div>
"""
    
    for result in results:
        if "error" in result:
            html += f"""
    <div class="file-section">
        <h3>❌ {result['filepath']}</h3>
        <div class="error">Error: {result['error']}</div>
    </div>
"""
            continue
        
        html += f"""
    <div class="file-section">
        <div class="file-header">
            <h3>📄 {result['filename']}</h3>
            <span class="file-type">{result['sfl_type']}</span>
        </div>
        <p><strong>Items:</strong> {result['item_count']}</p>
        <table>
            <thead>
                <tr>
                    <th>#</th>
                    <th>Name/File</th>
                    <th>Details</th>
                    <th>Typ</th>
                </tr>
            </thead>
            <tbody>
"""
        
        for item in result["items"]:
            idx = item.get('index', '?')
            name = item.get('filename') or item.get('name') or '(unbekannt)'
            path = item.get('path', '')
            url = item.get('url', '')
            item_type = item.get('type', 'Item')
            
            details = ''
            if path:
                details = f'<span class="path">{path}</span>'
            elif url:
                details = f'<span class="path">{url}</span>'
            
            icon = '📄'
            if item_type == 'Application':
                icon = '⚙️'
            elif item_type == 'Server':
                icon = '🌐'
            elif item_type in ['Volume', 'Computer']:
                icon = '💾'
            elif item_type == 'Finder Tag':
                icon = '🏷️'
            
            html += f"""
                <tr>
                    <td>{idx}</td>
                    <td>{icon} {name}</td>
                    <td>{details}</td>
                    <td>{item_type}</td>
                </tr>
"""
        
        html += """
            </tbody>
        </table>
    </div>
"""
    
    html += """
</body>
</html>
"""
    
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html)

# ============================================================================
# GUI-KLASSE
# ============================================================================

class SFLParserGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("MacOS SFL Parser")
        self.root.geometry("900x700")
        
        # Variablen
        self.selected_files = []
        self.results = []
        
        # Style
        style = ttk.Style()
        style.theme_use('clam')
        
        # Hauptcontainer
        main_frame = ttk.Frame(root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # Konfiguriere Grid
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(0, weight=1)
        main_frame.rowconfigure(2, weight=1)
        
        # Header
        header_frame = ttk.Frame(main_frame)
        header_frame.grid(row=0, column=0, sticky=(tk.W, tk.E), pady=(0, 10))
        
        title_label = ttk.Label(header_frame, text="🔍 MacOS SFL Parser", 
                               font=('Arial', 18, 'bold'))
        title_label.pack()
        
        subtitle_label = ttk.Label(header_frame, 
                                   text="Parse .sfl3 and .sfl4 files", 
                                   font=('Arial', 10))
        subtitle_label.pack()
        
        # Auswahl-Buttons
        button_frame = ttk.Frame(main_frame)
        button_frame.grid(row=1, column=0, sticky=(tk.W, tk.E), pady=10)
        
        ttk.Button(button_frame, text="📁 Select Files", 
                  command=self.select_files).pack(side=tk.LEFT, padx=5)
        
        ttk.Button(button_frame, text="📂 Select Directory", 
                  command=self.select_directory).pack(side=tk.LEFT, padx=5)
        
        ttk.Button(button_frame, text="🗑️ Empty List", 
                  command=self.clear_list).pack(side=tk.LEFT, padx=5)
        
        # Dateiliste
        list_frame = ttk.LabelFrame(main_frame, text="Chosen Files", padding="5")
        list_frame.grid(row=2, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), pady=10)
        list_frame.columnconfigure(0, weight=1)
        list_frame.rowconfigure(0, weight=1)
        
        # Treeview für Dateien
        self.tree = ttk.Treeview(list_frame, columns=('Typ', 'Größe'), height=10)
        self.tree.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        self.tree.heading('#0', text='Filename')
        self.tree.heading('Typ', text='Type')
        self.tree.heading('Größe', text='Seize')
        
        self.tree.column('#0', width=500)
        self.tree.column('Typ', width=150)
        self.tree.column('Größe', width=100)
        
        # Scrollbar
        scrollbar = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.tree.yview)
        scrollbar.grid(row=0, column=1, sticky=(tk.N, tk.S))
        self.tree.configure(yscrollcommand=scrollbar.set)
        
        # Export-Optionen
        export_frame = ttk.LabelFrame(main_frame, text="Export-Options", padding="10")
        export_frame.grid(row=3, column=0, sticky=(tk.W, tk.E), pady=10)
        
        self.export_html_var = tk.BooleanVar(value=True)
        self.export_json_var = tk.BooleanVar(value=True)
        self.export_csv_var = tk.BooleanVar(value=True)
        
        ttk.Checkbutton(export_frame, text="HTML", 
                       variable=self.export_html_var).pack(side=tk.LEFT, padx=10)
        ttk.Checkbutton(export_frame, text="JSON", 
                       variable=self.export_json_var).pack(side=tk.LEFT, padx=10)
        ttk.Checkbutton(export_frame, text="CSV", 
                       variable=self.export_csv_var).pack(side=tk.LEFT, padx=10)
        
        # Parse-Button
        self.parse_button = ttk.Button(main_frame, text="🚀 Parse files", 
                                       command=self.start_parsing)
        self.parse_button.grid(row=4, column=0, pady=10)
        
        # Fortschritt
        progress_frame = ttk.Frame(main_frame)
        progress_frame.grid(row=5, column=0, sticky=(tk.W, tk.E), pady=10)
        progress_frame.columnconfigure(0, weight=1)
        
        self.progress = ttk.Progressbar(progress_frame, mode='determinate')
        self.progress.grid(row=0, column=0, sticky=(tk.W, tk.E))
        
        self.status_label = ttk.Label(progress_frame, text="Ready")
        self.status_label.grid(row=1, column=0, sticky=tk.W)
        
        # Log-Bereich
        log_frame = ttk.LabelFrame(main_frame, text="Log", padding="5")
        log_frame.grid(row=6, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), pady=10)
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)
        main_frame.rowconfigure(6, weight=1)
        
        self.log_text = scrolledtext.ScrolledText(log_frame, height=8, state='disabled')
        self.log_text.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
    
    def log(self, message):
        """Fügt eine Nachricht zum Log hinzu."""
        self.log_text.configure(state='normal')
        self.log_text.insert(tk.END, f"{datetime.now().strftime('%H:%M:%S')} - {message}\n")
        self.log_text.see(tk.END)
        self.log_text.configure(state='disabled')
    
    def select_files(self):
        """Dateien auswählen."""
        files = filedialog.askopenfilenames(
            title="Choose SFL-Files",
            filetypes=[
                ("SFL Files", "*.sfl3 *.sfl4"),
                ("All Files", "*.*")
            ]
        )
        
        if files:
            for file in files:
                if file not in self.selected_files:
                    self.selected_files.append(file)
                    self.add_file_to_tree(file)
            self.log(f"{len(files)} File(s) added")
    
    def select_directory(self):
        """Verzeichnis auswählen und nach SFL-Dateien suchen."""
        directory = filedialog.askdirectory(title="Choose Folder")
        
        if directory:
            found_files = []
            for root, dirs, files in os.walk(directory):
                for file in files:
                    if file.endswith(('.sfl3', '.sfl4')):
                        filepath = os.path.join(root, file)
                        if filepath not in self.selected_files:
                            self.selected_files.append(filepath)
                            self.add_file_to_tree(filepath)
                            found_files.append(filepath)
            
            if found_files:
                self.log(f"Found {len(found_files)} SFL-Files(s) in '{directory}'")
            else:
                self.log(f"Found no SFL-Files in '{directory}'")
                messagebox.showinfo("No Files", 
                                  "No .sfl3 oder .sfl4 files found")
    
    def add_file_to_tree(self, filepath):
        """Fügt eine Datei zur Treeview hinzu."""
        filename = os.path.basename(filepath)
        file_ext = os.path.splitext(filename)[1]
        sfl_type = detect_sfl_type(filename)
        
        try:
            size = os.path.getsize(filepath)
            size_str = f"{size / 1024:.1f} KB"
        except:
            size_str = "?"
        
        self.tree.insert('', tk.END, text=filename, values=(sfl_type, size_str))
    
    def clear_list(self):
        """Leert die Dateiliste."""
        self.selected_files = []
        for item in self.tree.get_children():
            self.tree.delete(item)
        self.log("List is empty now")
    
    def start_parsing(self):
        """Startet das Parsen in einem separaten Thread."""
        if not self.selected_files:
            messagebox.showwarning("No Files", 
                                 "Please select Files first!")
            return
        
        if not (self.export_html_var.get() or self.export_json_var.get() or self.export_csv_var.get()):
            messagebox.showwarning("No export format", 
                                 "Please select at least one export format!")
            return
        
        # Select output directory
        output_dir = filedialog.askdirectory(title="Select output directory")
        if not output_dir:
            return
        
        # Parsing in separatem Thread starten
        self.parse_button.configure(state='disabled')
        thread = threading.Thread(target=self.parse_files, args=(output_dir,))
        thread.daemon = True
        thread.start()
    
    def parse_files(self, output_dir):
        """Parst alle ausgewählten Dateien."""
        self.results = []
        total = len(self.selected_files)
        
        self.log(f"Start Parsing of {total} file(s)...")
        
        for i, filepath in enumerate(self.selected_files, 1):
            self.status_label.configure(text=f"Parse {i}/{total}: {os.path.basename(filepath)}")
            self.progress['value'] = (i / total) * 100
            
            try:
                result = parse_sfl_file(filepath)
                if result:
                    self.results.append(result)
                    if "error" in result:
                        self.log(f"❌ Error {os.path.basename(filepath)}: {result['error']}")
                    else:
                        self.log(f"✓ {os.path.basename(filepath)}: {result['item_count']} Items")
            except Exception as e:
                self.log(f"❌ Error {os.path.basename(filepath)}: {str(e)}")
                self.results.append({"error": str(e), "filepath": filepath})
        
        # Exportieren
        self.status_label.configure(text="Exporting Results...")
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        try:
            if self.export_json_var.get():
                json_path = os.path.join(output_dir, f"sfl_results_{timestamp}.json")
                export_json(self.results, json_path)
                self.log(f"✓ JSON exported: {os.path.basename(json_path)}")
            
            if self.export_csv_var.get():
                csv_path = os.path.join(output_dir, f"sfl_results_{timestamp}.csv")
                export_csv(self.results, csv_path)
                self.log(f"✓ CSV exported: {os.path.basename(csv_path)}")
            
            if self.export_html_var.get():
                html_path = os.path.join(output_dir, f"sfl_results_{timestamp}.html")
                export_html(self.results, html_path)
                self.log(f"✓ HTML exported: {os.path.basename(html_path)}")
            
            self.status_label.configure(text="✓ Done!")
            self.log(f"✓ All Files successfully processed!")
            
            # Erfolgs-Dialog
            self.root.after(0, lambda: messagebox.showinfo(
                "Fertig", 
                f"All Files successfully processed!\n\n"
                f"Results saved in:\n{output_dir}"
            ))
            
        except Exception as e:
            self.log(f"❌ Error Export: {str(e)}")
            self.root.after(0, lambda: messagebox.showerror("Error", f"Error Export:\n{str(e)}"))
        
        finally:
            self.parse_button.configure(state='normal')
            self.progress['value'] = 0

# ============================================================================
# MAIN
# ============================================================================

def main():
    root = tk.Tk()
    app = SFLParserGUI(root)
    root.mainloop()

if __name__ == "__main__":
    main()
