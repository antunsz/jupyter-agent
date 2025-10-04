"""File reading utilities for various formats to support AI agent file access."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    import pandas as pd
    HAS_PANDAS = True
except ImportError:
    HAS_PANDAS = False

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

try:
    import PyPDF2
    HAS_PYPDF2 = True
except ImportError:
    HAS_PYPDF2 = False


def read_text_file(file_path: str) -> str:
    """Read a text file and return its content."""
    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
        return f.read()


def read_pdf_file(file_path: str) -> str:
    """Extract text from a PDF file."""
    if not HAS_PYPDF2:
        return "PyPDF2 not installed. Cannot read PDF files."
    
    text = []
    try:
        with open(file_path, 'rb') as f:
            pdf_reader = PyPDF2.PdfReader(f)
            for page_num in range(len(pdf_reader.pages)):
                page = pdf_reader.pages[page_num]
                text.append(f"--- Page {page_num + 1} ---\n{page.extract_text()}")
        return "\n\n".join(text)
    except Exception as e:
        return f"Error reading PDF: {str(e)}"


def read_excel_file(file_path: str) -> Dict[str, Any]:
    """Read an Excel file and return sheet names and data."""
    if not HAS_PANDAS:
        return {"error": "pandas not installed. Cannot read Excel files."}
    
    try:
        excel_file = pd.ExcelFile(file_path)
        sheets = {}
        for sheet_name in excel_file.sheet_names:
            df = pd.read_excel(excel_file, sheet_name=sheet_name)
            sheets[sheet_name] = {
                "shape": df.shape,
                "columns": df.columns.tolist(),
                "head": df.head().to_dict(),
            }
        return {
            "sheets": list(excel_file.sheet_names),
            "data": sheets,
        }
    except Exception as e:
        return {"error": f"Error reading Excel file: {str(e)}"}


def read_csv_file(file_path: str) -> Dict[str, Any]:
    """Read a CSV file and return basic info."""
    if not HAS_PANDAS:
        return {"error": "pandas not installed. Cannot read CSV files."}
    
    try:
        df = pd.read_csv(file_path)
        return {
            "shape": df.shape,
            "columns": df.columns.tolist(),
            "head": df.head().to_dict(),
            "dtypes": df.dtypes.astype(str).to_dict(),
        }
    except Exception as e:
        return {"error": f"Error reading CSV file: {str(e)}"}


def read_image_file(file_path: str) -> Dict[str, Any]:
    """Read image file and return metadata."""
    if not HAS_PIL:
        return {"error": "PIL/Pillow not installed. Cannot read image files."}
    
    try:
        with Image.open(file_path) as img:
            return {
                "format": img.format,
                "mode": img.mode,
                "size": img.size,
                "width": img.width,
                "height": img.height,
            }
    except Exception as e:
        return {"error": f"Error reading image: {str(e)}"}


def get_file_info(file_path: str) -> Dict[str, Any]:
    """Get file information and attempt to read based on extension."""
    if not os.path.exists(file_path):
        return {"error": f"File not found: {file_path}"}
    
    path = Path(file_path)
    extension = path.suffix.lower()
    
    info = {
        "name": path.name,
        "extension": extension,
        "size": os.path.getsize(file_path),
        "path": file_path,
    }
    
    # Text files
    if extension in ['.txt', '.md', '.py', '.json', '.xml', '.yaml', '.yml', '.log']:
        info["type"] = "text"
        info["content"] = read_text_file(file_path)
    
    # PDF files
    elif extension == '.pdf':
        info["type"] = "pdf"
        info["content"] = read_pdf_file(file_path)
    
    # Excel files
    elif extension in ['.xlsx', '.xls', '.xlsm']:
        info["type"] = "excel"
        info["data"] = read_excel_file(file_path)
    
    # CSV files
    elif extension == '.csv':
        info["type"] = "csv"
        info["data"] = read_csv_file(file_path)
    
    # Image files
    elif extension in ['.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp', '.tiff']:
        info["type"] = "image"
        info["metadata"] = read_image_file(file_path)
    
    else:
        info["type"] = "unknown"
        info["message"] = f"Unsupported file type: {extension}"
    
    return info


def list_files_with_info(directory: str) -> List[Dict[str, Any]]:
    """List all files in a directory with basic info."""
    if not os.path.exists(directory):
        return []
    
    files = []
    for root, _, filenames in os.walk(directory):
        for filename in filenames:
            file_path = os.path.join(root, filename)
            try:
                files.append({
                    "name": filename,
                    "path": file_path,
                    "size": os.path.getsize(file_path),
                    "extension": Path(filename).suffix.lower(),
                })
            except Exception:
                continue
    
    return files
