#!/usr/bin/env python3
"""
start_sfl_parser.py - Automatic launcher for the best available SFL Parser

Developed by: HfPolBW (University of Police Baden-Württemberg)
Purpose: Training and educational purposes
Version: 1.0
Date: October 2025

This launcher automatically attempts to start the GUI.
If Tkinter is not available, it falls back to the CLI version.

Usage:
    python3 start_sfl_parser.py
"""

import sys
import os

def check_tkinter():
    """Checks if Tkinter is available."""
    try:
        import tkinter
        return True
    except ImportError:
        return False

def start_gui():
    """Starts the GUI version."""
    print("🚀 Starting SFL Parser GUI...")
    print()
    try:
        import sfl_parser_gui
        sfl_parser_gui.main()
    except Exception as e:
        print(f"❌ Error starting GUI: {e}")
        print()
        print("💡 Trying CLI version instead...")
        print()
        input("Press Enter to continue...")
        start_cli()

def start_cli():
    """Starts the CLI version."""
    print("🚀 Starting SFL Parser CLI...")
    print()
    try:
        import sfl_parser_cli
        sfl_parser_cli.main()
    except Exception as e:
        print(f"❌ Error starting CLI: {e}")
        sys.exit(1)

def main():
    """Main function."""
    print("=" * 70)
    print("   SFL Parser - Automatic Launcher")
    print("=" * 70)
    print()
    print("Developed by: HfPolBW (University of Police Baden-Württemberg)")
    print("Purpose: Training and educational purposes")
    print()
    
    # Check Tkinter
    if check_tkinter():
        print("✓ Tkinter found - Starting GUI version")
        print()
        print("💡 Tip: For CLI version use:")
        print("   python3 sfl_parser_cli.py")
        print()
        input("Press Enter to start GUI...")
        start_gui()
    else:
        print("⚠️  Tkinter not found - Starting CLI version")
        print()
        print("💡 To use GUI version, install Tkinter:")
        print("   Ubuntu/Debian: sudo apt-get install python3-tk")
        print("   macOS: brew install python-tk")
        print()
        input("Press Enter to start CLI...")
        start_cli()

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nProgram interrupted.")
        sys.exit(0)
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
