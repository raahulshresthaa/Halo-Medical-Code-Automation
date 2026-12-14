# main.py
import os
import openai
import base64


def _enable_dpi_awareness():
    """Tell Windows this app handles its own scaling. MUST run before tkinter starts.

    Without it Python runs DPI-unaware: Windows renders the window at 96 dpi and then
    stretches the bitmap to the display's scaling, which is why the app looks soft or
    blurred on a laptop set to 125%/150%. It also makes tk's own 'scaling' value a guess
    rather than a measurement, so window sizes and font sizes drift apart.

    Silently does nothing off Windows, or on Windows too old for the call.
    """
    try:
        import ctypes
        try:
            # Windows 8.1+: 1 = system DPI aware, which is what tk can actually honour.
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            # Vista to Windows 8.
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception as e:
        print(f"Could not set DPI awareness (not fatal): {e}")


_enable_dpi_awareness()

import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, Toplevel
import ttkbootstrap as ttk
from ttkbootstrap.constants import *
from PIL import Image, ImageTk
import datetime
import threading
import tempfile
import sys
import sqlite3
import json
import re
# Import TkinterDnD for drag-and-drop functionality
import tkinterdnd2
from tkinterdnd2 import DND_FILES, TkinterDnD
from collections import defaultdict
import time
# NOTE: matplotlib and analysis_tab are deliberately NOT imported here. Importing
# matplotlib costs roughly 1.5s and nothing outside the Results Analysis tab uses it,
# so it is imported lazily when that tab is first opened (see build_analysis_tab).
from generate_code_logic import (
    order_quantity_too_high, MAX_ORDER_QUANTITY,
    generate_bespoke_codes,
    generate_insole_codes,
    generate_afo_codes,
    generate_modular_codes,
    generate_kafo_codes,
    generate_repairs_codes,
    generate_adapts_and_modifications_codes,
    merge_code_strings,
    parse_content_dict,
    detect_missed_pair,
    tariff_wales_customer_nos,
    get_customer_no,
    drop_codes_covered_by_tariff,
    external_document_number,
    external_document,
    HACKNEY_ARK,
    BASINGSTOKE,
)
from config_files import config_path, config_write_path
from bank_holidays import bank_holiday_ranges
from NavApi import create_sales_order, parse_pre_app_date, find_existing_order, TEST_COMPANY_LABEL
from sharepoint_production import (create_production_order, quantity_and_extremity,
                                   nav_patient_number, missing_settings_files)
import concurrent.futures
import requests.exceptions
import urllib.parse

# Version number
VERSION = "8.1.0"

# Centralized dictionary for model IDs
MODEL_IDS = {
    "Insoles": "InsoleFullReaderV22",
    "AFOs": "AfoReaderV18",
    "Bespoke": "BespokeReaderFullV25",
    "Modular": "ModularReaderFullV15",
    "Kafo": "KafoFormReaderV3",
    "Repairs": "RepairsReaderV2",
    "A&M": "AdaptsAndModificationsV2"
}

# Group definitions for processing extracted fields (from config.py)
BESPOKE_GROUPS = {
    "General Operations": [
        "additional info upper", "additional info soling", "additional info adaptions",
    ],
    "Modelling": [
        "wedge heel internal right", "wedge heel internal left", "wedge sole internal right", "wedge sole internal left", "wedge toe internal right", "wedge toe internal left",
        "round toe", "nature toe",
    ],
    "Patterns": [
        "ankle height", "straps med", "straps lat",
        "right heel retaining strap", "left heel retaining strap",
        "right spur retaining strap", "left spur retaining strap",
        "padded right", "padded left",
        "right t strap", "left t strap",
        "right y strap", "left y strap", "right double decker", "left double decker",
    ],
    "Click & Close": [
        "padded right", "padded left", "straps med", "straps lat",
        "right t strap", "left t strap",
        "right y strap", "left y strap", "right double decker", "left double decker",
        "lining on steam", "lining tan plush", "lining black plush", "lining tan kip", "lining sheepskin",
        "diabetic rim right", "diabetic rim left", "standard toe puff right", "standard toe puff left", "none toe puff right", "none toe puff left"
    ],
    "Lasting": [
        "ankle height",
        "stiffener high right medial", "stiffener high right lateral",
        "stiffener high left lateral", "stiffener high left medial",
        "stiffener elongated right medial", "stiffener elongated right lateral",
        "stiffener elongated left lateral", "stiffener elongated left medial",
        "stiffener padded right", "stiffener padded left",
    ],
    "Finishing": [
        "Raise Left Heel Height",
        "Raise Left Joint Height", "Raise Left Toe End Height", "Raise Right Heel Height",
        "Raise Right Joint Height", "Raise Right Toe End Height",
        "right elongation full", "left elongation full",
        "right elongation half", "left elongation half", "right elongation med",
        "left elongation med", "right elongation lat", "left elongation lat",
        "5/16 backstop", "1/4 backstop", "right 5/16 round", "left 5/16 round",
        "right 1/4 round", "left 1/4 round", "right 3/16x9/16", "left 3/16x9/16",
        "right rizzoli", "left rizzoli",
        "socket med right", "socket med left", "socket lat right", "socket lat left", "socket double right", "socket double left",
        "left floated heel length", "left floated sole length", "right floated heel length", "right floated sole length",
        "right medial floated heel", "left medial floated heel", "floated lat right", "floated lat left",
        "left wedges heel length","right wedges heel length", "right wedges sole length", "left wedges sole length",
        "wedge toe right", "wedge toe left", "wedge p heel right", "wedge p heel left", "wedge n heel right", "wedge n heel left",
        "right standard rocker", "left standard rocker", "left plr rocker",
        "right plr rocker", "right two point rocker", "left two point rocker",
        "toe protector right", "toe protector left", "welt protector right", "welt protector left", "height on apex",
        "right heel retaining strap", "left heel retaining strap",
        "right spur retaining strap", "left spur retaining strap",
        "straps med", "straps lat",
        "eva pyramid", "eva morflex", "eva dogtooth", "eva wavy", "svig", "welted",
        "Sole Additions Left Toe Tips", "Sole Additions Right Toe Tips",
        "Sole Additions Left Toe Caps", "Sole Additions Right Toe Caps",
        "Sole Additions Left Stick on Soles", "Sole Additions Right Stick on Soles",
        "heel tips right", "heel tips left",
        "Sole Stiffeners Left Carbon Fibre", "Sole Stiffeners Left Steel",
        "Sole Stiffeners Right Steel", "Sole Stiffeners Right Carbon Fibre",
    ],
    "Insole Room": [
        "no insole", "3mm poron", "6mm poron", "9mm poron", "custom tci required",

        "insole type adult", "insole type paed", "insole type uni lat r", "insole type uni lat l", "insole pair",
        "insole type tci", "insole type simple", "insole type hand mould", "insole type cradle",
        "base a65 high", "base a50 med", "base a40 low", "base hd pzote",
        "base a40/25/80", "base a30/20/80", "base poly", "base cork",
        "base carbon 1.5mm", "base carbon 3mm", "base grey poron 3mm", "base grey poron 6mm",
        "men's wide template", "men's narrow template", "ladies wide template",
        "ladies narrow template", "child template", "template custom",
        "insole length three quarter", "insole length sulcus", "insole length full",
        "insole thickness 2", "insole thickness 3", "insole thickness 6",
        "heel cup flat", "heel cup 12mm", "heel cup 16mm", "heel cup 20mm",
        "arch flexibility non", "arch flexibility low", "arch flexibility semi", "arch flexibility flexible",
        "additional info modeling",
        "right valgus pad 3mm", "left valgus pad 3mm", "right valgus pad 6mm", "left valgus pad 6mm",
        "right heel pad 3mm", "left heel pad 3mm", "right heel pad 6mm", "left heel pad 6mm",
        "right mortons extension", "left mortons extension",
        "right reverse mortons extension", "left reverse mortons extension",
        "right met bar", "left met bar", "right met dome", "left met dome",
        "additional info additions",
        "left medial rearfoot posting", "right medial rearfoot posting",
        "left lateral rearfoot posting", "right lateral rearfoot posting",
        "left medial forefoot posting", "left lateral forefoot posting",
        "right medial forefoot posting", "right lateral forefoot posting",
        "left medial kirby skive posting", "left lateral kirby skive posting",
        "right medial kirby skive posting", "right lateral kirby skive posting",
        "right heel raise posting", "right heel raise",
        "left heel raise posting", "left heel raise",
        "right 1st met head", "left 1st met head", "right 5th met head", "left 5th met head",
        "right all mets", "left all mets", "right 1st met ray", "left 1st met ray",
        "right 5th met ray", "left 5th met ray",
        "right custom hole and plug", "left custom hole and plug",
        "right navicular sweet spot", "left navicular sweet spot",
        "additional info cut outs",
        "no lining", "soft poron 1.6mm", "soft poron 3mm", "soft poron 6mm",
        "medium poron 1.6mm", "medium poron 3mm", "medium poron 6mm",
        "firm memory foam poron 1.6mm", "firm memory foam poron 3mm", "firm memory foam poron 6mm",
        "no top cover", "vinyl black", "on steam", "microfibre brown",
        "multi ld eva 1.5mm", "black ld eva 1.5mm", "black ld eva 3mm",
        "spenco 1.5mm", "spenco 3mm", "additional info top cover"
    ],
}

MODULAR_GROUPS = {
    "General Operations": [
        "additional info upper", "additional info soling", "additional info adaptions",
    ],
    "Modelling": [
        "round toe", "nature toe",
    ],
    "Patterns": [
        "right heel retaining", "left heel retaining", "right spur retaining", "left spur retaining",
        "padded right", "padded left",
        "right t strap", "left t strap", "right y strap", "left y strap",
        "right doubledecker", "left doubledecker", 
        "straps med", "straps lat",
        "ankle height",
    ],
    "Click & Close": [
        "padded right", "padded left",
        "right t strap", "left t strap", "right y strap", "left y strap",
        "right doubledecker", "left doubledecker", 
        "straps med", "straps lat",
        "diabetic rim right", "diabetic rim left", "standard toe puff right", "standard toe puff left", "none toe puff right", "none toe puff left",
        "lining onsteam", "sheepskin lining", "lining tan plush", "lining black plush", "lining tan kip"
    ],
    "Lasting": [
        "ankle height"
    ],
    "Finishing": [
        "right heel external raise", "left heel external raise", "right sole external raise", "left sole external raise", "right toe height", "left toe height",
        "right elongation full", "left elongation full", "right elongation half", "left elongation half",
        "right elongation med", "left elongation med", "right elongation lat", "left elongation lat",
        "right 5/16 round", "left 5/16 round", "right 1/4 round", "left 1/4 round",
        "right 3/16x9/16", "left 3/16x9/16", "right rizzoli", "left rizzoli",
        "5/16 round b/stop", "1/4 round b/stop", 
        "right socket medial", "left socket medial", "right socket lateral", "left socket lateral", "right socket double", "left socket double",
        "right floated heel length", "left floated heel length", "right floated sole length", "left floated sole length",
        "right floated medial", "left floated medial", "right floated lateral", "left floated lateral",
        "right wedges heel length", "left wedges heel length", "right wedges sole length", "left wedges sole length",
        "right wedge toe", "left wedge toe", "right wedge p heel ", "left wedge p heel", "right wedge n heel", "left wedge n heel",
        "right rocker standard", "left rocker standard", "right rocker plr",
        "left rocker plr", "right rocker two point", "left rocker two point",
        "right rocker toe protector", "left rocker toe protector",
        "right rocker welt protector", "left rocker welt protector", "height on apex",
        "right heel retaining", "left heel retaining", "right spur retaining", "left spur retaining",
        "commando soling", "eva pyramid", "eva morflex",
        "right carbon sole stiffener", "left carbon sole stiffener",
        "right steel sole stiffener", "left steel sole stiffener",
    ],
    "Insole Room": [
        "no insole", "3mm poron", "6mm poron", "9mm poron", "custom tci required",
        "insole type tci", "insole type simple", "insole type cradle", "insole type hand mould",
        "insole type adult", "insole type paed", "insole type uni lat r", "insole type uni lat l",
        "insole pair", "men's wide template", "men's narrow template", "ladies wide template",
        "ladies narrow template", "child template", "custom template", "insole length three quarters", "insole length sulcus",
        "insole length full", "insole thickness 2", "insole thickness 3", "insole thickness 6",
        "heel cup flat", "heel cup 12mm", "heel cup 16mm", "heel cup 20mm",
        "arch flexibility non", "arch flexibility low", "arch flexibility semi", "arch flexibility flexible",
        "base a65 high", "base a50 med", "base a40 low", "base hd pzote",
        "base a40/25/80", "base a30/20/80", "base poly", "base cork",
        "base carbon 1.5mm", "base carbon 3mm", "base grey poron 3mm", "base grey poron 6mm",
        "additional info modeling",
        "right valgus pad 3mm", "left valgus pad 3mm", "right valgus pad 6mm", "left valgus pad 6mm",
        "left heel pad 6mm", "right heel pad 6mm", "right heel pad 3mm", "left heel pad 3mm",
        "right met bar", "left met bar", "right met dome", "left met dome",
        "right mortons extension", "left mortons extension",
        "right reverse mortons extension", "left reverse mortons extension",
        "additional info additions",
        "left medial rearfoot posting", "right medial rearfoot posting",
        "left lateral rearfoot posting", "right lateral rearfoot posting",
        "left medial forefoot posting", "left lateral forefoot posting",
        "right medial forefoot posting", "right lateral forefoot posting",
        "left medial kirby skive posting", "left lateral kirby skive posting",
        "right medial kirby skive posting", "right lateral kirby skive posting",
        "right heel raise", "left heel raise",
        "heel raise r posting", "heel raise l posting",
        "right 1st met head", "left 1st met head", "right 5th met head", "left 5th met head",
        "right 1st met ray", "left 1st met ray", "right 5th met ray", "left 5th met ray",
        "left navicular sweet spot", "right navicular sweet spot",
        "right custom hole and plug", "left custom hole and plug",
        "right all mets", "left all mets",
        "additional info cut outs",
        "vinyl black", "microfibre brown", "multi ld eva 1.5mm", "black ld eva 1.5mm",
        "black ld eva 3mm", "spenco 1.5mm", "spenco 3mm", "on steam",
        "no top cover", "no lining", "additional info top cover",
        "soft poron 1.6mm", "soft poron 3mm", "soft poron 6mm",
        "medium poron 1.6mm", "medium poron 3mm", "medium poron 6mm",
        "firm memory foam poron 1.6mm", "firm memory foam poron 3mm", "firm memory foam poron 6mm"
    ],
}


# Map model names to their groups
MODEL_GROUPS = {
    "Bespoke": BESPOKE_GROUPS,
    "Modular": MODULAR_GROUPS,
    # Work tickets are only generated for Bespoke and Modular forms
}

if getattr(sys, 'frozen', False):
    base_path = os.path.dirname(sys.executable)
else:
    base_path = os.path.dirname(os.path.abspath(__file__))

# Database paths
customers_db_path = os.path.join(base_path, 'databases', 'clinic_nav_sell_to.db')
clinician_db_path = os.path.join(base_path, 'databases', 'clinician_nav_contacts.db')
missing_db_path = os.path.join(base_path, 'databases', 'missing_contacts.db')
release_times_db_path = os.path.join(base_path, 'databases', 'clinic_release_times.db')
holidays_db_path = os.path.join(base_path, 'databases', 'holidays.db')

def determine_order_category_code(model_id, fields_data):
    if model_id == MODEL_IDS['Insoles']:
        # Existing Insoles logic remains unchanged
        insole_type = None
        if fields_data.get('insole type tci', '').lower() == 'selected':
            insole_type = 'tci'
        elif fields_data.get('insole type cradle', '').lower() == 'selected':
            insole_type = 'cradle'
        elif fields_data.get('insole type simple', '').lower() == 'selected':
            insole_type = 'simple'
        elif fields_data.get('insole type hand mould', '').lower() == 'selected':
            insole_type = 'handmould'
        
        # Hand mould, polypropylene and carbon insoles are moulded. The base is read from the
        # tick-box fields ('base poly', 'base carbon 1.5mm', 'base carbon 3mm'): this used to look
        # for a single 'base' field, which the reader never produces, so until Sep 2026 every one
        # of these went to NAV as MILLED INSOLES.
        # A simple insole with a carbon base stays SIMPLE INSOLE: 4S833762 (simple, carbon plates)
        # went as MOULDED INSOLE and the code checker said it's a simple (Oct 2026). A poly base is
        # always moulded - there is no such thing as a simple poly insole.
        poly_base = fields_data.get('base poly', '').lower() == 'selected'
        carbon_base = any(value.lower() == 'selected'
                          for key, value in fields_data.items()
                          if key.lower().startswith('base carbon'))
        if poly_base:
            return 'MOULDED INSOLE'
        elif insole_type == 'simple':
            return 'SIMPLE INSOLE'
        elif insole_type == 'handmould' or carbon_base:
            return 'MOULDED INSOLE'
        else:
            # tci, cradle, handmould, or unset — milled catch-all
            return 'MILLED INSOLES'
    
    elif model_id == MODEL_IDS['AFOs']:
        return 'PLASTICS/AFO'
    
    elif model_id == MODEL_IDS['Bespoke']:
        if fields_data.get('insole type tci', '').lower() == 'selected':
            return 'BESPOKE/TCI'
        return 'BESPOKE'
    
    elif model_id == MODEL_IDS['Modular']:
        if fields_data.get('insole type tci', '').lower() == 'selected':
            return 'MODULAR/TCI'
        return 'MODULAR'
    
    elif model_id == MODEL_IDS['Kafo']:
        return 'PLASTICS/ KAFO'
    
    elif model_id == MODEL_IDS['Repairs']:
        return 'REPAIRS PLASTIC'
    
    elif model_id == MODEL_IDS['A&M']:
        return 'ADAPTION'
    
    else:
        return 'UNKNOWN'

# Functions to get all clinics and clinicians
def get_all_clinics():
    conn = sqlite3.connect(customers_db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT Docuware_Clinic_Name, Sell_to_Customer_No FROM customers")
    clinics = cursor.fetchall()
    conn.close()
    return clinics

def get_all_clinicians():
    conn = sqlite3.connect(clinician_db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT \"Docuware Clinician Name\", \"NAV Contact No\" FROM clinician_contacts")
    clinicians = cursor.fetchall()
    conn.close()
    return clinicians


def get_clinician_name(prescriber_no):
    """Retrieve clinician name from the database using prescriber number."""
    conn = sqlite3.connect(clinician_db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT \"Docuware Clinician Name\" FROM clinician_contacts WHERE \"NAV Contact No\" = ?", (prescriber_no,))
    result = cursor.fetchone()
    conn.close()
    return result[0] if result else "Unknown"

def get_clinic_name(customer_no):
    """Retrieve clinic name from the database using customer number."""
    conn = sqlite3.connect(customers_db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT Docuware_Clinic_Name FROM customers WHERE Sell_to_Customer_No = ?", (customer_no,))
    result = cursor.fetchone()
    conn.close()
    return result[0] if result else "Unknown"

# To fix blurriness on some displays
try:
    from ctypes import windll
    windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass

# Add this new function here
def on_closing():
    exit_button.invoke()

# Azure Form Recognizer imports
from azure.core.credentials import AzureKeyCredential
from azure.ai.formrecognizer import DocumentAnalysisClient

 
def get_form_type_from_model_id(model_id):
    """
    Returns a friendly string for naming files based on the provided model_id.
    """
    # Reverse the MODEL_IDS dictionary to map model IDs back to form types
    id_to_type = {v: k.lower() for k, v in MODEL_IDS.items()}
    return id_to_type.get(model_id, 'unknown')

def ensure_customers_table():
    """Ensure the customers table exists in the database."""
    conn = sqlite3.connect(customers_db_path)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS customers (
            Docuware_Clinic_Name TEXT PRIMARY KEY,
            Sell_to_Customer_No TEXT NOT NULL
        )
    ''')
    conn.commit()
    conn.close()

def ensure_missing_contacts_table():
    """Ensure the missing_entries table exists in missing_contacts.db."""
    conn = sqlite3.connect(missing_db_path)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS missing_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            type TEXT NOT NULL,
            name TEXT NOT NULL
        )
    ''')
    # Dec 2026: the AutoDocRefs of the forms that found each missing contact, so they can be
    # run again once it's added. Added to the existing database here; rows from before have
    # none. Older copies of the app still work with it - they just don't fill it in.
    columns = [row[1] for row in cursor.execute("PRAGMA table_info(missing_entries)")]
    if 'auto_doc_refs' not in columns:
        try:
            cursor.execute("ALTER TABLE missing_entries ADD COLUMN auto_doc_refs TEXT DEFAULT ''")
        except sqlite3.OperationalError as e:
            # Another copy of the app added it at the same moment, or the file is read-only.
            print(f"Could not add the AutoDocRef column to Missing Contacts: {e}")
    conn.commit()
    conn.close()


def missing_contacts_has_refs(cursor):
    return 'auto_doc_refs' in [row[1] for row in cursor.execute("PRAGMA table_info(missing_entries)")]


def add_missing_contact(type, name, auto_doc_ref=None):
    """Add a missing clinic or clinician to missing_contacts.db if not already there, with the
    AutoDocRef of the form that found it. If it's already there, this form's AutoDocRef is added
    to its list - every form that stopped for it needs running again once it's fixed."""
    ensure_missing_contacts_table()
    ref = (auto_doc_ref or '').strip()
    if ref.upper() == 'N/A':
        ref = ''
    conn = sqlite3.connect(missing_db_path)
    cursor = conn.cursor()
    has_refs = missing_contacts_has_refs(cursor)
    if has_refs:
        cursor.execute("SELECT id, auto_doc_refs FROM missing_entries WHERE type = ? AND name = ?", (type, name))
    else:
        cursor.execute("SELECT id, '' FROM missing_entries WHERE type = ? AND name = ?", (type, name))
    row = cursor.fetchone()
    if row is None:
        if has_refs:
            cursor.execute("INSERT INTO missing_entries (type, name, auto_doc_refs) VALUES (?, ?, ?)",
                           (type, name, ref))
        else:
            cursor.execute("INSERT INTO missing_entries (type, name) VALUES (?, ?)", (type, name))
    elif has_refs and ref:
        refs = [r for r in (row[1] or '').split(', ') if r]
        if ref not in refs:
            cursor.execute("UPDATE missing_entries SET auto_doc_refs = ? WHERE id = ?",
                           (', '.join(refs + [ref]), row[0]))
    conn.commit()
    conn.close()

def ensure_holidays_table():
    """Ensure the holiday date-range table exists."""
    conn = sqlite3.connect(holidays_db_path)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS holidays (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL,
            description TEXT
        )
    ''')
    conn.commit()
    conn.close()

def parse_user_date(date_str):
    """Parse DD/MM/YYYY or YYYY-MM-DD into a date. Returns None on failure."""
    if not date_str or not str(date_str).strip():
        return None
    s = str(date_str).strip()
    for fmt in ('%d/%m/%Y', '%Y-%m-%d', '%d/%m/%y'):
        try:
            return datetime.datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None

def correct_creation_date_year(read_date, today=None):
    """Put right a creation date whose year can't be true, keeping the day and month.

    Forms are processed within weeks of being written, so a creation date more than a year old,
    or months in the future, means the year was misread - usually a 2-digit year with digits
    missing ("1/9/20" for 1/9/2026). The day and month are kept and the year becomes this year, or
    last year if this year would put the date in the future. Anything plausible is returned
    unchanged, including forms from last year being re-run. A date only a few weeks ahead is left
    alone too: that is more likely a slip in the day or month, and moving it back a whole year
    would make it worse.
    """
    today = today or datetime.date.today()
    if today - datetime.timedelta(days=366) <= read_date <= today + datetime.timedelta(days=60):
        return read_date
    for year in (today.year, today.year - 1):
        try:
            candidate = read_date.replace(year=year)
        except ValueError:  # 29 February in a non-leap year
            candidate = read_date.replace(year=year, day=28)
        if candidate <= today:
            return candidate
    return read_date


def check_pre_app_date(pre_app_date, creation_dt, delivery_dt):
    """Decide whether a pre-app date (YYYY-MM-DD) can go on NAV.

    Returns (date, short, note): the date to send and no text, or None and the query to raise.
    A date before the form was created is impossible (Dec 2026: clinics typed "16/01/2026" for
    2027), and one before the delivery date is too soon for the order to be made. Neither goes on
    NAV - the field is left blank - and the right date is never guessed: the clinic is asked.
    """
    if not pre_app_date:
        return None, None, None
    pre_app_dt = datetime.date.fromisoformat(pre_app_date)
    if pre_app_dt < creation_dt:
        short = "Raise a query with clinic - pre-app date is before the form was created"
        reason = (f"The form says the appointment is {format_date_display(pre_app_dt)}, but it was "
                  f"created on {format_date_display(creation_dt)}.")
    elif pre_app_dt < delivery_dt:
        short = "Raise a query with clinic - pre-app date is too soon"
        reason = (f"The appointment is {format_date_display(pre_app_dt)}, but the order needs until "
                  f"{format_date_display(delivery_dt)}.")
    else:
        return pre_app_date, None, None
    return None, short, f"{short}. {reason} The pre-app date has been left blank on NAV."


# Letters that start a hospital ID, so are never split from the number that follows them
# (RWH123456, RWHT1234567, Rwh1234567, DIS123456...). Seen in the logs, Nov 2026.
HOSPITAL_ID_PREFIXES = ('RWH', 'DIS', 'GEH', 'MRN')


def is_written_name(text):
    """True for a name written normally - capital first, then lower case (Jane, O'Neil,
    Mary-Jane, Zoë) - and not the letters of a hospital ID."""
    if text.upper().startswith(HOSPITAL_ID_PREFIXES):
        return False
    return text == text.title() and any(c.islower() for c in text)


def move_number_after_name(patient_name):
    """Move a hospital number written between the names to the end ("Jane 1234567 Smith" ->
    "Jane Smith 1234567"), which the team used to do by hand in NAV.

    Mostly PCH, W. Suffolk and Doddington, but the pattern is the trigger, so there is no clinic
    list to keep up to date. Only a single plain number of 5+ digits with a name either side is
    moved. Anything else is returned unchanged: a number already first or last (Kingston puts it
    first on purpose), a short stray digit, two numbers, or letters mixed with digits.

    A number of 5+ digits stuck to a name with no space ("Jane1234567 Smith", BP689974) is split
    off first, so it is then moved like any other. Only a name written normally (capital first,
    then lower case, e.g. Jane, O'Neil, Mary-Jane) is split: hospital IDs that start with letters
    (RWH123456, Rwh1234567, DIS123456...) are left whole, and so is anything in capitals.
    """
    words = []
    for word in patient_name.split():
        stuck = (re.fullmatch(r'(\D*[^\W\d_])(\d{5,})', word)
                 or re.fullmatch(r'(\d{5,})([^\W\d_]\D*)', word))
        name = stuck and next(part for part in stuck.groups() if not part.isdigit())
        if stuck and is_written_name(name):
            words.extend(stuck.groups())
        else:
            words.append(word)
    if len(words) != len(patient_name.split()):
        patient_name = ' '.join(words)  # a stuck number was split off
    with_digits = [i for i, word in enumerate(words) if any(c.isdigit() for c in word)]
    if len(with_digits) != 1:
        return patient_name
    position = with_digits[0]
    if not 0 < position < len(words) - 1:
        return patient_name
    if not (words[position].isdecimal() and len(words[position]) >= 5):
        return patient_name
    number = words.pop(position)
    return ' '.join(words + [number])


# One code line from the AI: B54C, B55B x2, P15 x4, D14/A, TARIFF TCI'S x2, WALES-POLYPROP, BNS45.
# Capitals, digits, spaces and / ' & - only, optional "x N" - so a sentence never matches.
CODE_LINE = re.compile(r"[A-Z0-9][A-Z0-9 /'&-]{0,39}?(\s*[xX]\s*\d+)?")
# "**Final Codes:**", "Final codes:", "**Final Codes**:" - it must have the colon, so "the final
# codes stay the same" in the AI's working out is never taken for the heading.
FINAL_CODES_HEADING = re.compile(r"\**[ \t]*final codes[ \t]*(?:\*\*[ \t]*:|:[ \t]*\*\*|:)", re.IGNORECASE)


def extract_final_codes(reply):
    """The code lines from the AI's reply, and the reply rebuilt with the heading put back if it
    was missing (None if nothing needed putting back).

    Normally the codes come after the LAST "**Final Codes:**" (any capitals, with or without the
    bold or colon), one per line, up to the first blank or "----" line.

    Dec 2026: sometimes the AI replies with ONLY the code list and no heading (AFOs A1436625,
    MT934201, and 3 in the October crawl). The app read that as "no codes" and uploaded the order
    with no code lines.
    Now, with no heading, the lines at the very end of the reply are used IF every one of them
    looks like a code - a reply that ends in a sentence still gives no codes.
    """
    reply = reply or ''
    headings = list(FINAL_CODES_HEADING.finditer(reply))
    if headings:
        codes = []
        for line in reply[headings[-1].end():].strip().split('\n'):
            stripped = line.strip()
            if not stripped or all(c == '-' for c in stripped):
                break  # stop at a blank or separator line
            codes.append(stripped)
        return codes, None
    lines = reply.rstrip().split('\n')
    codes = []
    while lines and CODE_LINE.fullmatch(lines[-1].strip()):
        codes.insert(0, lines.pop().strip())
    if not codes:
        return [], None
    note = "The AI left out the Final Codes heading - the codes were read from the end of its reply."
    rebuilt = '\n'.join(lines).rstrip()
    rebuilt = (rebuilt + "\n\n" if rebuilt else "") + f"({note})\n\n**Final Codes:**\n" + '\n'.join(codes)
    print(note)
    return codes, rebuilt


def format_date_display(iso_or_date):
    """Format YYYY-MM-DD or date as DD/MM/YYYY for the UI."""
    if isinstance(iso_or_date, datetime.date):
        return iso_or_date.strftime('%d/%m/%Y')
    try:
        return datetime.datetime.strptime(str(iso_or_date)[:10], '%Y-%m-%d').date().strftime('%d/%m/%Y')
    except ValueError:
        return str(iso_or_date)

def get_holiday_ranges():
    """Return list of (start_date, end_date) as datetime.date: England bank holidays (worked out
    by bank_holidays.py) plus the ranges in holidays.db (the Holiday tab)."""
    ensure_holidays_table()
    ranges = bank_holiday_ranges()
    conn = sqlite3.connect(holidays_db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT start_date, end_date FROM holidays")
    for start_s, end_s in cursor.fetchall():
        try:
            start = datetime.datetime.strptime(start_s, '%Y-%m-%d').date()
            end = datetime.datetime.strptime(end_s, '%Y-%m-%d').date()
            ranges.append((start, end))
        except ValueError:
            continue
    conn.close()
    return ranges

def is_holiday_date(d, holiday_ranges=None):
    """True if date d falls in any configured holiday range (inclusive)."""
    if holiday_ranges is None:
        holiday_ranges = get_holiday_ranges()
    for start, end in holiday_ranges:
        if start <= d <= end:
            return True
    return False

def is_working_day(d, holiday_ranges):
    """Monday to Friday, and not in a holiday range."""
    return d.weekday() < 5 and not is_holiday_date(d, holiday_ranges)

def add_working_days(start, days, holiday_ranges=None):
    """The date `days` working days after `start`, skipping weekends and holidays.

    A start on a weekend or holiday counts as the next working day, so a form made on
    Saturday or Sunday gets the same date as one made on the Monday. Monday + 10 working
    days is the Monday two weeks later. The answer is always a working day.
    """
    if holiday_ranges is None:
        holiday_ranges = get_holiday_ranges()
    d = start
    # Safety cap so a bad open-ended holiday range cannot loop forever
    for _ in range(3660):
        if is_working_day(d, holiday_ranges):
            break
        d += datetime.timedelta(days=1)
    counted = 0
    for _ in range(3660):
        if counted >= days:
            break
        d += datetime.timedelta(days=1)
        if is_working_day(d, holiday_ranges):
            counted += 1
    return d

def log_delivery_date(log_file_path, creation_dt, working_days, delivery_dt):
    """Log how the delivery date was worked out."""
    text = (f"Delivery date: {format_date_display(delivery_dt)} "
            f"({working_days} working days from creation date {format_date_display(creation_dt)})")
    print(text)
    if log_file_path:
        try:
            with open(log_file_path, 'a', encoding='utf-8') as f:
                f.write(text + "\n")
        except Exception as e:
            print(f"Warning: could not write delivery date to log: {e}")

def match_form_confirmation(form_confirmation, form_to_model):
    """Match the extracted 'form confirmation' text to a reader model ID.

    An exact match is too brittle: the reader picks up notes written on the page and
    the casing varies, so the value arrives as e.g. "AFO Prescription form please code
    other form". So look for the form name anywhere in the value, ignoring case.

    The word boundary matters. "KAFO Prescription Form" contains the letters of
    "AFO Prescription Form", so a plain substring test would read every KAFO as an AFO.
    \\b prevents that - inside "KAFO" there is no boundary before "AFO". Longest names
    are tried first as a second safeguard.

    Returns the model ID, or None if nothing matched.
    """
    for name in sorted(form_to_model, key=len, reverse=True):
        if re.search(r'\b' + re.escape(name), form_confirmation, re.IGNORECASE):
            return form_to_model[name]
    return None


PAGES_PER_FORM = 2  # current AFO template: the prescription page + the annotations page


def print_extracted_fields(fields_data, limit=120):
    """Print everything Azure read from a PDF, so a failed read can be diagnosed from the
    terminal. Until now these failures only showed a popup, and the terminal went quiet
    straight after 'Using model ID', with nothing to say what had gone wrong."""
    if not fields_data:
        print("  Azure read no fields at all from this PDF.")
        return
    print(f"  What Azure did read ({len(fields_data)} field(s)):")
    for name, value in fields_data.items():
        # Only line breaks are flattened. Spacing is left exactly as read - a doubled space
        # inside a title is one of the things that stops it matching.
        text = str(value).replace('\r', ' ').replace('\n', ' ')
        if len(text) > limit:
            text = text[:limit] + '...'
        print(f"    {name}: {text}")

# The title of an AFO form, as it appears in the PDF's own text.
# - (?<![Kk]) so a KAFO form is not taken for an AFO.
# - No \b before "AFO": the PDF text runs neighbouring words together, so the title really
#   arrives as "FixedTypeAFO Prescription Form" and a word boundary would never match it.
# - \s+ because the gaps between the words are sometimes two spaces.
AFO_TITLE = re.compile(r'(?<![Kk])AFO\s+Prescription\s+Form', re.IGNORECASE)


def read_previous_runs(log_file_path):
    """How many runs today's log for this order already holds, and the time of the latest one
    (HH:MM), or (0, None) if there is no log yet."""
    try:
        with open(log_file_path, encoding='utf-8', errors='replace') as f:
            text = f.read()
    except OSError:
        return 0, None
    times = re.findall(r'^Date and Time: \d{4}-\d{2}-\d{2} (\d{2}:\d{2})', text, re.MULTILINE)
    return max(len(times), 1 if text.strip() else 0), (times[-1] if times else None)


def pdf_first_page_text(pdf_file_path):
    """The PDF's own text from page 1, or '' if it has none (a scan) or can't be read. A backup
    for things printed on the form that the reader may not pick up as a field."""
    if not pdf_file_path:
        return ''
    try:
        import PyPDF2
        return PyPDF2.PdfReader(pdf_file_path).pages[0].extract_text() or ''
    except Exception as e:
        print(f"Could not read the PDF's text ({e})")
        return ''


def split_multi_form_pdf(pdf_file_path, pages_per_form=PAGES_PER_FORM):
    """Split a PDF holding several stacked AFO prescriptions into one temp PDF per form.

    Clinics sometimes staple two AFO prescriptions into a single PDF (giving 4 pages).
    The Azure reader only ever looks at the first form, so the second device was
    silently never coded or uploaded - a whole missing order, not just a missing code.

    ONLY AFO PDFs are split. This was first written for any PDF with an even page count,
    which also caught every bespoke and modular PDF: those are a footwear form followed by
    an insole form, and the footwear reader is built to read BOTH halves together as one
    order. Split in two, each half failed to read ("Form 1 of 2 in this PDF could not be
    read"). So a PDF is only split when its first page is an AFO form. A PDF with no
    readable text (a scan) is never split either, which is how every PDF was handled
    before the splitter existed.

    Returns a list of temp file paths, one per form, ONLY when the PDF clearly holds
    more than one. Returns [] when it holds a single form (or is an unexpected length,
    e.g. the older 3-page template) so the caller processes the original untouched.
    The caller must delete the returned files.
    """
    try:
        import PyPDF2  # imported lazily so it stays off the startup path
        reader = PyPDF2.PdfReader(pdf_file_path)
        total_pages = len(reader.pages)
    except Exception as e:
        print(f"Could not read PDF page count ({e}); processing as a single form.")
        return []

    print(f"PDF has {total_pages} page(s)")

    try:
        first_page_text = reader.pages[0].extract_text() or ''
    except Exception as e:
        print(f"Could not read the first page's text ({e}); processing as a single form.")
        return []
    if not AFO_TITLE.search(first_page_text):
        if total_pages > pages_per_form:
            # Say so, because this is the decision that sent bespoke forms down the wrong path
            # before - it should be visible in the terminal, not only in the outcome.
            reason = ("its first page has no readable text (a scan?)" if not first_page_text.strip()
                      else "its first page is not an AFO form")
            print(f"Not splitting: {reason}, so the {total_pages} pages are read as one form.")
        return []

    # Only split a clean multiple of the form length. Anything else (a 3-page older
    # template, an odd page count) is left alone rather than guessed at.
    if total_pages <= pages_per_form or total_pages % pages_per_form != 0:
        return []

    parts = []
    base = os.path.splitext(os.path.basename(pdf_file_path))[0]
    temp_dir = tempfile.mkdtemp(prefix='halo_form_split_')
    try:
        for index in range(total_pages // pages_per_form):
            writer = PyPDF2.PdfWriter()
            for page_no in range(index * pages_per_form, (index + 1) * pages_per_form):
                writer.add_page(reader.pages[page_no])
            out_path = os.path.join(temp_dir, f"{base}_form{index + 1}.pdf")
            with open(out_path, 'wb') as fh:
                writer.write(fh)
            parts.append(out_path)
    except Exception as e:
        print(f"Failed to split multi-form PDF ({e}); processing as a single form.")
        for p in parts:
            try:
                os.remove(p)
            except OSError:
                pass
        try:
            os.rmdir(temp_dir)
        except OSError:
            pass
        return []

    print(f"PDF contains {len(parts)} prescription forms - processing each separately.")
    return parts


# --- PdfButtonHandler Class Definition ---

class PdfButtonHandler:
    def __init__(self, root, result_text, auto_doc_ref_entry, datetime_entry, clinic_entry,
             show_loading_popup, close_loading_popup, display_results, model_id_var):
        self.root = root
        self.result_text = result_text
        self.auto_doc_ref_entry = auto_doc_ref_entry
        self.datetime_entry = datetime_entry
        self.clinic_entry = clinic_entry
        self.show_loading_popup = show_loading_popup
        self.close_loading_popup = close_loading_popup
        self.display_results = display_results
        self.model_id_var = model_id_var

        # Reference to the upload PDF button (will be set later)
        self.upload_pdf_button = None
        self.kicked_to_code_checker = False
        self.pending_warnings = []
        # The warnings raised for the order on screen: short kick reasons, and any other
        # warnings. Kept so display_results can show them under Final Codes after it clears the
        # box - most are raised before the codes arrive, and used to be wiped, so they never
        # reached Copy to Clipboard. results_shown says whether the codes are on screen yet.
        self.reset_order_warnings()

        # Read Azure credentials from files
        self.endpoint = self.read_azure_credential_file('azure_endpoint.txt', 'Azure Endpoint')
        self.key = self.read_azure_credential_file('azure_key.txt', 'Azure Key')

        # Validate endpoint and key
        if not self.endpoint or not isinstance(self.endpoint, str):
            raise ValueError("Azure endpoint is not set or is not a valid string.")
        if not self.key or not isinstance(self.key, str):
            raise ValueError("Azure key is not set or is not a valid string.")

        # Initialize Azure Form Recognizer client
        self.document_analysis_client = DocumentAnalysisClient(
            endpoint=self.endpoint,
            credential=AzureKeyCredential(self.key)
        )

        # Configure text tags for result_text
        # success/error/info fonts and colours, chosen to be readable on the current theme.
        configure_result_tags(self.result_text)

    def reset_order_warnings(self, pdf_file_path=None):
        """Start a new order with no kicks or warnings recorded."""
        self.kicked_to_code_checker = False
        self.kick_reasons = []
        self.order_warnings = []
        self.results_shown = False
        # Where this order's problems get written: its own results log once it has one, and
        # the PDF name for the daily error log if it fails before then.
        self.current_log_path = None
        self.current_pdf_path = pdf_file_path
        self.current_auto_doc_ref = None

    def log_problem(self, title, message, start_log=True):
        """Write an error to the order's results log.

        A form that fails before it is coded (title not read, Azure timeout...) has no results
        log yet, so one is started for it in today's result_logs folder, named
        results_log_<AutoDocRef>_error.txt - or the PDF's name if no AutoDocRef was read.
        start_log=False is for one form of a multi-form PDF: that failure is already reported in
        the combined order's log ("Form 2 of 2 could not be read"), so no extra file is started.
        """
        print(f"ERROR - {title}: {message}")
        try:
            if not (self.current_log_path and os.path.exists(self.current_log_path)):
                if not start_log:
                    return
                now = datetime.datetime.now()
                folder = os.path.join(os.getcwd(), 'result_logs', now.strftime('%Y-%m-%d'))
                os.makedirs(folder, exist_ok=True)
                pdf_name = os.path.basename(self.current_pdf_path) if self.current_pdf_path else ''
                name = self.current_auto_doc_ref or os.path.splitext(pdf_name)[0] or 'unknown'
                name = ''.join(c for c in name if c.isalnum() or c in ('_', '-'))[:60] or 'unknown'
                self.current_log_path = os.path.join(folder, f"results_log_{name}_error.txt")
                with open(self.current_log_path, 'a', encoding='utf-8') as f:
                    f.write(f"Version: {VERSION}\n"
                            f"Date and Time: {now.strftime('%Y-%m-%d %H:%M:%S')}\n"
                            f"PDF: {pdf_name}\n"
                            f"This form failed before it could be coded.\n")
            with open(self.current_log_path, 'a', encoding='utf-8') as f:
                f.write(f"\n[ERROR] {title}: {message}\n")
        except Exception as e:
            print(f"Could not write the error to a log: {e}")

    def normalise(self, s):
        return " ".join(s.lower().strip().split())

    def split_side_base(self, norm_name: str):
        words = norm_name.split()
        side_idx = None
        side_word = None
        for i, w in enumerate(words):
            if w in ("right", "left"):
                side_idx = i
                side_word = w
                break
        if side_idx is None:
            return None, None
        base_words = words[:side_idx] + words[side_idx + 1:]
        base = " ".join(base_words).strip()
        if not base:
            return None, None
        return side_word.capitalize(), base

    def _format_detail_value(self, field, value):
        if value is None:
            return None

        val = str(value).strip()
        if not val:
            return None

        clean = field.strip().capitalize()

        if val.lower() == "selected":
            return clean
        if val.lower() == "unselected":
            return None

        return f"{clean} = {val}"
    
    def set_upload_pdf_button(self, button):
        self.upload_pdf_button = button

    def read_azure_credential_file(self, filename, credential_name):
        """Reads and decodes the Azure credential from a file."""
        file_path = config_path(filename)
        if os.path.exists(file_path):
            try:
                with open(file_path, 'rb') as f:
                    # Read the encoded binary data and decode it back to a string
                    encoded_data = f.read()
                    decoded_data = base64.b64decode(encoded_data).decode('utf-8').strip()
                if not decoded_data:
                    raise ValueError(f"{credential_name} file is empty.")
                return decoded_data
            except Exception as e:
                messagebox.showerror("Error", f"Error reading {credential_name}: {str(e)}")
                sys.exit()
        else:
            # Prompt the user to enter the credential if the file doesn't exist
            credential = simpledialog.askstring(f"{credential_name} Required", f"Please enter your {credential_name}:")
            if not credential:
                messagebox.showerror("Error", f"No {credential_name} entered. The application will exit.")
                sys.exit()
            # Write the new credential to the file
            self.write_azure_credential_file(filename, credential.strip())
            return credential.strip()

    def write_azure_credential_file(self, filename, credential):
        """Encodes and writes the Azure credential to a file."""
        file_path = config_write_path(filename)
        # Encode the credential as bytes, then convert it to Base64 for binary storage
        encoded_data = base64.b64encode(credential.encode('utf-8'))
        with open(file_path, 'wb') as f:
            f.write(encoded_data)
        print(f"{filename} saved to {file_path}")

    def read_logic_file(self, logic_file_path):
        try:
            with open(logic_file_path, 'r', encoding='utf-8') as logic_file:
                logic_content = logic_file.read()
            return logic_content
        except Exception as e:
            return f"Error reading the logic file '{logic_file_path}': {str(e)}"

    def get_price_codes_from_content(self, content, logic_content):
        # Build the AI input. The system prompt varies by form type via logic_content.
        system_prompt = f"Use the following logic to generate price codes:\n\n{logic_content}\n\nThe 'Passed code' section contains codes that have already been generated and should be included in the final output.\n\nDoubling rule: Structured pair selection (e.g. 'afo pair: selected', 'insole pair: selected', 'pair: selected') AND a numeric 'order quantity' greater than 1 have ALREADY been applied to the passed codes by the system - do NOT double or multiply the quantities because of them. Only look for a free-text instruction written by the clinician in the cradle details or additional information sections (e.g. 'make two', 'two shoes', 'make a pair', 'duplicate', 'x2', 'double it'). If such a free-text instruction is present AND no structured pair field is selected AND order quantity is not already greater than 1, double all quantities in the passed codes (e.g. 'B55B' becomes 'B55B x2'). If a structured pair field IS selected, or order quantity is already greater than 1, do NOT apply any further doubling, even if the free text also mentions a pair, x2, or 'double it'. If the free text clearly requests a specific larger quantity than what is already in the passed codes (e.g. 'make 4' when the codes are only x2), apply that exact multiple; if the requested quantity is unclear, do not change the quantities. Otherwise, repeat the passed codes exactly as they are.\n\nFirst, write your full working out, explaining step-by-step and why. Then, always write **Final Codes:** followed by the final codes. Formatting requirement: each code MUST be on its own separate line. NEVER put more than one code on a line and NEVER separate codes with commas. For example:\nP15 x2\nD8U\nD1C\nDo not include any additional text or summary after the final codes. Ensure the **Final Codes:** section is always present, even if no changes are made."
        user_prompt = f"Here is the content to process:\n{content}"

        # Record the AI system prompt for tracking/debugging (also written to the log file by the caller).
        # The user prompt is just the extracted content, which is already logged, so it's omitted here.
        ai_input = system_prompt
        print("=" * 80)
        print("AI SYSTEM PROMPT:")
        print(ai_input)
        print("=" * 80)

        try:
            # Send the content, logic, and file context to the assistant.
            # gpt-5.6-terra is a reasoning model: it does NOT accept 'temperature', it uses
            # 'max_completion_tokens' (which must also cover the reasoning tokens it spends),
            # and 'reasoning_effort' controls how hard it thinks.
            response = openai.OpenAI(api_key=openai.api_key).chat.completions.create(
                model="gpt-5.6-terra",
                reasoning_effort="high",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                max_completion_tokens=8000, # headroom for reasoning tokens + the short code output
            )
            assistant_response = response.choices[0].message.content
            return assistant_response, ai_input
        except Exception as e:
            return f"Error: {str(e)}", ai_input
        
    def get_required_by_days(self, customer_no, model_id):
        """The lead time in WORKING days for this clinic and form type, from the release_times
        database: 10 (two weeks) for insoles, AFOs, KAFOs and A&R, 20 (four weeks) for footwear.

        Dec 2026: changed from calendar days minus 1 (13/27) to true working days. The day
        taken off for shipping is no longer needed - shipping already allows for it.
        """
        try:
            if model_id == MODEL_IDS['Insoles']:
                column = 'Insoles_required_by'
                default_days = 10
            elif model_id in (MODEL_IDS['Bespoke'], MODEL_IDS['Modular']):
                column = 'footware_required_by'
                default_days = 20
            else:  # AFOs, A&R, Kafo
                column = 'Adaptions_required_by'
                default_days = 10

            conn = sqlite3.connect(release_times_db_path)
            cursor = conn.cursor()
            cursor.execute(f"SELECT {column} FROM release_times WHERE Sell_to_Customer_No = ?", (customer_no,))
            result = cursor.fetchone()
            conn.close()
            days = int(result[0]) if result else default_days
        except Exception as e:
            print(f"Error retrieving required_by_days: {e}")
            days = 10  # Default to two weeks on error
        return max(days, 1)

    def check_already_in_nav(self, content, AutoDocRef, clinic):
        """Before the AI step: if this order is already in NAV, stop here.

        It saves the AI cost and time of coding it again, and tells the user plainly that
        nothing is uploaded twice, so nobody wastes time hunting for a duplicate. Returns the
        same tuple process_api_call returns, or None to carry on as normal - including when NAV
        can't be asked (e.g. offline), because the upload step checks NAV again anyway.
        """
        if not AutoDocRef or AutoDocRef == 'N/A':
            return None
        customer_no = get_customer_no((clinic or '').strip())
        if not customer_no:
            return None  # the clinic isn't known - the normal path reports that
        status, detail = find_existing_order(AutoDocRef, customer_no)
        print(f"NAV check before coding: {status}{' - ' + str(detail) if detail else ''}")
        if status != 'exists':
            return None
        message = (f"{AutoDocRef} is already in NAV as {detail}, so it has not been coded or "
                   f"uploaded again. There is no duplicate - nothing to check.")
        form_type = get_form_type_from_model_id(self.model_id_var.get())
        log_file_path = self.write_to_log_file(f"NOT CODED - {message}", AutoDocRef, clinic, content, form_type)
        if getattr(self, 'log_run_number', 1) > 1 and self.previous_run_time:
            message = (f"{AutoDocRef} was already run today at {self.previous_run_time}, and is "
                       f"already in NAV as {detail}. It has not been coded or uploaded again. "
                       f"There is no duplicate - nothing to check.")
        formatted_datetime = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        # Any kicks raised while reading the form don't apply - it isn't being coded or uploaded
        # again. Cleared on the main thread, AFTER those kicks (queued the same way) have landed.
        self.root.after(0, self.clear_kicks)
        self.root.after(0, self.display_results, formatted_datetime, AutoDocRef, clinic, "", None)
        self.root.after(0, self.append_and_show_info, "Already in NAV", message)
        return True, detail, [], log_file_path, True

    def clear_kicks(self):
        self.kicked_to_code_checker = False
        self.kick_reasons = []
        self.pending_warnings = [w for w in self.pending_warnings if w[2] != 'kick']

    def process_api_call(self, *args, **kwargs):
        """Code and upload one order, then show its sales order number - or that none was made -
        in the Sales Order box at the top and in Copy to Clipboard (Dec 2026: an order that
        wasn't sent to NAV was easy to miss, and staff had to hunt for the SO number)."""
        self.nav_outcome_unknown = False
        result = self._process_api_call(*args, **kwargs)
        sales_order_no, already_exists = result[1], result[4]
        if sales_order_no:
            status = f"{sales_order_no} (already in NAV)" if already_exists else sales_order_no
        elif self.nav_outcome_unknown:
            status = SALES_ORDER_UNKNOWN
        else:
            status = SALES_ORDER_NOT_MADE
        self.root.after(0, set_sales_order_display, status)
        return result

    def _process_api_call(self, content, logic_content, AutoDocRef, clinic, creation_date, patient_name, gender_full, order_category_code, pre_app_date, header_fields=None):
        sales_order_no = None
        try:
            already = self.check_already_in_nav(content, AutoDocRef, clinic)
            if already:
                return already
            price_codes, ai_input = self.get_price_codes_from_content(content, logic_content)
            print(f"Price codes received: {price_codes}")
            final_codes, rebuilt_reply = extract_final_codes(price_codes)
            if rebuilt_reply:
                # The AI left out the **Final Codes:** heading. The reply now has it put back, so
                # the results box, the log and Copy to Clipboard show the codes like any other order.
                price_codes = rebuilt_reply
            if not final_codes:
                print("No final codes found in the response.")
            # The AI step can add codes from the notes, but knows nothing about tariffs. Take off
            # any it added that the clinic's tariff already covers - from the codes sent to NAV
            # AND from the text shown and logged, so Copy to Clipboard matches what was uploaded.
            if final_codes:
                passed_codes_text = content.rsplit('Passed code:\n', 1)[1] if 'Passed code:\n' in content else ''
                final_codes, removed_codes = drop_codes_covered_by_tariff(
                    passed_codes_text, final_codes, get_customer_no(clinic.strip()))
                if removed_codes:
                    note = (f"Removed {', '.join(removed_codes)} - added from the notes, but "
                            f"already covered by this clinic's tariff.")
                    print(note)
                    price_codes = (price_codes.rsplit('**Final Codes:**', 1)[0].rstrip()
                                   + f"\n\n{note}\n\n**Final Codes:**\n" + '\n'.join(final_codes))
            model_id = self.model_id_var.get()
            form_type_for_filename = get_form_type_from_model_id(model_id)
            current_datetime = datetime.datetime.now()
            formatted_datetime = current_datetime.strftime('%Y-%m-%d %H:%M:%S')
            if model_id == MODEL_IDS['Insoles']:
                query_message = self.check_for_base(content)
            else:
                query_message = None
            messages = [query_message] if query_message else []
            combined_messages = '\n'.join(messages) if messages else None
            self.root.after(0, self.display_results, formatted_datetime, AutoDocRef, clinic, price_codes, combined_messages)
            log_file_path = self.write_to_log_file(price_codes, AutoDocRef, clinic, content, form_type_for_filename, combined_messages, ai_input)
            # A re-run of a form already processed today (NAV couldn't be asked earlier, or it
            # isn't in NAV yet). Say so, and that it can't create a second order.
            if getattr(self, 'log_run_number', 1) > 1 and AutoDocRef != 'N/A':
                when = f" at {self.previous_run_time}" if self.previous_run_time else ""
                self.root.after(0, self.append_and_show_info, "Run again",
                                f"{AutoDocRef} was already run today{when} - this is run "
                                f"{self.log_run_number}. The app checks NAV before uploading, so "
                                f"it will never be uploaded twice.")
            # No codes back from the AI step (an OpenAI error or timeout, or a reply with no
            # Final Codes). The order still goes to NAV, but with no code lines, so it must be
            # obvious. Scheduled AFTER display_results - that clears the results box, and used to
            # wipe the old "No final codes" line before anyone could see it.
            if not final_codes:
                no_codes_message = ("The AI step returned no codes, so this order will be uploaded "
                                    "to NAV with NO code lines. Please Kick to Code Checker.")
                print(f"ERROR - {no_codes_message}")
                self.root.after(0, self.append_and_show_warning, "Kick to Code Checker", no_codes_message,
                                "No codes from the AI - sent to NAV with no code lines")
                # Written to the log with the other warnings at the end of the order.
            # Every check is made before stopping, so a form missing both its clinic and its
            # clinician says so in one go - it used to stop at the first, and the second only
            # showed up when the form was run again (Dec 2026, CW740523).
            stops = []
            if AutoDocRef == 'N/A':
                stops.append(("AutoDocRef Not Found",
                              "The app couldn't read an AutoDocRef on the form. Check the form has one. "
                              "If it doesn't, kick it to query."))
            clinician_line = next((line for line in content.split('\n') if line.startswith('clinician:')), None)
            clinician = clinician_line.split(':', 1)[1].strip() if clinician_line else None
            if not clinician:
                stops.append(("Clinician Not Found",
                              "The app couldn't read a clinician's name on the form. Check the form "
                              "has one. If it doesn't, kick it to query."))
            for db_file, what in ((customers_db_path, "clinic"), (clinician_db_path, "clinician")):
                if not os.path.exists(db_file):
                    error_msg = f"The app's {what} list is missing (it should be at {db_file})"
                    print(error_msg)
                    raise FileNotFoundError(error_msg)
            conn = sqlite3.connect(customers_db_path)
            cursor = conn.cursor()
            print(f"Querying for clinic: '{clinic}'")
            cursor.execute("SELECT Sell_to_Customer_No FROM customers WHERE TRIM(LOWER(Docuware_Clinic_Name)) = TRIM(LOWER(?))", (clinic,))
            clinic_result = cursor.fetchone()
            conn.close()
            customer_no = clinic_result[0] if clinic_result else None
            if not customer_no:
                stops.append(("Customer Not Found",
                              f"Clinic '{clinic}' isn't in the app's clinic list, so the app doesn't know "
                              f"its NAV sell-to number. It has been added to the Missing Contacts tab. "
                              f"Add the sell-to number there, then run the form again."))
                add_missing_contact('clinic', clinic, AutoDocRef)
            prescriber = None
            if clinician:
                conn = sqlite3.connect(clinician_db_path)
                cursor = conn.cursor()
                cursor.execute("SELECT \"NAV Contact No\" FROM clinician_contacts WHERE TRIM(LOWER(\"Docuware Clinician Name\")) = TRIM(LOWER(?))", (clinician,))
                clinician_result = cursor.fetchone()
                conn.close()
                prescriber = clinician_result[0] if clinician_result else None
                if not prescriber:
                    stops.append(("Prescriber Not Found",
                                  f"Clinician '{clinician}' isn't in the app's clinician list, so the app doesn't "
                                  f"know their NAV prescriber number. They have been added to the Missing "
                                  f"Contacts tab. Add the number there, then run the form again."))
                    add_missing_contact('clinician', clinician, AutoDocRef)
            if stops:
                for title, message in stops:
                    self.stop_order(title, message, log_file_path)
                self.root.after(0, update_missing_contacts_count)
                return False, None, [], log_file_path, False
            # Check if Wales clinic and show popup
            if customer_no in tariff_wales_customer_nos:
                self.root.after(0, self.append_and_show_warning, "Kick to Code Checker",
                                "Wales clinic.", "Wales clinic")
            # The External Document No. for this clinic (DNI/<ref>, the ref alone, or Hackney
            # Ark's form number + blanket number). When the clinic's real number can't be sent,
            # it goes as DNI/<ref> and the code checker is told what to change it to.
            # For Hackney Ark the PDF's own text is a backup place to find the HNKLLN10/ number,
            # if the reader didn't pick it up - only read for that clinic.
            texts = [content]
            if customer_no == HACKNEY_ARK:
                texts.append(pdf_first_page_text(self.current_pdf_path))
            external_doc_no, reminder = external_document(customer_no, AutoDocRef, *texts)
            if reminder:
                self.root.after(0, self.append_and_show_warning, "Kick to Code Checker",
                                f"{reminder}. The app sent it as {external_doc_no}.",
                                reminder)
            # Delivery date: the lead time in working days from the form's creation date,
            # skipping weekends and the holiday list. The pre-app date does not change it.
            creation_dt = datetime.datetime.strptime(creation_date, '%Y-%m-%d').date()
            required_by_days = self.get_required_by_days(customer_no, model_id)
            delivery_dt = add_working_days(creation_dt, required_by_days, get_holiday_ranges())
            request_delivery_date = delivery_dt.strftime('%Y-%m-%d')
            global last_requested_delivery_date
            last_requested_delivery_date = request_delivery_date
            self.root.after(0, set_delivery_date_display, request_delivery_date)
            log_delivery_date(log_file_path, creation_dt, required_by_days, delivery_dt)
            # An impossible or too-soon pre-app date never goes on NAV: it is left blank and
            # someone raises a query with the clinic. The order still goes on as normal.
            pre_app_date, query_short, query_note = check_pre_app_date(
                pre_app_date, creation_dt, delivery_dt)
            if query_short:
                self.root.after(0, self.append_and_show_warning, "Kick to Code Checker",
                                query_note, query_short)
            # Last chance to cancel: once the NAV upload starts the popup X is locked out
            if self.cancelled_by_user():
                return False, None, [], log_file_path, False
            nav_upload_locked.set()
            # Pass order_category_code and pre_app_date to attempt_nav_upload
            success, sales_order_no, messages, already_exists, nav_order = attempt_nav_upload(
                customer_no, prescriber, creation_date, request_delivery_date, AutoDocRef, order_category_code,
                form_type_for_filename, log_file_path, final_codes, patient_name, gender_full, pre_app_date,
                external_doc_no
            )
            for text, tag in messages:
                self.root.after(0, lambda t=text, tg=tag: self.append_to_result_text(t, tg))
            # The upload broke part-way, so the order may or may not be in NAV - the Sales Order
            # box must say so rather than "not made".
            if not sales_order_no and any(
                    'Something went wrong while sending' in text or 'NAV stopped replying' in text
                    for text, tag in messages):
                self.nav_outcome_unknown = True
            # Insole orders also get a production order on the SharePoint list. Only for a SO
            # created just now, and a failure here never undoes or hides the NAV upload.
            # The list uses the short clinic name from the form ("Kingston"), not NAV's full
            # customer name ("Kingston Hospital NHS Foundation Trust - DELIV SBS"), and the
            # same delivery date as NAV (the lead time in working days). Dec 2026: it used
            # to use the pre-app date when the form had one - not any more.
            sp_clinic = (clinic or '').strip()
            sp_delivery_date = request_delivery_date
            if (success and sales_order_no and not already_exists and model_id == MODEL_IDS['Insoles']
                    and manufacturing_enabled):
                sp_quantity, sp_extremity = quantity_and_extremity(content)
                # The patient number goes on the list as NAV shows it on the created order
                # (blank if NAV doesn't send one). NAV's reply is logged to confirm it.
                sp_patient_no = nav_patient_number(nav_order)
                try:
                    with open(log_file_path, 'a', encoding='utf-8') as f:
                        f.write(f"[NAV ORDER] {nav_order}\n")
                except Exception:
                    pass
                sp_ok, sp_message = create_production_order(
                    sales_order_no, AutoDocRef, sp_clinic, order_category_code, sp_delivery_date,
                    sp_quantity, sp_extremity, sp_patient_no, form_content=content)
                print(sp_message)
                try:
                    with open(log_file_path, 'a', encoding='utf-8') as f:
                        f.write(f"[SHAREPOINT] {sp_message}\n")
                except Exception:
                    pass
                if sp_ok:
                    self.root.after(0, self.append_to_result_text, f"✅ {sp_message}", 'success')
                else:
                    self.root.after(0, self.append_and_show_warning, "SharePoint",
                                    f"The NAV order was made, but it wasn't added to the SharePoint production "
                                    f"list. Add it to the list by hand. ({sp_message})")
            return success, sales_order_no, messages, log_file_path, already_exists  # NEW: Return these for caller to use
        except Exception as e:
            self.log_problem("Error", f"Error processing the file: {str(e)}")
            if sales_order_no:
                what = (f"Something went wrong after the order was made in NAV as {sales_order_no}. "
                        f"Check the order in NAV has all its lines, and add any missing by hand.")
            elif nav_upload_locked.is_set():
                # Part-way through the upload: the order may or may not be in NAV.
                self.nav_outcome_unknown = True
                what = (f"Something went wrong while sending the order to NAV, so the app can't "
                        f"tell if it was made. Search NAV for {AutoDocRef} before running the form again.")
            else:
                what = ("Something went wrong before the order was sent, so no order was made in NAV. "
                        "Run the form again. If it happens again, tell Hamish the AutoDocRef.")
            self.root.after(0, messagebox.showerror, "Error", f"{what}\n\nDetails: {e}")
            return False, sales_order_no, [], None, False
        finally:
            nav_upload_locked.clear()
            self.root.after(0, self.close_loading_popup)
            self.root.after(0, lambda: self.upload_pdf_button.config(state='normal'))

    def append_and_show_info(self, title, message, tag='info'):
        """Append info message to result_text and queue it for the end-of-order pop-up."""
        self.append_to_result_text(f"{title}: {message}", tag)
        self.pending_warnings.append((title, message, 'info'))

    def stop_order(self, title, message, log_file_path):
        """The order can't go to NAV (missing AutoDocRef, clinic, clinician...). One red line in
        the results box, one line in the log and one entry in the end-of-order pop-up - it used
        to put two lines in the box saying the same thing."""
        message = f"Order not sent to NAV. {message}"
        print(f"ERROR - {title}: {message}")
        # Written to the log with everything else at the end of the order (show_pending_warnings).
        self.root.after(0, self.append_and_show_info, title, message, 'error')

    def append_and_show_warning(self, title, message, short=None):
        """Record a warning for the order on screen and queue its pop-up.

        A kick gives a SHORT reason as well as the full pop-up message. The short reasons are
        what go in the results box and Copy to Clipboard, as one numbered list under a single
        "Kicked to Code Checker:" heading - that text is stamped on the paperwork, so it has to
        be brief. Other warnings keep their full "Title: message" line.
        """
        if title == "Kick to Code Checker":
            self.kicked_to_code_checker = True
            reason = short or message
            if reason not in self.kick_reasons:
                self.kick_reasons.append(reason)
        else:
            line = f"{title}: {message}"
            if line not in self.order_warnings:
                self.order_warnings.append(line)
        if self.results_shown:
            # Raised after the codes are on screen - redraw the list so it stays one list.
            render_warning_block()
        else:
            # display_results will clear the box and draw the list properly; until then show
            # the full line so a run that fails before the codes arrive still says why.
            self.append_to_result_text(f"{title}: {message}", 'warning')
        kind = 'kick' if title == "Kick to Code Checker" else 'warning'
        self.pending_warnings.append((title, message, kind))

    def show_pending_warnings(self):
        """Show everything raised for the order in ONE pop-up, once the loading pop-up is closed.

        It used to be one pop-up per problem, so a form with three issues meant clicking
        through three boxes. Kicks come first as a numbered list with their full details, then
        anything else (prescriber not found, queries, ...).
        """
        if not self.pending_warnings:
            return
        kicks, others = [], []
        for title, message, kind in self.pending_warnings:
            # Every kick message ends by asking for a kick - the heading already says that.
            text = re.sub(r'[,.]?\s*Please Kick to Code Checker\.?', '', message,
                          flags=re.IGNORECASE).replace('\n', ' ').strip()
            if kind == 'kick':
                if text not in kicks:
                    kicks.append(text)
            else:
                line = f"{title}: {text}"
                if line not in others:
                    others.append(line)
        self.pending_warnings.clear()

        lines = []
        if kicks:
            lines.append("Kick to Code Checker:")
            lines += [f"{number}. {text}" for number, text in enumerate(kicks, 1)]
        if others:
            if lines:
                lines.append("")
            lines += others
        if kicks:
            popup_title = "Kick to Code Checker"
        elif len(others) == 1:
            popup_title = others[0].split(':', 1)[0]
        else:
            popup_title = "Please check this order"
        self.write_warnings_to_log(lines)
        messagebox.showwarning(popup_title, "\n".join(lines))

    def write_warnings_to_log(self, lines):
        """Put the same text as the end-of-order pop-up into the order's results log, so every
        kick and problem can be checked afterwards. An order that failed before it had a results
        log gets one started for it (see log_problem)."""
        try:
            if self.current_log_path and os.path.exists(self.current_log_path):
                with open(self.current_log_path, 'a', encoding='utf-8') as f:
                    f.write("\nWARNINGS:\n" + "\n".join(lines) + "\n")
            else:
                self.log_problem("Warnings", "\n".join(lines))
        except Exception as e:
            print(f"Could not write the warnings to the log: {e}")

    def append_to_result_text(self, message, tag='success'):
        self.result_text.config(state=tk.NORMAL)
        self.result_text.insert(tk.END, message + '\n', tag)
        self.result_text.see(tk.END)
        self.result_text.config(state=tk.DISABLED)

    def write_to_log_file(self, price_codes, auto_doc_ref, clinic, azure_data, form_type, messages=None, ai_input=None):
        try:
            result_logs_folder = os.path.join(os.getcwd(), 'result_logs')
            if not os.path.exists(result_logs_folder):
                os.makedirs(result_logs_folder)
            current_datetime = datetime.datetime.now()
            formatted_date = current_datetime.strftime('%Y-%m-%d') # Format: YYYY-MM-DD
            # Create a new folder inside 'result_logs' with the day's date
            date_folder_path = os.path.join(result_logs_folder, formatted_date)
            if not os.path.exists(date_folder_path):
                os.makedirs(date_folder_path)
            # Sanitize the auto_doc_ref to create a valid filename
            sanitized_auto_doc_ref = ''.join(c for c in auto_doc_ref if c.isalnum() or c in ('_', '-')).strip()
            if not sanitized_auto_doc_ref:
                sanitized_auto_doc_ref = 'log'
            # Use the auto_doc_ref as the filename
            log_file_name = f"results_log_{sanitized_auto_doc_ref}_{form_type}.txt"
            log_file_path = os.path.join(date_folder_path, log_file_name)
            # Running the same form again on the same day used to OVERWRITE this file - wiping the
            # record of the run that actually went to NAV. Each run is now added underneath,
            # with a divider, so the file keeps the whole history. Still one file per order per
            # day, so the Results Analysis chart doesn't count re-runs as extra orders.
            previous_runs, previous_time = read_previous_runs(log_file_path)
            self.log_run_number = previous_runs + 1
            self.previous_run_time = previous_time
            with open(log_file_path, 'a', encoding='utf-8') as log_file:
                formatted_datetime = current_datetime.strftime('%Y-%m-%d %H:%M:%S')
                if previous_runs:
                    log_file.write(f"\n\n===== RUN {self.log_run_number} - "
                                   f"{current_datetime.strftime('%H:%M:%S')} =====\n\n")
                log_file.write(f"Version: {VERSION}\n")
                log_file.write(f"Date and Time: {formatted_datetime}\n")
                log_file.write(f"Auto Doc Reference: {auto_doc_ref}\n")
                log_file.write(f"Clinic: {clinic}\n\n")
                log_file.write(f"AZURE EXTRACTED DATA:\n\n{azure_data}\n\n") # Azure log data
                # Include the AI system prompt (varies by form type) for tracking prompt changes
                if ai_input:
                    log_file.write(f"AI SYSTEM PROMPT:\n\n{ai_input}\n\n")
                # Include any messages (query or warning) if they exist
                if messages:
                    log_file.write(f"MESSAGES:\n{messages}\n\n")
                log_file.write(f"PRICE CODES:\n\n{price_codes}\n")
                log_file.write("-" * 50 + "\n") # Separator between entries
            print(f"Successfully wrote to log file at {log_file_path}")
            self.current_log_path = log_file_path  # where this order's warnings/errors go
            return log_file_path # Return the path for later appending
        except Exception as e:
            messagebox.showerror("Error", f"Error writing to log file: {str(e)}")
        return None # Return None if there's an error (though this shouldn't happen often)

    def parse_extracted_data(self, data_dict):
        """Convert extracted data into a string format suitable for processing."""
        lines = []
        for key, value in data_dict.items():
            lines.append(f"{key}: {value}")
        return "\n".join(lines)

    def upload_pdf_file(self):
        # Open a file dialog for selecting PDF files
        pdf_file_path = filedialog.askopenfilename(title="Select the PDF File", filetypes=[("PDF Files", "*.pdf")])

        if pdf_file_path:
            # Disable the upload button to prevent multiple clicks
            self.upload_pdf_button.config(state='disabled')

            try:
                # Show the loading pop-up with animation
                self.show_loading_popup()

                # Start processing the PDF file in a separate thread
                threading.Thread(target=self.process_pdf_entry, args=(pdf_file_path,)).start()

            except Exception as e:
                messagebox.showerror("Error", f"The form couldn't be started, so nothing was sent to NAV. Try again.\n\nDetails: {e}")
                self.upload_pdf_button.config(state='normal')  # Re-enable the upload button
                self.close_loading_popup()  # Ensure the loading pop-up is closed if an error occurs
        # Cancelled the file picker - nothing to do, and no need to say so.

    def process_pdf_entry(self, pdf_file_path):
        """Entry point for a selected/dropped PDF.

        Splits a stacked multi-form PDF and processes each form in turn. A single-form
        PDF is passed straight through unchanged, so normal orders behave exactly as
        before. Used by every entry point (upload button, drag-drop, Downloads watcher)
        so none of them can miss a second form.
        """
        # Wipe the previous order off the panel straight away, so a failed run can never
        # leave stale codes on screen looking like the new order's results.
        self.root.after(0, clear_results_display)
        # Multi-form runs collect with collect_only=True, which deliberately does not
        # reset these, so clear them here for every run.
        self.reset_order_warnings(pdf_file_path)

        parts = split_multi_form_pdf(pdf_file_path)
        if not parts:
            self.process_pdf_and_call_api(pdf_file_path)
            return

        try:
            # Read each form separately (their field names collide, so the extractions
            # cannot just be merged), then combine into ONE order under one AutoDocRef.
            collected = []
            for index, part in enumerate(parts):
                if processing_cancel_event.is_set():
                    print("Cancelled - remaining forms in this PDF were not read.")
                    return
                print(f"--- reading form {index + 1} of {len(parts)} ---")
                self.root.after(0, self.update_loading_message,
                                f"Reading form {index + 1} of {len(parts)}")
                form = self.process_pdf_and_call_api(part, collect_only=True)
                if not form:
                    # Usually a blank template stapled onto a real prescription (e.g. an
                    # empty "Repeats Prescription Form"). Skip it and carry on - abandoning
                    # the whole PDF would lose a perfectly good order.
                    note = (f"Form {index + 1} of {len(parts)} in this PDF could not be read "
                            f"(it may be blank) and has been skipped.")
                    print(note)
                    self.root.after(0, self.append_and_show_warning, "Multi-form PDF", note)
                    continue
                collected.append(form)

            if processing_cancel_event.is_set():
                return

            if not collected:
                note = ("No readable prescription form was found in this PDF. "
                        "No order was raised - please handle it manually.")
                print(note)
                self.root.after(0, self.append_and_show_warning, "Multi-form PDF", note)
                return

            base = collected[0]
            merged_codes = merge_code_strings([f.get('passed_codes') for f in collected])

            # Rebuild the content: every form's extracted data, then the summed codes once.
            sections = []
            for index, form in enumerate(collected):
                raw = (form['content'] or '').split('\n\nPassed code:\n')[0]
                sections.append(f"=== FORM {index + 1} OF {len(collected)} ===\n{raw}\n"
                                f"(this form's codes: {form.get('passed_codes') or 'none'})")
            combined_content = "\n\n".join(sections)
            if merged_codes:
                combined_content += f"\n\nPassed code:\n{merged_codes}"

            print(f"Combined codes from {len(collected)} forms: {merged_codes}")
            skipped = len(parts) - len(collected)
            if len(collected) == 1:
                note = (f"This PDF appeared to hold {len(parts)} forms, but only one could be "
                        f"read, so the order under {base['AutoDocRef']} covers that form alone. "
                        f"Please Kick to Code Checker.")
            else:
                note = (f"This PDF held {len(collected)} prescription forms. They have been "
                        f"combined into one order under {base['AutoDocRef']}. "
                        f"Please Kick to Code Checker.")
                if skipped:
                    note += f" ({skipped} further form(s) could not be read and were skipped.)"
            if len(collected) == 1:
                short = f"PDF held {len(parts)} forms - only 1 could be read"
            else:
                short = f"PDF held {len(collected)} forms - combined into one order"
                if skipped:
                    short += f", {skipped} not readable"
            self.root.after(0, self.append_and_show_warning, "Kick to Code Checker", note, short)

            self.process_api_call(
                combined_content, base['logic_content'], base['AutoDocRef'], base['clinic'],
                base['creation_date'], base['patient_name'], base['gender_full'],
                base['order_category_code'], base['pre_app_date'])
        finally:
            self.root.after(0, self.close_loading_popup)
            self.root.after(0, self.show_pending_warnings)
            self.root.after(0, lambda: self.upload_pdf_button.config(state='normal'))
            temp_dir = os.path.dirname(parts[0])
            for p in parts:
                try:
                    os.remove(p)
                except OSError:
                    pass
            try:
                os.rmdir(temp_dir)
            except OSError:
                pass

    def process_pdf_and_call_api(self, pdf_file_path, attempt=1, collect_only=False):
        # Keep the code-checker flag when collecting the 2nd+ form of a multi-form PDF,
        # otherwise form 2 would clear the flag form 1 raised.
        # Only on the first read: a reader switch calls this again (attempt 2) and must not
        # throw away what the first read raised.
        if not collect_only and attempt == 1:
            self.reset_order_warnings(pdf_file_path)
        def azure_api_call():
            with open(pdf_file_path, "rb") as pdf_file:
                poller = self.document_analysis_client.begin_analyze_document(model_id, document=pdf_file)
                result = poller.result()
            return result
        try:
            model_id = self.model_id_var.get()
            print(f"Using model ID: {model_id}")
            form_type_for_filename = get_form_type_from_model_id(model_id)
            # Set timeout and retry parameters
            timeout_seconds = 30
            max_retries = 2
            for attempt_num in range(max_retries + 1):
                if self.cancelled_by_user():
                    return
                try:
                    with concurrent.futures.ThreadPoolExecutor() as executor:
                        future = executor.submit(azure_api_call)
                        result = future.result(timeout=timeout_seconds)
                    break
                except concurrent.futures.TimeoutError:
                    if attempt_num < max_retries:
                        print(f"Azure API call timed out. Retrying... (Attempt {attempt_num + 1}/{max_retries})")
                        self.root.after(0, lambda: self.update_loading_message(f"Retrying Azure API call... (Attempt {attempt_num + 1})"))
                    else:
                        raise TimeoutError("Azure API call timed out after maximum retries.")
                except requests.exceptions.RequestException as e:
                    raise RuntimeError(f"Network error during Azure API call: {str(e)}")
            self.root.after(0, self.update_loading_message, "Please wait, calculating the codes")
            fields_data = self.extract_fields_from_result(result)
            print(f"Azure read {len(fields_data)} field(s) from the PDF using {model_id}")
            if fields_data.get('AutoDocRef') and not self.current_auto_doc_ref:
                self.current_auto_doc_ref = fields_data['AutoDocRef']  # names an error log, if needed
            order_category_code = determine_order_category_code(model_id, fields_data)
            print(f"Order category: {order_category_code}")
            if not fields_data:
                raise ValueError("No data extracted from the PDF.")
            # Check form confirmation
            form_confirmation = fields_data.get('form confirmation', '').strip()
            # repr() so doubled spaces or words run together are visible - either one stops
            # the title matching a form type.
            print(f"Form confirmation read from the PDF: {form_confirmation!r}")
            if not form_confirmation:
                error_msg = ("The app couldn't read the form's title, so it doesn't know what kind of form "
                             "this is. No order was made in NAV. Check the PDF is one of our prescription "
                             "forms and the first page isn't blank, sideways or upside down, then try again.")
                print(f"ERROR - {error_msg}")
                print_extracted_fields(fields_data)
                self.log_problem("Error", f"{error_msg} (read with {model_id})", start_log=not collect_only)
                self.root.after(0, messagebox.showerror, "Error", error_msg)
                self.root.after(0, self.close_loading_popup)
                self.root.after(0, lambda: self.upload_pdf_button.config(state='normal'))
                return
            # Mapping of form confirmation values to model IDs
            form_to_model = {
                'Insole Prescription Form': MODEL_IDS['Insoles'],
                '(Internal Digitised) Insole Prescription Form': MODEL_IDS['Insoles'],
                '(Repeat) Insole Prescription Form': MODEL_IDS['Insoles'],
                '(Repeats) Insole Prescription Form': MODEL_IDS['Insoles'],
                'AFO Prescription Form': MODEL_IDS['AFOs'],
                'Bespoke Footwear Prescription Form': MODEL_IDS['Bespoke'],
                'Modular Footwear Prescription Form': MODEL_IDS['Modular'],
                'KAFO Prescription Form': MODEL_IDS['Kafo'],
                'Repairs Form': MODEL_IDS['Repairs'],
                'Adapts & Modifications': MODEL_IDS['A&M']
            }
            correct_model_id = match_form_confirmation(form_confirmation, form_to_model)
            if correct_model_id is None:
                error_msg = (f"The form's title was read as '{form_confirmation}', which isn't a form the "
                             f"app knows. No order was made in NAV. Check it's one of our prescription "
                             f"forms. If it is, tell Hamish.")
                print(f"ERROR - {error_msg}")
                print("  None of the known form titles were found in it:")
                for known_title in form_to_model:
                    print(f"    {known_title!r}")
                self.log_problem("Error", f"{error_msg} (read with {model_id})", start_log=not collect_only)
                self.root.after(0, messagebox.showerror, "Error", error_msg)
                self.root.after(0, self.close_loading_popup)
                self.root.after(0, lambda: self.upload_pdf_button.config(state='normal'))
                return
            if correct_model_id != model_id:
                if attempt >= 2:
                    error_msg = (f"The app couldn't work out which kind of form this is (title read as "
                                 f"'{form_confirmation}'). No order was made in NAV. Tick the right form "
                                 f"type at the bottom and run it again. If it still fails, tell Hamish.")
                    print(f"ERROR - {error_msg} (read with {model_id}, title belongs to {correct_model_id})")
                    self.log_problem("Error", f"{error_msg} (read with {model_id}, title belongs to {correct_model_id})", start_log=not collect_only)
                    self.root.after(0, messagebox.showerror, "Error", error_msg)
                    self.root.after(0, self.close_loading_popup)
                    self.root.after(0, lambda: self.upload_pdf_button.config(state='normal'))
                    return
                else:
                    print(f"The title belongs to {correct_model_id}, not {model_id} - "
                          f"switching reader and reading the PDF again.")
                    self.model_id_var.set(correct_model_id)
                    self.root.after(0, self.update_loading_message, f"Switching to model {correct_model_id}")
                    return self.process_pdf_and_call_api(pdf_file_path, attempt + 1,
                                                         collect_only=collect_only)
            # Proceed with normal processing if form confirmation matches
            content = self.parse_extracted_data(fields_data)
            print(f"Extracted content:\n{content}")
            order_qty_read = str(fields_data.get('order quantity', '') or '').strip()
            if order_quantity_too_high(order_qty_read):
                self.root.after(
                    0, self.append_and_show_warning, "Kick to Code Checker",
                    f"The order quantity was read as '{order_qty_read}', which is more than "
                    f"{MAX_ORDER_QUANTITY}, so the codes were NOT multiplied by it - they are for a "
                    f"quantity of 1. If the number ends in 7, the reader has probably taken the box's "
                    f"drop-down arrow for a 7. Check the quantity on the form and correct the codes in NAV.",
                    f"Order quantity read as {order_qty_read} - codes left at quantity 1, check the form")
            if model_id == MODEL_IDS['Insoles']:
                if "insole type other" in fields_data:
                    self.root.after(0, self.append_and_show_warning, "Kick to Code Checker",
                                    "Insole Type Other has a value. Please Kick to Code Checker.",
                                    "Insole type 'Other' filled in")
                if self.is_carbon_selected(content):
                    self.root.after(0, self.append_and_show_warning, "Kick to Code Checker",
                                    "Warning Carbon Selected, Please Kick to Code Checker",
                                    "Carbon base")
                # Check for additional info sections
                additional_info_keys = [
                    'additional info modeling',
                    'additional info cut outs',
                    'additional info additions',
                    'additional info top cover',
                    'additional info negative cast',
                    'additional info positive cast',
                    'additional info bench alignment',
                    'additional info ptm',
                    'additional info soling',
                    'additional info upper',
                    'additional info adaptions',
                    'additional info'
                ]
                filled_sections = []
                for key in additional_info_keys:
                    value = fields_data.get(key, '').strip().lower()
                    if value and value != 'unselected':
                        filled_sections.append(key)
                if filled_sections:
                    sections_str = ', '.join(filled_sections)
                    # Short form drops the repeated "additional info" from each box name, e.g.
                    # "Notes in additional info: modeling, additions".
                    short_names = [key.replace('additional info', '').strip() or 'general'
                                   for key in filled_sections]
                    self.root.after(0, self.append_and_show_warning, "Kick to Code Checker",
                                    f"Additional info has value in: {sections_str}. Please Kick to Code Checker.",
                                    f"Notes in additional info: {', '.join(short_names)}")
            if model_id == MODEL_IDS['AFOs']:
                # The codes have already been doubled as a pair (see detect_missed_pair in
                # generate_code_logic). Tell the code checker, because these checks spot a
                # tick box that looks misread - they don't prove what was ordered.
                missed_pair_reason = detect_missed_pair(parse_content_dict(content), content)
                if missed_pair_reason:
                    self.root.after(0, self.append_and_show_warning, "Kick to Code Checker",
                                    f"Treated as a PAIR even though the Pair box is not ticked: "
                                    f"{missed_pair_reason}. Quantities have been doubled. "
                                    f"Please Kick to Code Checker.",
                                    "Coded as a pair, but Pair box not ticked - codes doubled")
            AutoDocRef = fields_data.get('AutoDocRef', 'N/A')
            clinic = fields_data.get('Clinic', 'N/A')
            # Extract and clean patient name
            patient_raw = fields_data.get('patient', '').strip()
            print(f"Raw patient field: '{patient_raw}'")
            if patient_raw.lower().startswith('name'):
                if patient_raw.lower().startswith('name:'):
                    patient_name = patient_raw[5:].strip()
                else:
                    patient_name = patient_raw[4:].strip()
            else:
                patient_name = patient_raw
            if not patient_name:
                patient_name = 'Unknown'
            patient_name = move_number_after_name(patient_name)
            print(f"Cleaned patient_name: '{patient_name}'")
            # Extract creation date
            creation_date_str = fields_data.get('creation date', '')
            try:
                day, month, year = creation_date_str.split('/')
                day = int(day)
                month = int(month)
                if len(year) == 2:
                    year = int('20' + year)
                else:
                    year = int(year)
                read_date = datetime.date(year, month, day)
                checked_date = correct_creation_date_year(read_date)
                if checked_date != read_date:
                    # e.g. JW1570: Azure read "1/9/20" - the "26" was cut off - and the order went
                    # to NAV dated 2020, with the wrong price and delivery date.
                    note = (f"The creation date was read as '{creation_date_str}', which gives "
                            f"{format_date_display(read_date)} - the year looks wrong, so "
                            f"{format_date_display(checked_date)} has been used instead. "
                            f"Please Kick to Code Checker.")
                    print(f"WARNING - {note}")
                    self.root.after(0, self.append_and_show_warning, "Kick to Code Checker", note,
                                    f"Creation date read as '{creation_date_str}' - "
                                    f"used {format_date_display(checked_date)}")
                creation_date = checked_date.strftime('%Y-%m-%d')
                print(f"Extracted creation_date: {creation_date}")
            except (ValueError, AttributeError):
                # Missing, or not a date at all. Today's date is used so the order can still go
                # through, but it sets the NAV order date, price and delivery date, so say so.
                creation_date = datetime.date.today().strftime('%Y-%m-%d')
                print(f"Failed to parse creation_date, using today's date: {creation_date}")
                read_as = f"read as '{creation_date_str}'" if creation_date_str else "missing"
                note = (f"The creation date could not be read ({read_as}), so today's date "
                        f"{format_date_display(creation_date)} has been used instead. "
                        f"Please Kick to Code Checker.")
                print(f"WARNING - {note}")
                short = (f"Creation date read as '{creation_date_str}'" if creation_date_str
                         else "No creation date") + f" - used today, {format_date_display(creation_date)}"
                self.root.after(0, self.append_and_show_warning, "Kick to Code Checker", note, short)
            # Extract and convert gender
            gender = fields_data.get('gender', 'N/A').strip().upper()
            if gender in ['M', 'MALE']:
                gender_full = 'Male'
            elif gender in ['F', 'FEMALE']:
                gender_full = 'Female'
            else:
                gender_full = '' # Use blank as fallback to match NAV options
            # Extract and parse pre_app_date
            pre_app_date_str = fields_data.get('pre app date', '').strip()
            if pre_app_date_str:
                pre_app_date = parse_pre_app_date(pre_app_date_str)
                if pre_app_date is None:
                    # A misread date (e.g. '20/97/2026') can't be checked against the
                    # delivery date, so a person has to look at it.
                    print(f"Failed to parse pre_app_date: '{pre_app_date_str}'")
                    self.root.after(0, self.append_and_show_warning, "Kick to Code Checker",
                                    f"The pre-app date was read as '{pre_app_date_str}', which "
                                    f"isn't a date, so it couldn't be checked. Check the pre-app "
                                    f"date on the form and in NAV.",
                                    f"Pre-app date unreadable ({pre_app_date_str})")
                else:
                    # A misread year (e.g. '08/01/0207' for 2027) gave a delivery date NAV
                    # refuses, so the whole order failed. Only trust a pre-app date within a
                    # year either side of today; otherwise ignore it and let the checker fix it.
                    today = datetime.date.today()
                    pre_app_dt = datetime.date.fromisoformat(pre_app_date)
                    if not (today - datetime.timedelta(days=366) <= pre_app_dt
                            <= today + datetime.timedelta(days=366)):
                        print(f"Ignoring implausible pre_app_date: '{pre_app_date_str}' -> {pre_app_date}")
                        self.root.after(0, self.append_and_show_warning, "Kick to Code Checker",
                                        f"The pre-app date was read as '{pre_app_date_str}', which "
                                        f"can't be right, so it was ignored and the normal delivery "
                                        f"date used. Check the pre-app date in NAV.",
                                        f"Pre-app date unreadable ({pre_app_date_str})")
                        pre_app_date = None
            else:
                pre_app_date = None
            print(f"Parsed pre_app_date: {pre_app_date}")
            logic_file_name = None
            if model_id == MODEL_IDS['Insoles']:
                form_type = self.determine_form_type(fields_data)
                if not form_type:
                    query_message = "No form type found in the extracted data. Please raise a query."
                    self.root.after(0, self.append_and_show_info, "Query", query_message)
                    form_type = 'tci'
                elif form_type == 'other':
                    form_type = 'tci'
                form_type = ''.join(char for char in form_type if char.isalnum() or char in ('_', '-')).lower()
                print(f"Form type: {form_type}")
                logic_file_mapping = {
                    'tci': 'tci_logic.txt',
                    'simple': 'simple_insole_logic.txt',
                    'cradle': 'tci_logic.txt',
                    'handmold': 'tci_logic.txt'
                }
                logic_file_name = logic_file_mapping.get(form_type)
                print(f"Logic file name: {logic_file_name}")
                if not logic_file_name:
                    raise ValueError(f"No logic file mapping found for form type '{form_type}'.")
                passed_codes = generate_insole_codes(self, content)
                if passed_codes:
                    content += f"\n\nPassed code:\n{passed_codes}"
                    print(f"Passed codes added to content: {passed_codes}")
                else:
                    print("No passed codes generated.")
            elif model_id == MODEL_IDS['AFOs']:
                logic_file_name = 'afo_logic.txt'
                print(f"Logic file name: {logic_file_name}")
                passed_codes = generate_afo_codes(self, content)
                if passed_codes:
                    content += f"\n\nPassed code:\n{passed_codes}"
                    print(f"Passed codes added to content: {passed_codes}")
                else:
                    print("No passed codes generated.")
            elif model_id == MODEL_IDS['Bespoke']:
                logic_file_name = 'bespoke_logic.txt'
                print(f"Logic file name: {logic_file_name}")
                passed_codes = generate_bespoke_codes(self, content)
                if passed_codes:
                    content += f"\n\nPassed code:\n{passed_codes}"
                    print(f"Passed codes added to content: {passed_codes}")
                else:
                    print("No passed codes generated.")
            elif model_id == MODEL_IDS['Modular']:
                logic_file_name = 'modular_logic.txt'
                print(f"Logic file name: {logic_file_name}")
                passed_codes = generate_modular_codes(self, content)
                if passed_codes:
                    content += f"\n\nPassed code:\n{passed_codes}"
                    print(f"Passed codes added to content: {passed_codes}")
                else:
                    print("No passed codes generated.")
            elif model_id == MODEL_IDS['Kafo']:
                logic_file_name = 'kafo_logic.txt'
                print(f"Logic file name: {logic_file_name}")
                passed_codes = generate_kafo_codes(self, content)
                if passed_codes:
                    content += f"\n\nPassed code:\n{passed_codes}"
                    print(f"Passed codes added to content: {passed_codes}")
                else:
                    print("No passed codes generated.")
            elif model_id == MODEL_IDS['Repairs']:
                logic_file_name = 'repairs_logic.txt'
                print(f"Logic file name: {logic_file_name}")
                passed_codes = generate_repairs_codes(self, content)
                if passed_codes:
                    content += f"\n\nPassed code:\n{passed_codes}"
                    print(f"Passed codes added to content: {passed_codes}")
                else:
                    print("No passed codes generated.")
            elif model_id == MODEL_IDS['A&M']:
                logic_file_name = 'adapts_and_modifications_logic.txt'
                print(f"Logic file name: {logic_file_name}")
                passed_codes = generate_adapts_and_modifications_codes(self, content)
                if passed_codes:
                    content += f"\n\nPassed code:\n{passed_codes}"
                    print(f"Passed codes added to content: {passed_codes}")
                else:
                    print("No passed codes generated.")
            else:
                raise ValueError(f"Unknown model ID '{model_id}'.")
            # Basingstoke's insole tariff works differently from the other clinics' (the tariff
            # plus extras on top), so a code checker looks at every one. Covers insole forms and
            # the insole part of a bespoke or modular order.
            if (passed_codes and re.search(r"TARIFF (SIMPLE INSOLE|TCI'S)", passed_codes)
                    and get_customer_no(clinic.strip()) == BASINGSTOKE):
                self.root.after(0, self.append_and_show_warning, "Kick to Code Checker",
                                "Basingstoke insole tariff. Please Kick to Code Checker.",
                                "Basingstoke insole tariff")
            logic_file_path = os.path.join(os.getcwd(), 'logic_folder', logic_file_name)
            print(f"Logic file path: {logic_file_path}")
            logic_content = self.read_logic_file(logic_file_path)
            if logic_content.startswith("Error reading the logic file"):
                raise ValueError(logic_content)
            if self.cancelled_by_user():
                return
            if collect_only:
                # Multi-form PDF: stop here and hand the prepared form back, so the caller
                # can merge it with the other forms and raise ONE order (process_pdf_entry).
                return {
                    'content': content,
                    'passed_codes': passed_codes,
                    'logic_content': logic_content,
                    'AutoDocRef': AutoDocRef,
                    'clinic': clinic,
                    'creation_date': creation_date,
                    'patient_name': patient_name,
                    'gender_full': gender_full,
                    'order_category_code': order_category_code,
                    'pre_app_date': pre_app_date,
                    'fields_data': fields_data,
                    'model_id': model_id,
                }
            # Call process_api_call and capture its return values
            success, sales_order_no, messages, log_file_path, already_exists = self.process_api_call(content, logic_content, AutoDocRef, clinic, creation_date,
                                                                                    patient_name, gender_full, order_category_code, pre_app_date)
            # Skip the work ticket if the order already existed (message already shown
            # by attempt_nav_upload) so we never append a duplicate set of details.
            if success and sales_order_no and not already_exists:
                model_name = next((k for k, v in MODEL_IDS.items() if v == model_id), None)
                # Work tickets (NAV medical details) are only generated for Bespoke and Modular forms
                if model_name in ("Bespoke", "Modular"):
                    self.process_and_post_medical_details(model_name, fields_data, sales_order_no, log_file_path)
        except TimeoutError as e:
            error_msg = ("The form reader (Azure) didn't reply in time, so no order was made in NAV. "
                         "Run the form again in a minute. If it keeps happening, the reader may be down "
                         f"- tell Hamish. ({e})")
            self.log_problem("Timeout Error", error_msg, start_log=not collect_only)
            self.root.after(0, messagebox.showerror, "Timeout Error", error_msg)
            print(error_msg)
        except RuntimeError as e:
            error_msg = (f"The app couldn't reach the form reader (Azure), so no order was made in NAV. "
                         f"Check the internet connection and run the form again. ({e})")
            self.log_problem("Network Error", error_msg, start_log=not collect_only)
            self.root.after(0, messagebox.showerror, "Network Error", error_msg)
            print(error_msg)
        except Exception as e:
            error_msg = (f"Something went wrong reading this form, so no order was made in NAV. "
                         f"Run the form again. If it happens again, tell Hamish the AutoDocRef.\n\n"
                         f"Details: {e}")
            self.log_problem("Error", error_msg, start_log=not collect_only)
            self.root.after(0, messagebox.showerror, "Error", error_msg)
            print(f"ERROR - {error_msg}")
            # The message alone (e.g. just "'clinic'" for a missing key) says nothing about
            # where it failed, so print the full traceback with file and line numbers too.
            import traceback
            traceback.print_exc()
        finally:
            # While collecting the forms of a multi-form PDF, leave the popup up and hold
            # the warnings back - process_pdf_entry tidies up once after the single order.
            if attempt == 1 and not collect_only:
                self.root.after(0, self.close_loading_popup)
                self.root.after(0, self.show_pending_warnings)
                self.root.after(0, lambda: self.upload_pdf_button.config(state='normal'))

    def extract_fields_from_result(self, result):
        """Extract relevant fields from Azure analysis result."""
        fields_data = {}
        for document in result.documents:
            for name, field in document.fields.items():
                field_value = field.value if field.value else field.content
                if field_value and str(field_value).lower() not in ['none', 'unselected']:
                    fields_data[name.strip()] = field_value.strip()
        return fields_data
        
    def determine_form_type(self, data):
        """
        Determine the form type based on the extracted data.
        (Now also checks for 'insole type other' if no standard form is found)
        """
        form_type = None

        for key, value in data.items():
            key_lower = key.lower()
            value_lower = value.lower()
            if key_lower == 'insole type tci' and value_lower == 'selected':
                form_type = 'tci'
                break
            elif key_lower == 'insole type simple' and value_lower == 'selected':
                form_type = 'simple'
                break
            elif key_lower == 'insole type hand mould' and value_lower == 'selected':
                form_type = 'handmold'
                break
            elif key_lower == 'insole type cradle' and value_lower == 'selected':
                form_type = 'cradle'
                break
            elif key_lower == 'afo' and value_lower == 'selected':
                form_type = 'afo'
                break

        # -- New: If we found nothing, check if 'insole type other' has a value
        if not form_type:
            other_value = data.get('insole type other', '').strip().lower()
            if other_value and other_value != 'unselected':
                # We'll treat "other" as a valid form type and skip the popup
                form_type = 'other'
        return form_type

    def update_loading_message(self, new_message):
        """Update the loading pop-up message."""
        global base_message
        base_message = new_message
        loading_label.config(text=f"{base_message}\n{dot_index * '.'}")

    def cancelled_by_user(self):
        """Check whether the user cancelled via the loading popup. Cleans up if so."""
        if processing_cancel_event.is_set():
            print("Order cancelled by user.")
            self.root.after(0, lambda: self.append_to_result_text("Order cancelled by user.", 'error'))
            self.root.after(0, self.close_loading_popup)
            self.root.after(0, lambda: self.upload_pdf_button.config(state='normal'))
            return True
        return False

    def check_for_base(self, content):
        content_lower = content.lower()
        lines = content_lower.split('\n')
        has_base = False
        for line in lines:
            if line.startswith('base ') and 'selected' in line:
                has_base = True
                break
        if not has_base:
            query_message = "No base selected in the form. Please raise a query."
            self.root.after(0, self.append_and_show_info, "Query", query_message)
            return query_message
        else:
            return None  # No query needed

    def is_carbon_selected(self, content):
        content_lower = content.lower()
        lines = content_lower.split('\n')
        for line in lines:
            if line.startswith('base carbon') and 'selected' in line:
                return True
        return False
            
    def process_and_post_medical_details(self, model_name, extracted, sales_order_no, log_file_path=None):
        """Process extracted fields into grouped details and post to NAV MedicalDetails."""
        # Get groups for the model
        groups_to_use = MODEL_GROUPS.get(model_name, {})
        if not groups_to_use:
            self.append_to_result_text(f"No groups defined for model: {model_name}", 'error')
            return

        # Special handling dictionaries
        special_group_lines = {}
        consumed_fields = set()
        # Start after any detail lines create_sales_order already wrote (e.g. the
        # 'Special Instructions' line at Line_No 100000) to avoid key collisions.
        from NavApi import get_next_medical_detail_line_no, post_to_nav_medical_detail
        line_no = get_next_medical_detail_line_no(sales_order_no)

        # Track upload outcomes so the final message reflects what actually posted.
        posted_count = 0
        failed_count = 0

        def _post(operation, detail_text, ln):
            nonlocal posted_count, failed_count
            if post_to_nav_medical_detail(sales_order_no, operation, detail_text, ln):
                posted_count += 1
            else:
                failed_count += 1

        # Special rocker handling for Bespoke
        if model_name == "Bespoke":
            rocker_fields_bespoke = [
                "right standard rocker", "left standard rocker",
                "left plr rocker", "right plr rocker",
                "right two point rocker", "left two point rocker",
                "toe protector right", "toe protector left",
                "welt protector right", "welt protector left",
            ]
            apex_field = "height on apex"
            rocker_bases = {}
            for f in rocker_fields_bespoke:
                v = extracted.get(f)
                if not v or v.strip().lower() != "selected":
                    continue
                norm_f = self.normalise(f)
                side, base = self.split_side_base(norm_f)
                if base and side:
                    rocker_bases.setdefault(base, set()).add(side)
            if rocker_bases:
                apex_val = extracted.get(apex_field)
                for base, sides in rocker_bases.items():
                    if not sides:
                        continue
                    if "Right" in sides and "Left" in sides:
                        rocker_text = f"{base.capitalize()} = Right and Left"
                    else:
                        side_text = " and ".join(sorted(sides))
                        rocker_text = f"{base.capitalize()} = {side_text}"
                    parts = [rocker_text]
                    if apex_val:
                        parts.append(f"Height on apex = {apex_val}")
                    combo_text = " | ".join(parts)
                    special_group_lines.setdefault("Finishing", []).append(combo_text)
                for f in rocker_fields_bespoke:
                    v = extracted.get(f)
                    if v and v.strip().lower() == "selected":
                        consumed_fields.add(f)
                if apex_val:
                    consumed_fields.add(apex_field)

        # Similar for Modular (copy the original logic)
        if model_name == "Modular":
            rocker_fields_modular = [
                "right rocker standard", "left rocker standard",
                "right rocker plr", "left rocker plr",
                "right rocker two point", "left rocker two point",
                "right rocker toe protector", "left rocker toe protector",
                "right rocker welt protector", "left rocker welt protector",
            ]
            apex_field = "height on apex"
            rocker_bases = {}
            for f in rocker_fields_modular:
                v = extracted.get(f)
                if not v or v.strip().lower() != "selected":
                    continue
                norm_f = self.normalise(f)
                side, base = self.split_side_base(norm_f)
                if base and side:
                    rocker_bases.setdefault(base, set()).add(side)
            if rocker_bases:
                apex_val = extracted.get(apex_field)
                for base, sides in rocker_bases.items():
                    if not sides:
                        continue
                    if "Right" in sides and "Left" in sides:
                        rocker_text = f"{base.capitalize()} = Right and Left"
                    else:
                        side_text = " and ".join(sorted(sides))
                        rocker_text = f"{base.capitalize()} = {side_text}"
                    parts = [rocker_text]
                    if apex_val:
                        parts.append(f"Height on apex = {apex_val}")
                    combo_text = " | ".join(parts)
                    special_group_lines.setdefault("Finishing", []).append(combo_text)
                for f in rocker_fields_modular:
                    v = extracted.get(f)
                    if v and v.strip().lower() == "selected":
                        consumed_fields.add(f)
                if apex_val:
                    consumed_fields.add(apex_field)

        # Process each group
        for group_name, fields in groups_to_use.items():
            first_in_group = True
            posted_any = False
            already_merged = set()

            # Buffer for Insole Room in Bespoke/Modular
            buffer_lines = None
            if model_name in ("Bespoke", "Modular") and group_name == "Insole Room":
                buffer_lines = []

            normalised_map = {self.normalise(f): f for f in fields}

            for field in fields:
                if field in already_merged or self.normalise(field) in already_merged:
                    continue

                if model_name in ("Bespoke", "Modular") and field in consumed_fields:
                    continue

                val = extracted.get(field)
                val_norm = val.lower() if val else None
                norm = self.normalise(field)

                side, base = self.split_side_base(norm)

                merged_posted = False

                # Merge Left/Right with "selected"
                if base and side and val_norm == "selected":
                    other_side_cap = "Left" if side == "Right" else "Right"
                    full_counter = None
                    for norm_candidate, orig_candidate in normalised_map.items():
                        if orig_candidate == field:
                            continue
                        if model_name in ("Bespoke", "Modular") and orig_candidate in consumed_fields:
                            continue
                        if orig_candidate in already_merged or self.normalise(orig_candidate) in already_merged:
                            continue

                        s2, b2 = self.split_side_base(norm_candidate)
                        if b2 == base and s2 == other_side_cap:
                            full_counter = orig_candidate
                            break

                    if full_counter:
                        cv = extracted.get(full_counter)
                        if cv and cv.lower() == "selected":
                            pretty = base.capitalize()
                            merged_text = f"{pretty} = Right and Left"
                            if model_name in ("Bespoke", "Modular"):
                                merged_text = merged_text.upper()

                            if buffer_lines is not None:
                                buffer_lines.append(merged_text)
                                posted_any = True
                            else:
                                operation = group_name if first_in_group else ""
                                first_in_group = False
                                posted_any = True
                                _post(operation, merged_text, line_no)
                                line_no += 10000

                            already_merged.add(field)
                            already_merged.add(full_counter)
                            already_merged.add(norm)
                            already_merged.add(self.normalise(full_counter))

                            merged_posted = True

                # Merge Left/Right with numeric/other values
                elif base and side and val and val_norm not in ("selected", "unselected"):
                    other_side_cap = "Left" if side == "Right" else "Right"
                    full_counter = None
                    for norm_candidate, orig_candidate in normalised_map.items():
                        if orig_candidate == field:
                            continue
                        if model_name in ("Bespoke", "Modular") and orig_candidate in consumed_fields:
                            continue
                        if orig_candidate in already_merged or self.normalise(orig_candidate) in already_merged:
                            continue

                        s2, b2 = self.split_side_base(norm_candidate)
                        if b2 == base and s2 == other_side_cap:
                            full_counter = orig_candidate
                            break

                    if full_counter:
                        cv = extracted.get(full_counter)
                        cv_norm = cv.lower() if cv else None
                        if cv and cv_norm not in ("selected", "unselected"):
                            pretty = base.capitalize()
                            if side == "Right":
                                rv, lv = val, cv
                            else:
                                rv, lv = cv, val

                            merged_text = f"{pretty} = Right: {rv} | Left: {lv}"
                            if model_name in ("Bespoke", "Modular"):
                                merged_text = merged_text.upper()

                            if buffer_lines is not None:
                                buffer_lines.append(merged_text)
                                posted_any = True
                            else:
                                operation = group_name if first_in_group else ""
                                first_in_group = False
                                posted_any = True
                                _post(operation, merged_text, line_no)
                                line_no += 10000

                            already_merged.add(field)
                            already_merged.add(full_counter)
                            already_merged.add(norm)
                            already_merged.add(self.normalise(full_counter))

                            merged_posted = True

                if merged_posted:
                    continue

                detail = self._format_detail_value(field, val)
                if detail:
                    if model_name in ("Bespoke", "Modular"):
                        detail = detail.upper()

                    if buffer_lines is not None:
                        buffer_lines.append(detail)
                        posted_any = True
                    else:
                        operation = group_name if first_in_group else ""
                        first_in_group = False
                        posted_any = True
                        _post(operation, detail, line_no)
                        line_no += 10000

            if buffer_lines is not None and buffer_lines:
                idx = 0
                n = len(buffer_lines)
                while idx < n:
                    d1 = buffer_lines[idx]
                    if idx + 1 < n:
                        d2 = buffer_lines[idx + 1]
                        combined = f"{d1}     |     {d2}"
                        idx += 2
                    else:
                        combined = d1
                        idx += 1

                    operation = group_name if first_in_group else ""
                    first_in_group = False
                    _post(operation, combined, line_no)
                    line_no += 10000

            special_lines = special_group_lines.get(group_name, [])
            if special_lines:
                for text in special_lines:
                    detail_text = text
                    if model_name in ("Bespoke", "Modular"):
                        detail_text = detail_text.upper()
                    operation = group_name if first_in_group else ""
                    first_in_group = False
                    posted_any = True
                    _post(operation, detail_text, line_no)
                    line_no += 10000
            if posted_any:
                _post("", " ", line_no)
                line_no += 10000

        total_count = posted_count + failed_count

        # Log if path provided
        if log_file_path:
            with open(log_file_path, 'a', encoding='utf-8') as f:
                if failed_count == 0:
                    f.write(f"\n[Work ticket uploaded to NAV: {posted_count} line(s)]\n")
                else:
                    f.write(f"\n[Work ticket PARTIAL upload to NAV: {posted_count} ok, {failed_count} FAILED of {total_count}]\n")

        if failed_count == 0:
            self.append_to_result_text(f"✅ Work ticket details uploaded to NAV ({posted_count} line(s)).", 'success')
        else:
            self.append_to_result_text(
                f"⚠️ The order was made, but {failed_count} of {total_count} work ticket line(s) didn't upload to NAV. Add the missing details to the work ticket in NAV by hand.",
                'error'
            )

        return failed_count == 0

def attempt_nav_upload(customer_no, prescriber, original_order_date, request_delivery_date,
                       auto_doc_ref, order_category_code, form_type, log_file_path=None,
                       final_codes=None, patient_name=None, gender_full=None, pre_app_date=None,
                       external_doc_no=None):
    """
    Attempts to create a sales order in NAV using the provided parameters with enhanced error handling.
  
    Args:
        customer_no (str): The customer number.
        prescriber (str): The prescriber number (e.g., 'GB-CONT0001').
        original_order_date (str): The original order date in 'YYYY-MM-DD' format.
        request_delivery_date (str): The requested delivery date in 'YYYY-MM-DD' format.
        auto_doc_ref (str): The auto document reference.
        order_category_code (str): The dynamic order category code.
        form_type (str): The type of form ('insoles', 'afos', 'bespoke', 'modular', or 'unknown').
        log_file_path (str, optional): Path to the log file for recording outcomes.
        final_codes (list, optional): List of final codes to include in the sales order lines.
        patient_name (str, optional): The patient's name.
        gender_full (str, optional): The patient's gender ("Male", "Female", or "Unknown").
        pre_app_date (str, optional): The pre-appointed date in 'YYYY-MM-DD' format.
        header_fields (dict, optional): Additional header fields like Style, Colour, etc.
  
    Returns:
        tuple: (success, sales_order_no, messages as (text, tag) pairs, already_exists, NAV's
        copy of the created order as a dict or None)
    """
    try:
        # Worked out by process_api_call (external_document) and used for both the upload and
        # the log, so they always match. Printed and logged BEFORE the upload, so it can be
        # checked even when NAV is unreachable.
        if not external_doc_no:
            external_doc_no = external_document_number(customer_no, auto_doc_ref)
        print(f"External Document No: {external_doc_no}")
        if log_file_path:
            with open(log_file_path, 'a', encoding='utf-8') as f:
                f.write(f"External Document No: {external_doc_no}\n")
        result = create_sales_order(
            sell_to_customer_no=customer_no,
            prescriber=prescriber,
            original_order_date=original_order_date,
            request_delivery_date=request_delivery_date,
            auto_doc_ref=auto_doc_ref,
            order_category_code=order_category_code,
            form_type=form_type,
            final_codes=final_codes if final_codes else [],
            patient_name=patient_name if patient_name else "",
            gender=gender_full,
            pre_app_date=pre_app_date,
            external_document_no=external_doc_no,
        )
      
        success = result.get('success', False)
        sales_order_no = result.get('sales_order_no', None)
        error_messages = result.get('error_messages', [])
        already_exists = result.get('already_exists', False)
        # Every NAV step (duplicate check, numbers tried, NAV's answers), for working out
        # failures later. One line each, starting [NAV], so the logs can be searched.
        nav_log = result.get('nav_log', [])
        for line in nav_log:
            print(f"[NAV] {line}")
        if log_file_path and nav_log:
            with open(log_file_path, 'a', encoding='utf-8') as f:
                for line in nav_log:
                    f.write(f"[NAV] {line}\n")
                f.write(f"[NAV] {datetime.datetime.now():%H:%M:%S} upload finished\n")

        # If the order was already in NAV, don't re-post anything (no duplicate
        # work ticket / lines). Surface a single clear message and bail out.
        if already_exists:
            info_msg = (f"ℹ️ Already in NAV as {sales_order_no} - nothing was uploaded again, so "
                        f"there is no duplicate.")
            if log_file_path:
                with open(log_file_path, 'a', encoding='utf-8') as f:
                    f.write(f"[INFO] Order already exists in NAV: {sales_order_no}. Work ticket not re-uploaded.\n")
            return success, sales_order_no, [(info_msg, 'info')], already_exists, None

        ui_messages = []
        log_messages = []
      
        if sales_order_no:
            ui_messages.append((f"✅ Created Sales Order: {sales_order_no}", 'success'))
            log_messages.append(f"[SUCCESS] Created Sales Order: {sales_order_no}")
            today_str = datetime.date.today().strftime("%Y-%m-%d")
            order_data_log = {
                "No": sales_order_no,
                "Sell_to_Customer_No": customer_no,
                "Original_Order_Date": original_order_date,
                "Order_Date": today_str,
                "Document_Date": today_str,
                "Order_Category_Code": order_category_code,
                "Prescriber": prescriber,
                "Send_For": "Send for Finish",
                "Requested_Delivery_Date": request_delivery_date,
                "Pad_No": auto_doc_ref,
                "Patient_Name": patient_name if patient_name else "Unknown",
                "Patient_Gender": gender_full,
                "External_Document_No": external_doc_no
            }
            if pre_app_date:
                order_data_log["Pre_appointed_Date"] = pre_app_date
            log_messages.append("\nUploaded Order Data:\n" + json.dumps(order_data_log, indent=4))
            for error in error_messages:
                ui_messages.append((explain_nav_error(error, True, auto_doc_ref, external_doc_no,
                                                      prescriber, customer_no), 'error'))
                log_messages.append(f"[ERROR] {error}")
        else:
            for error in error_messages:
                if result.get('duplicate_check_failed'):
                    # NAV couldn't say whether the order already exists, so none was created.
                    ui_msg = ("❌ The app couldn't check NAV for an existing order, so no order was "
                              "made (to avoid making it twice). Run the form again in a minute.")
                else:
                    ui_msg = explain_nav_error(error, False, auto_doc_ref, external_doc_no,
                                               prescriber, customer_no)
                ui_messages.append((ui_msg, 'error'))
                log_messages.append(f"[ERROR] {error}")

        if log_file_path:
            with open(log_file_path, 'a', encoding='utf-8') as f:
                for log_msg in log_messages:
                    f.write(f"{log_msg}\n")
      
        return success, sales_order_no, ui_messages, already_exists, result.get('nav_order')

    except Exception as e:
        ui_error_message = (f"❌ Something went wrong while sending the order to NAV. Search NAV for "
                            f"{auto_doc_ref} before running the form again, in case part of it was made.")
        log_error_message = f"[ERROR] Unexpected error: {str(e)}"
        if log_file_path:
            with open(log_file_path, 'a', encoding='utf-8') as f:
                f.write(f"{log_error_message}\n")
        return False, None, [(ui_error_message, 'error')], False, None
    
def explain_nav_error(error, order_made, auto_doc_ref, external_doc_no, prescriber, customer_no):
    """One of NAV's error replies as a plain line: what happened, and what to do.

    order_made: the sales order itself was created and this error came after (a code line or
    patient detail that wouldn't go on). The full error is always in the results log.
    """
    found = re.search(r'"message"\s*:\s*"((?:[^"\\]|\\.)*)"', error)
    nav_said = found.group(1).replace('\\"', '"') if found else ''
    nav_said = re.sub(r'\s*CorrelationId:.*$', '', nav_said).strip()[:200]
    said = f' NAV said: "{nav_said}"' if nav_said else ' NAV\'s reply is in the results log.'
    if order_made:
        line = re.match(r"Failed to add line (\S+?):", error)
        if line:
            return (f"❌ The order was made, but code {line.group(1)} couldn't be added to it. "
                    f"Add it to the order in NAV by hand.{said}")
        if "medical detail" in error:
            return f"❌ The order was made, but a patient detail couldn't be added. Check the order in NAV.{said}"
        return f"❌ The order was made, but something on it may be missing. Check the order's lines in NAV.{said}"
    if "Internal_InvalidTableRelation" in error and "Prescriber" in error:
        name = get_clinician_name(prescriber)
        who = f"Clinician '{name}' (prescriber number {prescriber})" if name != "Unknown" else f"Prescriber number {prescriber}"
        return (f"❌ No order was made: {who} isn't in NAV. Check the number in the Clinicians tab "
                f"against NAV, fix it, then run the form again.")
    if "Internal_InvalidTableRelation" in error and "Sell-to Customer No." in error:
        match = re.search(r"\((\w+)\)", error)
        number = match.group(1) if match else customer_no
        name = get_clinic_name(number)
        which = f"Clinic '{name}' (sell-to number {number})" if name != "Unknown" else f"Sell-to number {number}"
        return (f"❌ No order was made: {which} isn't in NAV. Check the number in the Clinics tab "
                f"against NAV, fix it, then run the form again.")
    if "Application_CallbackNotAllowed" in error and "External Document No" in error:
        return (f"❌ No order was made: NAV says External Document No. {external_doc_no} has already "
                f"been used. Usually this form is already on NAV, or the AutoDocRef was misread. "
                f"Search NAV for {auto_doc_ref} before running it again.")
    if "locked by another user" in error:
        return ("❌ No order was made: NAV was busy (someone else was saving at the same moment). "
                "Run the form again in a minute.")
    if "See the [NAV] lines" in error:
        # NAV kept saying the order number was taken (see NavApi._create_order_header).
        return ("❌ No order was made: NAV wouldn't accept a new sales order number. Nothing is wrong "
                "with the form. Run it again in a few minutes, and tell Hamish if it keeps happening.")
    if "Could not get the latest sales order number" in error:
        return ("❌ No order was made: the app couldn't reach NAV. Check NAV is working, then run "
                "the form again.")
    if "NAV stopped replying" in error:
        return f"❌ {error}"
    return (f"❌ No order was made: NAV refused it.{said} Fix the problem, then run the form again. "
            f"Tell Hamish if you're not sure what it means.")


# --- Main Application Setup ---
class EntryDialog(Toplevel):
    def __init__(self, parent, title, initial_values=None):
        Toplevel.__init__(self, parent)
        self.transient(parent)
        self.title(title)
        self.result = None
        # Create a frame for the form
        form_frame = ttk.Frame(self)
        form_frame.pack(padx=10, pady=10)
        # Labels and entries using grid
        self.customer_no_label = ttk.Label(form_frame, text="Sell to Customer No:")
        self.customer_no_entry = ttk.Entry(form_frame)
        self.customer_no_label.grid(row=0, column=0, sticky='e', padx=5, pady=5)
        self.customer_no_entry.grid(row=0, column=1, padx=5, pady=5)
        self.default_name_label = ttk.Label(form_frame, text="Default Name:")
        self.default_name_entry = ttk.Entry(form_frame)
        self.default_name_label.grid(row=1, column=0, sticky='e', padx=5, pady=5)
        self.default_name_entry.grid(row=1, column=1, padx=5, pady=5)
        self.insoles_required_by_label = ttk.Label(form_frame, text="Insoles (working days):")
        self.insoles_required_by_entry = ttk.Entry(form_frame)
        self.insoles_required_by_label.grid(row=2, column=0, sticky='e', padx=5, pady=5)
        self.insoles_required_by_entry.grid(row=2, column=1, padx=5, pady=5)
        self.footware_required_by_label = ttk.Label(form_frame, text="Footwear (working days):")
        self.footware_required_by_entry = ttk.Entry(form_frame)
        self.footware_required_by_label.grid(row=3, column=0, sticky='e', padx=5, pady=5)
        self.footware_required_by_entry.grid(row=3, column=1, padx=5, pady=5)
        self.adaptions_required_by_label = ttk.Label(form_frame, text="AFO, KAFO, A&R (working days):")
        self.adaptions_required_by_entry = ttk.Entry(form_frame)
        self.adaptions_required_by_label.grid(row=4, column=0, sticky='e', padx=5, pady=5)
        self.adaptions_required_by_entry.grid(row=4, column=1, padx=5, pady=5)
        if initial_values:
            self.customer_no_entry.insert(0, initial_values[0])
            self.default_name_entry.insert(0, initial_values[1])
            self.insoles_required_by_entry.insert(0, initial_values[2])
            self.footware_required_by_entry.insert(0, initial_values[3])
            self.adaptions_required_by_entry.insert(0, initial_values[4])
        # Button frame
        button_frame = ttk.Frame(self)
        button_frame.pack(side='bottom', fill='x', padx=10, pady=10)
        self.ok_button = ttk.Button(button_frame, text="OK", command=self.on_ok)
        self.ok_button.pack(side='left')
        self.cancel_button = ttk.Button(button_frame, text="Cancel", command=self.on_cancel)
        self.cancel_button.pack(side='right')
        # Center the dialog
        self.update_idletasks()
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        dialog_width = self.winfo_width()
        dialog_height = self.winfo_height()
        x = (screen_width - dialog_width) // 2
        y = (screen_height - dialog_height) // 2
        self.geometry(f"+{x}+{y}")
        # Grab focus
        self.grab_set()
        self.focus_set()
    def on_ok(self):
        self.result = (
            self.customer_no_entry.get(),
            self.default_name_entry.get(),
            self.insoles_required_by_entry.get(),
            self.footware_required_by_entry.get(),
            self.adaptions_required_by_entry.get()
        )
        self.destroy()
    def on_cancel(self):
        self.result = None
        self.destroy()

def create_required_by_data_tab(notebook):
    required_by_tab = ttk.Frame(notebook)
    notebook.add(required_by_tab, text="Required By Data")

    # Title label
    title_label = ttk.Label(required_by_tab, text="Required By Data", font=FONT_PAGE_TITLE)
    title_label.pack(pady=5)

    # Description label with information symbol
    description_label = ttk.Label(required_by_tab, text="\u2139 You can change how many working days each clinic gets here. Weekends and holidays are skipped.", font=FONT_PAGE_INTRO)
    description_label.pack(pady=5)

    # Frame for Treeview and scrollbars
    tree_frame = ttk.Frame(required_by_tab)
    tree_frame.pack(fill='both', expand=True)

    tree = ttk.Treeview(tree_frame, columns=('Sell_to_Customer_No', 'default_name', 'Insoles_required_by', 'footware_required_by', 'Adaptions_required_by'), show='headings')
    tree.heading('Sell_to_Customer_No', text='Sell to Customer No')
    tree.heading('default_name', text='Default Name')
    tree.heading('Insoles_required_by', text='Insoles (working days)')
    tree.heading('footware_required_by', text='Footwear (working days)')
    tree.heading('Adaptions_required_by', text='AFO, KAFO, A&R (working days)')
    tree.column('Sell_to_Customer_No', width=150, anchor='center')
    tree.column('default_name', width=200, anchor='w')
    tree.column('Insoles_required_by', width=150, anchor='center')
    tree.column('footware_required_by', width=150, anchor='center')
    tree.column('Adaptions_required_by', width=200, anchor='center')

    # Scrollbars
    vertical_scrollbar = ttk.Scrollbar(tree_frame, orient='vertical', command=tree.yview)
    horizontal_scrollbar = ttk.Scrollbar(tree_frame, orient='horizontal', command=tree.xview)
    tree.configure(yscrollcommand=vertical_scrollbar.set, xscrollcommand=horizontal_scrollbar.set)

    # Grid layout for Treeview and scrollbars
    tree.grid(row=0, column=0, sticky='nsew')
    vertical_scrollbar.grid(row=0, column=1, sticky='ns')
    horizontal_scrollbar.grid(row=1, column=0, sticky='ew')
    tree_frame.grid_rowconfigure(0, weight=1)
    tree_frame.grid_columnconfigure(0, weight=1)

    def populate_tree():
        for item in tree.get_children():
            tree.delete(item)
        conn = sqlite3.connect(release_times_db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT Sell_to_Customer_No, default_name, Insoles_required_by, footware_required_by, Adaptions_required_by FROM release_times")
        rows = cursor.fetchall()
        for row in rows:
            tree.insert('', 'end', values=row)
        conn.close()

    populate_tree()

    # Bind double-click to edit
    tree.bind('<Double-1>', lambda event: edit_entry())

    # Define functions before creating buttons
    def add_entry():
        dialog = EntryDialog(root, "Add New Entry")
        root.wait_window(dialog)
        if dialog.result:
            conn = sqlite3.connect(release_times_db_path)
            cursor = conn.cursor()
            try:
                cursor.execute("INSERT INTO release_times (Sell_to_Customer_No, default_name, Insoles_required_by, footware_required_by, Adaptions_required_by) VALUES (?, ?, ?, ?, ?)", dialog.result)
                conn.commit()
            except sqlite3.IntegrityError:
                messagebox.showerror("Already in the list", "That sell-to number is already in the list, so it wasn't added again. Edit the existing row instead.")
            conn.close()
            populate_tree()

    def edit_entry():
        selected = tree.selection()
        if not selected:
            messagebox.showinfo("No Selection", "Please select an entry to edit.")
            return
        item = tree.item(selected[0])
        values = item['values']
        dialog = EntryDialog(root, "Edit Entry", initial_values=values)
        root.wait_window(dialog)
        if dialog.result:
            conn = sqlite3.connect(release_times_db_path)
            cursor = conn.cursor()
            cursor.execute("UPDATE release_times SET default_name = ?, Insoles_required_by = ?, footware_required_by = ?, Adaptions_required_by = ? WHERE Sell_to_Customer_No = ?", (dialog.result[1], dialog.result[2], dialog.result[3], dialog.result[4], dialog.result[0]))
            conn.commit()
            conn.close()
            populate_tree()

    def delete_entry():
        selected = tree.selection()
        if not selected:
            messagebox.showinfo("No Selection", "Please select an entry to delete.")
            return
        confirm = messagebox.askyesno("Confirm Deletion", "Are you sure you want to delete the selected entry?")
        if confirm:
            item = tree.item(selected[0])
            customer_no = item['values'][0]
            conn = sqlite3.connect(release_times_db_path)
            cursor = conn.cursor()
            cursor.execute("DELETE FROM release_times WHERE Sell_to_Customer_No = ?", (customer_no,))
            conn.commit()
            conn.close()
            populate_tree()

    # Create buttons after defining functions
    button_frame = ttk.Frame(required_by_tab)
    button_frame.pack(pady=5)

    add_button = ttk.Button(button_frame, text="Add", command=add_entry)
    edit_button = ttk.Button(button_frame, text="Edit", command=edit_entry)
    delete_button = ttk.Button(button_frame, text="Delete", command=delete_entry)

    add_button.pack(side='left', padx=5)
    edit_button.pack(side='left', padx=5)
    delete_button.pack(side='left', padx=5)

    return required_by_tab, populate_tree

class HolidayRangeDialog(Toplevel):
    """Dialog to add/edit a holiday date range (DD/MM/YYYY)."""
    def __init__(self, parent, title, initial_values=None):
        Toplevel.__init__(self, parent)
        self.transient(parent)
        self.title(title)
        self.result = None
        form_frame = ttk.Frame(self)
        form_frame.pack(padx=10, pady=10)

        ttk.Label(form_frame, text="Start date (DD/MM/YYYY):").grid(row=0, column=0, sticky='e', padx=5, pady=5)
        self.start_entry = ttk.Entry(form_frame, width=20)
        self.start_entry.grid(row=0, column=1, padx=5, pady=5)

        ttk.Label(form_frame, text="End date (DD/MM/YYYY):").grid(row=1, column=0, sticky='e', padx=5, pady=5)
        self.end_entry = ttk.Entry(form_frame, width=20)
        self.end_entry.grid(row=1, column=1, padx=5, pady=5)

        ttk.Label(form_frame, text="Description (optional):").grid(row=2, column=0, sticky='e', padx=5, pady=5)
        self.desc_entry = ttk.Entry(form_frame, width=30)
        self.desc_entry.grid(row=2, column=1, padx=5, pady=5)

        if initial_values:
            # initial_values: (start_display, end_display, description)
            self.start_entry.insert(0, initial_values[0] or '')
            self.end_entry.insert(0, initial_values[1] or '')
            self.desc_entry.insert(0, initial_values[2] or '')

        button_frame = ttk.Frame(self)
        button_frame.pack(side='bottom', fill='x', padx=10, pady=10)
        ttk.Button(button_frame, text="OK", command=self.on_ok).pack(side='left')
        ttk.Button(button_frame, text="Cancel", command=self.on_cancel).pack(side='right')

        self.update_idletasks()
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        x = (screen_width - self.winfo_width()) // 2
        y = (screen_height - self.winfo_height()) // 2
        self.geometry(f"+{x}+{y}")
        self.grab_set()
        self.focus_set()
        self.start_entry.focus_set()

    def on_ok(self):
        start = parse_user_date(self.start_entry.get())
        end = parse_user_date(self.end_entry.get())
        if start is None or end is None:
            messagebox.showerror("Invalid date", "Enter start and end dates as DD/MM/YYYY.", parent=self)
            return
        if end < start:
            messagebox.showerror("Invalid range", "End date must be on or after start date.", parent=self)
            return
        description = self.desc_entry.get().strip()
        self.result = (start.strftime('%Y-%m-%d'), end.strftime('%Y-%m-%d'), description)
        self.destroy()

    def on_cancel(self):
        self.result = None
        self.destroy()

def create_holidays_tab(notebook):
    """Tab to view/add/edit/delete holiday date ranges used for delivery-date skip."""
    holidays_tab = ttk.Frame(notebook)
    notebook.add(holidays_tab, text="Holiday")

    title_label = ttk.Label(holidays_tab, text="Holiday Blackout Dates", font=FONT_PAGE_TITLE)
    title_label.pack(pady=5)

    description_label = ttk.Label(
        holidays_tab,
        text="\u2139 These days are not counted as working days for delivery dates. England bank holidays "
             "and 24 Dec - 1 Jan are skipped automatically, so only add other closures here (e.g. "
             "one-off bank holidays). Add ranges as DD/MM/YYYY (single-day ranges: start = end).",
        font=FONT_PAGE_INTRO,
        wraplength=700,
        justify='center',
    )
    description_label.pack(pady=5)

    tree_frame = ttk.Frame(holidays_tab)
    tree_frame.pack(fill='both', expand=True)

    tree = ttk.Treeview(
        tree_frame,
        columns=('Start', 'End', 'Description'),
        show='headings',
        selectmode='extended',
    )
    tree.heading('Start', text='Start date')
    tree.heading('End', text='End date')
    tree.heading('Description', text='Description')
    tree.column('Start', width=120, anchor='center')
    tree.column('End', width=120, anchor='center')
    tree.column('Description', width=300, anchor='w')

    vertical_scrollbar = ttk.Scrollbar(tree_frame, orient='vertical', command=tree.yview)
    horizontal_scrollbar = ttk.Scrollbar(tree_frame, orient='horizontal', command=tree.xview)
    tree.configure(yscrollcommand=vertical_scrollbar.set, xscrollcommand=horizontal_scrollbar.set)
    tree.grid(row=0, column=0, sticky='nsew')
    vertical_scrollbar.grid(row=0, column=1, sticky='ns')
    horizontal_scrollbar.grid(row=1, column=0, sticky='ew')
    tree_frame.grid_rowconfigure(0, weight=1)
    tree_frame.grid_columnconfigure(0, weight=1)

    def populate_tree():
        ensure_holidays_table()
        for item in tree.get_children():
            tree.delete(item)
        conn = sqlite3.connect(holidays_db_path)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, start_date, end_date, description FROM holidays "
            "ORDER BY start_date, end_date"
        )
        for row_id, start_s, end_s, desc in cursor.fetchall():
            tree.insert(
                '',
                'end',
                values=(format_date_display(start_s), format_date_display(end_s), desc or ''),
                tags=(str(row_id),),
            )
        conn.close()

    populate_tree()

    def add_entry():
        dialog = HolidayRangeDialog(root, "Add Holiday Range")
        root.wait_window(dialog)
        if dialog.result:
            start_s, end_s, description = dialog.result
            ensure_holidays_table()
            conn = sqlite3.connect(holidays_db_path)
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO holidays (start_date, end_date, description) VALUES (?, ?, ?)",
                (start_s, end_s, description),
            )
            conn.commit()
            conn.close()
            populate_tree()

    def edit_entry():
        selected = tree.selection()
        if not selected:
            messagebox.showinfo("No Selection", "Please select a holiday range to edit.")
            return
        if len(selected) > 1:
            messagebox.showinfo("Multiple Selection", "Please select only one range to edit.")
            return
        item = tree.item(selected[0])
        row_id = item['tags'][0]
        values = item['values']
        dialog = HolidayRangeDialog(root, "Edit Holiday Range", initial_values=values)
        root.wait_window(dialog)
        if dialog.result:
            start_s, end_s, description = dialog.result
            conn = sqlite3.connect(holidays_db_path)
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE holidays SET start_date = ?, end_date = ?, description = ? WHERE id = ?",
                (start_s, end_s, description, row_id),
            )
            conn.commit()
            conn.close()
            populate_tree()

    def delete_entry():
        selected = tree.selection()
        if not selected:
            messagebox.showinfo("No Selection", "Please select one or more holiday ranges to delete.")
            return
        confirm = messagebox.askyesno(
            "Confirm Deletion",
            f"Delete {len(selected)} holiday range(s)? This cannot be undone.",
        )
        if not confirm:
            return
        ids = [tree.item(sel)['tags'][0] for sel in selected]
        conn = sqlite3.connect(holidays_db_path)
        cursor = conn.cursor()
        for row_id in ids:
            cursor.execute("DELETE FROM holidays WHERE id = ?", (row_id,))
        conn.commit()
        conn.close()
        populate_tree()

    tree.bind('<Double-1>', lambda event: edit_entry())

    button_frame = ttk.Frame(holidays_tab)
    button_frame.pack(pady=5)
    ttk.Button(button_frame, text="Add", command=add_entry).pack(side='left', padx=5)
    ttk.Button(button_frame, text="Edit", command=edit_entry).pack(side='left', padx=5)
    ttk.Button(button_frame, text="Delete", command=delete_entry).pack(side='left', padx=5)

    return holidays_tab, populate_tree

def create_missing_contacts_tab(notebook):
    missing_tab = ttk.Frame(notebook)
    notebook.add(missing_tab, text="Missing Contacts")

    # Existing title label
    label = ttk.Label(missing_tab, text="Missing Clinics and Clinicians", font=FONT_PAGE_TITLE)
    label.pack(pady=5)

    # Add description label with information symbol
    description_label = ttk.Label(missing_tab, text="\u2139 Unrecognised Clinics or Clinicians appear here, where you can edit and update the Contact number.", font=FONT_PAGE_INTRO)
    description_label.pack(pady=5)

    # Define a custom style for the Treeview with larger font and increased row height
    style = ttk.Style()
    style.configure("Custom.Treeview", font=FONT_TABLE, rowheight=table_row_height())  # row height follows the font and display scaling
    style.configure("Custom.Treeview.Heading", font=FONT_TABLE_HEADING)

    # Frame for Treeview and scrollbars
    tree_frame = ttk.Frame(missing_tab)
    tree_frame.pack(fill='both', expand=True)

    # Treeview to display missing entries with custom style and centered data
    tree = ttk.Treeview(tree_frame, columns=('Type', 'Name', 'AutoDocRef'), show='headings', style="Custom.Treeview", selectmode='extended')
    tree.heading('Type', text='Type')
    tree.heading('Name', text='Name')
    tree.heading('AutoDocRef', text='AutoDocRef (click to copy)')
    tree.column('Type', width=150, minwidth=150, anchor='center')  # Width for 'Type'
    tree.column('Name', width=300, minwidth=300, anchor='center')  # Width for 'Name'
    tree.column('AutoDocRef', width=250, minwidth=200, anchor='center')

    # Scrollbars
    vertical_scrollbar = ttk.Scrollbar(tree_frame, orient='vertical', command=tree.yview)
    horizontal_scrollbar = ttk.Scrollbar(tree_frame, orient='horizontal', command=tree.xview)
    tree.configure(yscrollcommand=vertical_scrollbar.set, xscrollcommand=horizontal_scrollbar.set)

    # Grid layout for Treeview and scrollbars
    tree.grid(row=0, column=0, sticky='nsew')
    vertical_scrollbar.grid(row=0, column=1, sticky='ns')
    horizontal_scrollbar.grid(row=1, column=0, sticky='ew')
    tree_frame.grid_rowconfigure(0, weight=1)
    tree_frame.grid_columnconfigure(0, weight=1)

    # The AutoDocRefs as text, by row: the Treeview turns an all-digit one into a number, which
    # would lose any leading zero if it were read back from the table.
    ref_text = {}

    def populate_tree():
        ensure_missing_contacts_table()  # Ensure the table exists before querying
        tree.delete(*tree.get_children())
        conn = sqlite3.connect(missing_db_path)
        cursor = conn.cursor()
        refs = "auto_doc_refs" if missing_contacts_has_refs(cursor) else "''"
        cursor.execute(f"SELECT id, type, name, COALESCE({refs}, '') FROM missing_entries")
        ref_text.clear()
        for row in cursor.fetchall():
            item = tree.insert('', 'end', values=(row[1], row[2], row[3]), tags=(row[0],))
            ref_text[item] = row[3]
        conn.close()

    populate_tree()

    # One click on an AutoDocRef copies it, ready to find the form and run it again. More than
    # one form can stop for the same contact; then the cell holds them all, and all are copied.
    copied_label = ttk.Label(missing_tab, text="", font=FONT_SMALL, bootstyle='success')
    copied_label.pack()

    def copy_auto_doc_ref(event):
        if tree.identify_region(event.x, event.y) != 'cell' or tree.identify_column(event.x) != '#3':
            return
        row = tree.identify_row(event.y)
        refs = ref_text.get(row, '').strip()
        if not refs:
            return
        root.clipboard_clear()
        root.clipboard_append(refs)
        copied_label.config(text=f"Copied {refs}")
        root.after(3000, lambda: copied_label.config(text=""))

    tree.bind('<ButtonRelease-1>', copy_auto_doc_ref, add='+')

    def update_contact():
        selection = tree.selection()
        if not selection:
            messagebox.showinfo("No Selection", "Please select a missing contact to update.")
            return
        if len(selection) > 1:
            messagebox.showinfo("Multiple Selection", "Please select only one contact to update.")
            return
        item = tree.item(selection[0])
        id = item['tags'][0]
        type, name = item['values'][0], str(item['values'][1])
        code = simpledialog.askstring("Input Code", f"Enter the code for {type} '{name}':")
        if code:
            code = code.strip()
            # Save the number first. Only if that worked is the entry taken off this list -
            # otherwise it would vanish from here without ever being saved.
            if type == 'clinic':
                saved = write_to_database(
                    customers_db_path,
                    "INSERT OR REPLACE INTO customers (Docuware_Clinic_Name, Sell_to_Customer_No) VALUES (?, ?)",
                    (name, code), f"save the Sell To Number for clinic '{name}'")
            elif type == 'clinician':
                saved = write_to_database(
                    clinician_db_path,
                    "INSERT OR REPLACE INTO clinician_contacts (\"Docuware Clinician Name\", \"NAV Contact No\") VALUES (?, ?)",
                    (name, code), f"save the Prescriber Number for clinician '{name}'")
            else:
                messagebox.showerror("Could not save", f"Unknown entry type '{type}' for '{name}'.")
                return
            if saved is None:
                return  # error already shown; the entry stays on the list

            # Remove from missing_entries using id
            removed = write_to_database(missing_db_path, "DELETE FROM missing_entries WHERE id = ?", (id,),
                                        f"remove '{name}' from the Missing Contacts list")
            populate_tree()
            update_missing_contacts_count()
            if removed is None:
                return  # the number WAS saved; the error pop-up explains the list didn't update
            messagebox.showinfo("Success", f"Updated {type} '{name}' with code '{code}'.")

    def delete_contact():
        selection = tree.selection()
        if not selection:
            messagebox.showinfo("No Selection", "Please select one or more missing contacts to delete.")
            return
        confirm = messagebox.askyesno("Confirm Deletion", "Are you sure you want to delete the selected contacts? This action cannot be undone.")
        if confirm:
            try:
                conn = sqlite3.connect(missing_db_path)
                cursor = conn.cursor()
                for item_id in selection:
                    id = tree.item(item_id)['tags'][0]
                    cursor.execute("DELETE FROM missing_entries WHERE id = ?", (id,))
                conn.commit()
                conn.close()
                populate_tree()
                update_missing_contacts_count()
                messagebox.showinfo("Success", "Deleted selected contacts.")
            except Exception as e:
                messagebox.showerror("Error", f"Failed to delete contacts: {str(e)}")

    # Buttons
    refresh_button = ttk.Button(missing_tab, text="Refresh", command=populate_tree)
    refresh_button.pack(pady=5)

    update_button = ttk.Button(missing_tab, text="Update Selected", command=update_contact)
    update_button.pack(pady=5)

    delete_button = ttk.Button(missing_tab, text="Delete Selected", command=delete_contact)
    delete_button.pack(pady=5)

    return missing_tab, populate_tree

def _squash(text):
    """Lower case with everything but letters and digits removed, so 'Oak Tree', 'oaktree' and
    'Oak-Tree' all compare equal, and 'GB-CUST01957' matches '01957'."""
    return re.sub(r'[^a-z0-9]', '', str(text).lower())


def search_rows(rows, query):
    """Filter (name, number) rows by what was typed in a search box.

    Every word typed must appear somewhere in the row - in the name or the number - so
    "kingston diab" finds "Kingston DIABETIC" and "lister 2426" finds "Lister (GB-CUST02426)".
    Spaces and punctuation are ignored when comparing, so "oaktree" finds "Oak Tree". Names that
    START with what was typed are listed first, then the rest, each alphabetically.
    Plain substring checks on a few hundred rows - instant on every keypress.
    """
    words = query.lower().split()
    if not words:
        return sorted(rows, key=lambda row: str(row[0]).lower())
    matches = []
    for row in rows:
        plain = ' '.join(str(value) for value in row).lower()
        squashed = _squash(plain)
        if all(word in plain or (_squash(word) and _squash(word) in squashed) for word in words):
            matches.append(row)
    query_squashed = _squash(query)
    return sorted(matches, key=lambda row: (not _squash(row[0]).startswith(query_squashed),
                                            str(row[0]).lower()))


def add_search_bar(tab, tree, load_rows, noun):
    """Put a search box above a two-column list and return the function that fills the list.

    load_rows() reads the rows fresh from the database each time, so an edit made in the list
    is never hidden behind an out-of-date copy while searching. Esc clears the search.
    """
    bar = ttk.Frame(tab)
    bar.pack(fill='x', padx=10, pady=(0, 6), before=tree)
    ttk.Label(bar, text="Search", font=FONT_CAPTION).pack(side='left', padx=(0, 8))
    search_var = tk.StringVar()
    entry = ttk.Entry(bar, textvariable=search_var, width=36)
    entry.pack(side='left')
    count_label = ttk.Label(bar, text="", font=FONT_SMALL, bootstyle='secondary')
    count_label.pack(side='left', padx=(10, 0))

    def fill():
        all_rows = load_rows()
        shown = search_rows(all_rows, search_var.get())
        tree.delete(*tree.get_children())
        for row in shown:
            tree.insert('', 'end', values=row)
        if search_var.get().strip():
            count_label.config(text=f"{len(shown)} of {len(all_rows)} {noun}")
        else:
            count_label.config(text=f"{len(all_rows)} {noun}")

    search_var.trace_add('write', lambda *args: fill())
    entry.bind('<Escape>', lambda event: search_var.set(''))
    return fill


def create_clinics_tab(notebook):
    clinics_tab = ttk.Frame(notebook)
    notebook.add(clinics_tab, text="Clinics")

    # Existing title label
    label = ttk.Label(clinics_tab, text="Clinics Database", font=FONT_PAGE_TITLE)
    label.pack(pady=5)

    # Add description label with information symbol
    description_label = ttk.Label(clinics_tab, text="\u2139 This is the Clinics database, the clinic names come from Docuware. You can edit the Clinic Number here.", font=FONT_PAGE_INTRO)
    description_label.pack(pady=5)

    # Create Treeview
    tree = ttk.Treeview(clinics_tab, columns=('Clinic Name', 'Sell To Number'), show='headings')
    tree.heading('Clinic Name', text='Clinic Name')
    tree.heading('Sell To Number', text='Sell To Number')
    tree.column('Clinic Name', width=300, anchor='w')
    tree.column('Sell To Number', width=150, anchor='center')
    tree.pack(fill='both', expand=True)

    # Add scrollbar
    scrollbar = ttk.Scrollbar(clinics_tab, orient='vertical', command=tree.yview)
    scrollbar.pack(side='right', fill='y')
    tree.configure(yscrollcommand=scrollbar.set)

    # Fills the list, filtered by the search box above it (sorted by clinic name).
    populate_clinics_tree = add_search_bar(clinics_tab, tree, get_all_clinics, "clinics")

    # Initial population
    populate_clinics_tree()

    # Bind double-click
    tree.bind('<Double-1>', lambda event: edit_clinic_sell_to(tree))

    # Refresh button
    refresh_button = ttk.Button(clinics_tab, text="Refresh", command=populate_clinics_tree)
    refresh_button.pack(pady=5)

    return clinics_tab, populate_clinics_tree

def write_to_database(db_path, sql, params, what):
    """Run one write (INSERT/UPDATE/DELETE) and say plainly if it failed.

    Returns the number of rows changed, or None if it failed. The deployed app has no terminal
    (it is built --windowed), so a database error used to vanish without a trace and the edit
    simply didn't happen. Now the error, and the file it was writing to, are shown in a pop-up.
    """
    try:
        conn = sqlite3.connect(db_path, timeout=10)  # wait up to 10s if another user is writing
        try:
            cursor = conn.cursor()
            cursor.execute(sql, params)
            conn.commit()
            return cursor.rowcount
        finally:
            conn.close()
    except Exception as e:
        print(f"ERROR - could not {what} in {db_path}: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        error_text = str(e).lower()
        if isinstance(e, PermissionError) or 'readonly' in error_text or 'unable to open' in error_text:
            # The usual cause on the shared VM: the Windows account only has "Read & execute" on
            # the databases folder, so it can read the lists but not save to them.
            reason = ("Your Windows account is not allowed to change this file. Ask an admin to "
                      "give you 'Modify' access to the databases folder.")
        elif 'locked' in error_text:
            reason = ("Someone else is saving to this file at the moment. Wait a minute and "
                      "try again.")
        else:
            reason = "Something went wrong while saving."
        messagebox.showerror(
            "Could not save",
            f"Could not {what}.\n\n"
            f"{reason}\n\n"
            f"Details: {type(e).__name__}: {e}\n"
            f"File: {db_path}")
        return None


def warn_nothing_changed(what, name):
    """The save ran without an error but matched no row - say so rather than look like it worked."""
    print(f"WARNING - {what}: no row matched '{name}', nothing was changed.")
    messagebox.showwarning(
        "Nothing changed",
        f"Could not {what}: no entry called '{name}' was found in the database, "
        f"so nothing was changed. Press Refresh and try again.")


def edit_clinic_sell_to(tree):
    selected_item = tree.selection()
    if not selected_item:
        return
    item = tree.item(selected_item)
    clinic_name, current_sell_to = item['values']
    new_sell_to = simpledialog.askstring("Edit Sell To Number", f"Enter new Sell To Number for {clinic_name}:", initialvalue=current_sell_to)
    if new_sell_to:
        what = f"update the Sell To Number for clinic '{clinic_name}'"
        changed = write_to_database(
            customers_db_path,
            "UPDATE customers SET Sell_to_Customer_No = ? WHERE Docuware_Clinic_Name = ?",
            (new_sell_to, clinic_name), what)
        if changed is None:
            return  # error already shown
        if changed == 0:
            warn_nothing_changed(what, clinic_name)
            return
        # Update Treeview
        tree.item(selected_item, values=(clinic_name, new_sell_to))

def create_clinicians_tab(notebook):
    clinicians_tab = ttk.Frame(notebook)
    notebook.add(clinicians_tab, text="Clinicians")

    # Existing title label
    label = ttk.Label(clinicians_tab, text="Clinicians Database", font=FONT_PAGE_TITLE)
    label.pack(pady=5)

    # Add description label with information symbol
    description_label = ttk.Label(clinicians_tab, text="\u2139 This is the Clinicians database, the clinic names come from Docuware. You can edit the Customer Number here.", font=FONT_PAGE_INTRO)
    description_label.pack(pady=5)

    # Create Treeview
    tree = ttk.Treeview(clinicians_tab, columns=('Clinician Name', 'Prescriber Number'), show='headings')
    tree.heading('Clinician Name', text='Clinician Name')
    tree.heading('Prescriber Number', text='Prescriber Number')
    tree.column('Clinician Name', width=300, anchor='w')
    tree.column('Prescriber Number', width=150, anchor='center')
    tree.pack(fill='both', expand=True)

    # Add scrollbar
    scrollbar = ttk.Scrollbar(clinicians_tab, orient='vertical', command=tree.yview)
    scrollbar.pack(side='right', fill='y')
    tree.configure(yscrollcommand=scrollbar.set)

    # Fills the list, filtered by the search box above it (sorted by clinician name).
    populate_clinicians_tree = add_search_bar(clinicians_tab, tree, get_all_clinicians, "clinicians")

    # Initial population
    populate_clinicians_tree()

    # Bind double-click
    tree.bind('<Double-1>', lambda event: edit_clinician_prescriber(tree))

    # Refresh button
    refresh_button = ttk.Button(clinicians_tab, text="Refresh", command=populate_clinicians_tree)
    refresh_button.pack(pady=5)

    return clinicians_tab, populate_clinicians_tree

def edit_clinician_prescriber(tree):
    selected_item = tree.selection()
    if not selected_item:
        return
    item = tree.item(selected_item)
    clinician_name, current_prescriber = item['values']
    new_prescriber = simpledialog.askstring("Edit Prescriber Number", f"Enter new Prescriber Number for {clinician_name}:", initialvalue=current_prescriber)
    if new_prescriber:
        what = f"update the Prescriber Number for clinician '{clinician_name}'"
        changed = write_to_database(
            clinician_db_path,
            "UPDATE clinician_contacts SET \"NAV Contact No\" = ? WHERE \"Docuware Clinician Name\" = ?",
            (new_prescriber, clinician_name), what)
        if changed is None:
            return  # error already shown
        if changed == 0:
            warn_nothing_changed(what, clinician_name)
            return
        # Update Treeview
        tree.item(selected_item, values=(clinician_name, new_prescriber))
    # (A leftover "return missing_tab, populate_tree" used to sit here. Those names don't exist
    # in this function, so every clinician edit ended in a hidden NameError.)


# The colours offered in the Theme box, and the ttkbootstrap theme each one actually uses.
# Users pick a plain colour name; the ttkbootstrap name is what gets applied and saved, so
# settings.txt keeps working and is readable by anyone who knows ttkbootstrap.
THEME_CHOICES = {
    'Grey': 'darkly',
    'White': 'simplex',
    'Black': 'cyborg',
}
# The other way round, for showing the saved theme in the box at startup.
THEME_DISPLAY_NAMES = {value: name for name, value in THEME_CHOICES.items()}
theme_list = list(THEME_CHOICES)

# Function to load the saved theme setting
def load_theme_setting():
    settings_file = config_path('settings.txt')
    if os.path.exists(settings_file):
        try:
            with open(settings_file, 'r') as f:
                theme = f.read().strip()
                # Anything not on the list - including lumen, solar and vapor, which used
                # to be offered - falls back to the default.
                if theme in THEME_CHOICES.values():
                    return theme
                else:
                    return 'simplex'  # Default theme if saved theme is invalid
        except:
            return 'simplex'  # Default theme in case of error
    else:
        return 'simplex'  # Default theme if settings file does not exist

# Function to save the selected theme setting
def save_theme_setting(theme):
    settings_file = config_write_path('settings.txt')
    with open(settings_file, 'w') as f:
        f.write(theme)

# Load the selected theme at startup
selected_theme = load_theme_setting()

# Function to write the API key in binary (encoded using Base64)
def write_api_key(api_key):
    api_key_file = config_write_path('api_key.txt')
    # Encode the API key as bytes, then convert it to Base64 for binary storage
    encoded_key = base64.b64encode(api_key.encode('utf-8'))
    with open(api_key_file, 'wb') as f:
        f.write(encoded_key)
    print(f"API key saved to {api_key_file}")

# Function to read and decode the API key from binary (Base64-decoded back to a string)
def read_api_key():
    api_key_file = config_path('api_key.txt')
    if os.path.exists(api_key_file):
        try:
            with open(api_key_file, 'rb') as f:
                # Read the encoded binary data and decode it back to a string
                encoded_key = f.read()
                api_key = base64.b64decode(encoded_key).decode('utf-8')
            if not api_key:
                raise ValueError("API key file is empty")
            return api_key
        except Exception as e:
            messagebox.showerror("Error", f"Error reading API key: {str(e)}")
            sys.exit()
    else:
        # Prompt the user to enter the API key if the file doesn't exist
        api_key = simpledialog.askstring("API Key Required", "Please enter your OpenAI API key:")
        if not api_key:
            messagebox.showerror("Error", "No API key entered. The application will exit.")
            sys.exit()
        # Write the new API key to the file
        write_api_key(api_key.strip())
        return api_key.strip()

# Load the API key from the file or prompt the user to enter it
openai_api_key = read_api_key()

# Set the OpenAI API key for OpenAI requests
openai.api_key = openai_api_key

# Check if the API key was properly loaded
if not openai.api_key:
    messagebox.showerror("Error", "OpenAI API key not found or invalid.")
    sys.exit()

# Check if there is results folder
def ensure_result_logs_folder_exists():
    result_logs_folder = os.path.join(os.getcwd(), 'result_logs')
    if not os.path.exists(result_logs_folder):
        os.makedirs(result_logs_folder)
        print(f"Created 'result_logs' folder at {result_logs_folder}")
    else:
        print(f"'result_logs' folder already exists at {result_logs_folder}")

ensure_result_logs_folder_exists()

# Load and set the custom window icon (top-left)
icon_path = os.path.join(os.getcwd(), 'images', 'halo_simple_logo.ico')

# Define the path for the logo file.
# Transparent version, 1200x300 - exactly the 4:1 the display resize below expects, so it
# is a clean half-size downscale with no distortion.
logo_file_path = os.path.join(os.getcwd(), 'images', 'MedfacLogoTransparrent.png')

# Function to load and resize the icon image
def load_icon_image(icon_path, size=(32, 32)):
    try:
        icon_img = Image.open(icon_path)
        icon_img = icon_img.resize(size, Image.LANCZOS)
        icon_photo = ImageTk.PhotoImage(icon_img)
        return icon_photo
    except Exception as e:
        messagebox.showerror("Error", f"Error loading icon: {str(e)}")
        return None

# Initialize TkinterDnD root window
root = TkinterDnD.Tk()


def show_unexpected_error(exc_type, exc_value, exc_traceback):
    """Safety net for any error inside a button, tab or other window event.

    tkinter's default prints these to the terminal and carries on - but the deployed app is
    built --windowed and has no terminal, so on the VM they vanished and the click just seemed
    to do nothing. Now they still print here, and also pop up with the error.
    """
    import traceback
    traceback.print_exception(exc_type, exc_value, exc_traceback)
    try:
        messagebox.showerror("Something went wrong",
                             f"{exc_type.__name__}: {exc_value}\n\n"
                             f"Please report this, and what you were doing when it appeared.")
    except Exception:
        pass


root.report_callback_exception = show_unexpected_error

# Apply ttkbootstrap style to the root window
style = ttk.Style('simplex')  # Replaced on the next line by the saved theme
style.theme_use(selected_theme)

root.title("Medfac Code Automation - PDF Processing")

# Force Tkinter to calculate window size and layout before setting position
root.update_idletasks()

# Get the scaling factor
scaling_factor = root.tk.call('tk', 'scaling')
print(f"Scaling factor: {scaling_factor}")

# Window size. The wanted size is scaled from a base, but it is then capped so it can
# never be bigger than the screen it opens on - the old code asked for 800x700 * scaling
# unconditionally, which is taller than a 1366x768 laptop and a small box on a 4K monitor.
# Widened from 600 when the Requested Delivery box made a fourth column in the info frame.
base_width = 800
base_height = 700
wanted_width = int(base_width * scaling_factor)
wanted_height = int(base_height * scaling_factor)

def get_work_area():
    """The usable part of the screen - i.e. the desktop MINUS the taskbar.

    winfo_screenheight() reports the whole display, so centring on it pushes the bottom of
    the window behind the taskbar. Windows exposes the real figure through
    SystemParametersInfo(SPI_GETWORKAREA), which also copes with the taskbar being docked
    to the side or top. Falls back to the full screen anywhere that call is unavailable.

    Returns (left, top, width, height).
    """
    try:
        import ctypes
        from ctypes import wintypes
        rect = wintypes.RECT()
        SPI_GETWORKAREA = 0x0030
        if ctypes.windll.user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0):
            return (rect.left, rect.top,
                    rect.right - rect.left, rect.bottom - rect.top)
    except Exception as e:
        print(f"Could not read the screen work area, using the full screen: {e}")
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()


work_x, work_y, work_width, work_height = get_work_area()

# geometry() sizes the CONTENT of the window; the title bar and borders sit outside it and
# still take room on screen. Allow for them so the bottom edge stays clear of the taskbar.
frame_allowance = int(40 * scaling_factor)

adjusted_width = min(wanted_width, work_width)
adjusted_height = min(wanted_height, work_height - frame_allowance)

# Below this the buttons at the bottom start to get cut off. Kept under the smallest
# screen we expect (1024x768) so the window is still movable on one.
root.minsize(min(700, adjusted_width), min(560, adjusted_height))

# Centre inside the work area rather than the whole screen, so a docked taskbar cannot
# clip the bottom. Vertically it sits slightly above centre, which looks more natural.
pos_x = work_x + max((work_width - adjusted_width) // 2, 0)
pos_y = work_y + max((work_height - frame_allowance - adjusted_height) // 3, 0)
root.geometry(f"{adjusted_width}x{adjusted_height}+{pos_x}+{pos_y}")
print(f"Screen {root.winfo_screenwidth()}x{root.winfo_screenheight()}, "
      f"usable {work_width}x{work_height} at +{work_x}+{work_y} "
      f"-> window {adjusted_width}x{adjusted_height} at +{pos_x}+{pos_y}")

# Load and set the custom window icon (top-left)
icon_image = load_icon_image(icon_path, size=(32, 32))
if icon_image:
    root.iconphoto(False, icon_image)
    root.icon_image = icon_image  # Keep a reference to prevent garbage collection

def apply_bg_recursively(widget, bg_color):
    """Apply the given bg_color to this widget and all children recursively."""
    try:
        widget.config(bg=bg_color)
    except tk.TclError:
        # Some widgets don’t support a 'bg' config
        pass
    for child in widget.winfo_children():
        apply_bg_recursively(child, bg_color)

def change_theme(event):
    # The box shows a colour name; translate it back to the ttkbootstrap theme.
    selected_theme = THEME_CHOICES.get(theme_var.get(), 'simplex')
    style.theme_use(selected_theme)
    save_theme_setting(selected_theme)
    # ttkbootstrap draws a coloured ring around whatever holds keyboard focus, so after
    # picking a theme the box keeps a highlight until something else is clicked. Hand
    # focus back to the window so it clears straight away.
    root.focus_set()

    # Reconfigure the analysis frame's background
    style.configure("Analysis.TFrame", background=style.colors.bg)

    # theme_use() rebuilds every ttk style from scratch, which throws away the fonts and
    # the result colours set below - so put them back after every switch.
    refresh_theme_visuals()


# ---------------------------------------------------------------------------------------
# Visual design - fonts, colours and the pieces that have to follow the theme
# ---------------------------------------------------------------------------------------
import tkinter.font as tkfont

# Segoe UI is the Windows system typeface and ships with every Windows since Vista, so it is
# always present on the office PCs and the VM. Deliberately NOT "Segoe UI Variable", which is
# Windows 11 only.
UI_FONT = 'Segoe UI'
UI_FONT_SEMIBOLD = 'Segoe UI Semibold'

FONT_BODY = (UI_FONT, 10)
FONT_SMALL = (UI_FONT, 9)
FONT_CAPTION = (UI_FONT_SEMIBOLD, 9)          # the small headings above the info boxes
FONT_RESULTS = (UI_FONT, 11)
FONT_RESULTS_BOLD = (UI_FONT_SEMIBOLD, 11)
FONT_PAGE_TITLE = (UI_FONT_SEMIBOLD, 15)      # "Clinics Database" etc. on the other tabs
FONT_PAGE_INTRO = (UI_FONT, 10)               # the one-line explanation under those titles
FONT_TABLE = (UI_FONT, 10)
FONT_TABLE_HEADING = (UI_FONT_SEMIBOLD, 10)
FONT_LOADING = (UI_FONT_SEMIBOLD, 11)

# Still used by "Select Form Type:".
label_font = FONT_BODY

# The results box writes green/red/blue messages. These are picked by hand rather than taken
# from the theme, because the themes' own "danger" and "info" colours are purple on some of
# them (White's danger is #9a479e, Black's info is #9933cc) - an error must stay red. Each pair
# is readable on its own background: the light set on White, the dark set on Grey and Black.
RESULT_COLOURS = {
    'light': {'success': '#2e7d32', 'error': '#c62828', 'info': '#1565c0'},
    'dark': {'success': '#66bb6a', 'error': '#ef5350', 'info': '#64b5f6'},
}

# The logo's lettering is dark navy, which almost vanishes on the Grey and Black themes. Dark
# themes get a copy in this light ink instead - same shape and edges, only the colour changes.
LOGO_LIGHT_INK = (236, 239, 243)
# Width at 100% Windows scaling. It is scaled up with the display, so the logo keeps the same
# size next to the text on every screen instead of shrinking on high-DPI ones.
LOGO_WIDTH_AT_100_PERCENT = 340
TK_SCALING_AT_100_PERCENT = 96 / 72

logo_label = None


def is_dark_theme():
    return style.theme.type == 'dark'


def table_row_height():
    """Row height that fits the table font at this display's scaling, rather than a fixed
    pixel count that clips text on high-DPI screens."""
    return tkfont.Font(font=FONT_TABLE).metrics('linespace') + 8


def apply_ui_fonts():
    """Put the app's typeface on every ttk widget in every tab. Needs re-running after each
    theme change - theme_use() wipes it (checked: the font reads back empty straight after)."""
    style.configure('.', font=FONT_BODY)
    # A little more room inside buttons and tabs, so they read as controls rather than boxes
    # hugging their text.
    style.configure('TButton', font=FONT_BODY, padding=(14, 6))
    style.configure('TNotebook.Tab', font=FONT_BODY, padding=(14, 6))
    style.configure('Custom.Treeview', font=FONT_TABLE, rowheight=table_row_height())
    style.configure('Custom.Treeview.Heading', font=FONT_TABLE_HEADING)
    # The plain style too. Only Missing Contacts uses Custom.Treeview - Clinics, Clinicians,
    # Required By Data and Holiday use the default, whose rows are sized for a smaller font and
    # cut the bottoms off letters like g, p and y ("Kingston" showed as "Kinqston").
    style.configure('Treeview', font=FONT_TABLE, rowheight=table_row_height())
    style.configure('Treeview.Heading', font=FONT_TABLE_HEADING)


def configure_result_tags(text_widget=None):
    """Fonts and colours for the message styles in the results box, for the current theme."""
    widget = text_widget if text_widget is not None else result_text
    colours = RESULT_COLOURS['dark' if is_dark_theme() else 'light']
    # Centred like the codes above them - left-aligned status lines under centred results looked
    # jumbled. justify only affects how a line is drawn, never the text copied out of the box.
    widget.tag_configure('success', foreground=colours['success'], font=FONT_RESULTS_BOLD,
                         justify='center')
    widget.tag_configure('error', foreground=colours['error'], font=FONT_RESULTS_BOLD,
                         justify='center')
    widget.tag_configure('info', foreground=colours['info'], font=FONT_RESULTS_BOLD,
                         justify='center')
    widget.tag_configure('bold', font=FONT_RESULTS_BOLD)
    widget.tag_configure('warning', justify='center', foreground=colours['error'],
                         font=FONT_RESULTS_BOLD)


def build_logo_images():
    """Return the logo as (dark lettering, light lettering) images at the display's scale."""
    source = Image.open(logo_file_path).convert('RGBA')
    width = int(LOGO_WIDTH_AT_100_PERCENT * scaling_factor / TK_SCALING_AT_100_PERCENT)
    height = round(source.height * width / source.width)
    dark_lettering = source.resize((width, height), Image.LANCZOS)
    light_lettering = Image.new('RGBA', dark_lettering.size, LOGO_LIGHT_INK + (255,))
    light_lettering.putalpha(dark_lettering.getchannel('A'))
    return ImageTk.PhotoImage(dark_lettering), ImageTk.PhotoImage(light_lettering)


def update_logo_for_theme():
    if logo_label is not None:
        logo_label.configure(image=root.logo_light if is_dark_theme() else root.logo_dark)


def apply_title_bar_theme():
    """Make the Windows title bar dark on the Grey and Black themes, light on White.

    Otherwise a dark app sits under a bright white title bar. Uses the DWM attribute Windows
    10 (build 18985+) and 11 provide; on anything older this quietly does nothing.
    """
    try:
        import ctypes
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        value = ctypes.c_int(1 if is_dark_theme() else 0)
        # 20 is DWMWA_USE_IMMERSIVE_DARK_MODE; earlier Windows 10 builds used 19.
        for attribute in (20, 19):
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value)) == 0:
                break
        # Ask Windows to redraw the frame now, not on the next resize.
        SWP_NOSIZE, SWP_NOMOVE, SWP_NOZORDER, SWP_FRAMECHANGED = 0x1, 0x2, 0x4, 0x20
        ctypes.windll.user32.SetWindowPos(
            hwnd, 0, 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_FRAMECHANGED)
    except Exception as e:
        print(f"Could not match the title bar to the theme (not fatal): {e}")


def refresh_theme_visuals():
    apply_ui_fonts()
    configure_result_tags()
    update_logo_for_theme()
    apply_title_bar_theme()


# Classic tk widgets (the results box, the theme dropdown's list) read fonts from the option
# database rather than from ttk styles.
root.option_add('*Font', FONT_BODY)
apply_ui_fonts()

# ---------------------------------------------------------------------
# Create a Notebook so we can have 2 tabs: Main PDF Processing + Search
# ---------------------------------------------------------------------
notebook = ttk.Notebook(root)
notebook.pack(expand=True, fill='both')

# ---------------------------
# MAIN PDF PROCESSING TAB
# ---------------------------
main_tab = ttk.Frame(notebook)
notebook.add(main_tab, text="Main PDF Processing")

# Load the logo image - both colourways up front, then show the one that suits the theme.
try:
    root.logo_dark, root.logo_light = build_logo_images()  # kept on root so they are not GC'd
    logo_label = ttk.Label(main_tab, image=root.logo_dark)
    logo_label.pack(pady=(14, 6))
    update_logo_for_theme()
except Exception as e:
    messagebox.showerror("Error", f"Error loading logo: {str(e)}")


# Info frame in main_tab. It spans the full width, lined up with the results box below, and
# the five boxes share that width equally as the window is resized.
info_frame = ttk.Frame(main_tab)
info_frame.pack(fill='x', padx=5, pady=(6, 0))

# Create labels and entries for AutoDocRef, Clinic, Date/Time
auto_doc_ref_label = ttk.Label(info_frame, text='AutoDocRef', font=FONT_CAPTION)
auto_doc_ref_entry = ttk.Entry(info_frame, width=30)
clinic_label = ttk.Label(info_frame, text='Clinic', font=FONT_CAPTION)
clinic_entry = ttk.Entry(info_frame, width=30)
datetime_label = ttk.Label(info_frame, text='Date and Time', font=FONT_CAPTION)
datetime_entry = ttk.Entry(info_frame, width=30)
# Filled in later than the other three: the delivery date is not known until after the
# codes are displayed, so set_delivery_date_display writes it when it has been worked out.
delivery_date_label = ttk.Label(info_frame, text='Requested Delivery', font=FONT_CAPTION)
delivery_date_entry = ttk.Entry(info_frame, width=30)
# Filled in last, once the NAV upload has finished (set_sales_order_display).
sales_order_label = ttk.Label(info_frame, text='Sales Order', font=FONT_CAPTION)
sales_order_entry = ttk.Entry(info_frame, width=30)

for column, (caption, box) in enumerate((
        (auto_doc_ref_label, auto_doc_ref_entry),
        (clinic_label, clinic_entry),
        (datetime_label, datetime_entry),
        (delivery_date_label, delivery_date_entry),
        (sales_order_label, sales_order_entry))):
    info_frame.grid_columnconfigure(column, weight=1, uniform='info_boxes')
    caption.grid(row=0, column=column, sticky='w', padx=5, pady=(0, 3))
    box.grid(row=1, column=column, sticky='ew', padx=5)

# Bottom-anchored rows are packed FIRST so they claim their space before the results box
# does. Pack hands out space in call order, so anything packed after a greedy widget is
# what gets squeezed - which is why the Upload PDF and Exit buttons used to vanish off the
# bottom on a short screen. The theme bar goes down first, then the buttons above it, and
# the results box then takes whatever is left.
bottom_frame = ttk.Frame(main_tab)
bottom_frame.pack(side='bottom', fill='x', padx=10, pady=10)

controls_frame = ttk.Frame(main_tab)
controls_frame.pack(side='bottom', fill='x')

# Select Form Type sits above the buttons and must never be squeezed out - picking the
# wrong reader is worse than a cramped window. Created and packed here with the other
# bottom-anchored rows; its label and radio buttons are added further down.
model_frame = ttk.Frame(main_tab)
model_frame.pack(side='bottom', pady=10)

# Create a frame to hold the result text widget
result_frame = ttk.Frame(main_tab)
# expand/fill so the results box grows and shrinks with the window instead of forcing a
# fixed height. Packed after the bottom rows above, so it only ever takes what is spare.
result_frame.pack(pady=(12, 4), padx=10, fill='both', expand=True)

# Create a text widget inside result_frame. padx/pady give the text a margin inside the box
# so it no longer runs into the border, and spacing1/3 add a little air between lines. Colours
# are left alone on purpose: ttkbootstrap sets them, and they must keep following the theme.
result_text = tk.Text(result_frame, wrap='word', height=24, width=80,
                      font=FONT_RESULTS, padx=14, pady=10, spacing1=2, spacing3=2)
result_text.grid(row=0, column=0, sticky='nsew')

# Let the text widget absorb the frame's space rather than sitting at its natural size.
result_frame.grid_rowconfigure(0, weight=1)
result_frame.grid_columnconfigure(0, weight=1)

# Vertical scrollbar for result_text
result_scrollbar = ttk.Scrollbar(result_frame, orient='vertical', command=result_text.yview)
result_scrollbar.grid(row=0, column=1, sticky='ns')
result_text['yscrollcommand'] = result_scrollbar.set
result_text.config(state='disabled')  # Make it read-only

# Make the result_text a drop target
result_text.drop_target_register(DND_FILES)

# The drop event
def handle_drop(event):
    files = root.tk.splitlist(event.data)
    pdf_files = [f for f in files if f.lower().endswith('.pdf')]
    # One at a time. Dragging several files in one go used to start them all at once, sharing
    # the results panel, the loading popup and the reader choice, so they could mix each other
    # up. (A second drop while one is processing is already blocked - the window is disabled.)
    if len(pdf_files) > 1:
        messagebox.showinfo("One PDF at a time",
                            f"{len(pdf_files)} PDFs were dropped at once. Nothing has been "
                            f"processed - please drop them one at a time.")
        return
    if pdf_files:
        for pdf_file in pdf_files:
            pdf_handler.upload_pdf_button.config(state='disabled')
            try:
                show_loading_popup()
                threading.Thread(target=pdf_handler.process_pdf_entry, args=(pdf_file,)).start()
            except Exception as e:
                messagebox.showerror("Error", f"The form couldn't be started, so nothing was sent to NAV. Try again.\n\nDetails: {e}")
                pdf_handler.upload_pdf_button.config(state='normal')
                close_loading_popup()
    else:
        messagebox.showinfo("No PDF Files", "Please drop PDF files only.")

result_text.dnd_bind('<<Drop>>', handle_drop)

# Model IDs (using the centralized dictionary)
model_id_var = tk.StringVar(value=MODEL_IDS['Insoles'])  # Default to Insoles

# model_frame itself is created and packed further up, with the other bottom-anchored rows.
model_label = ttk.Label(model_frame, text='Select Form Type', font=FONT_CAPTION)
model_label.pack(side='left', padx=(0, 14))

# The gap goes AFTER each option, so an option's name no longer runs straight into the next
# option's circle - with 2px each side they read as one crowded line.
for model_name, model_id_value in MODEL_IDS.items():
    radio_button = ttk.Radiobutton(
        model_frame,
        text=model_name,
        variable=model_id_var,
        value=model_id_value
    )
    radio_button.pack(side='left', padx=(0, 14))

# The loading popup and associated functions
# Cancellation of in-flight order processing. The X button on the loading popup requests a
# cancel; the worker thread checks for it at safe points (between Azure retries, before the
# AI call, before NAV upload). Once the NAV upload starts, cancelling is locked out.
processing_cancel_event = threading.Event()
nav_upload_locked = threading.Event()

# The requested delivery date worked out for the order on screen, so the "Copy Delivery
# Date" button can offer it. It is not printed in the results panel (unlike the sales order
# number, which that button scrapes out of the text), so it is kept here instead. Cleared
# by clear_results_display when a new PDF starts, so a failed order can never leave the
# previous form's date behind to be copied by mistake.
last_requested_delivery_date = None

# The sales order number for the order on screen ("GB-SOA15194", "GB-SOA15194 (already in NAV)"),
# SALES_ORDER_NOT_MADE when the order didn't reach NAV, or None while it is still being worked on.
# Shown in the Sales Order box and put at the top of Copy to Clipboard.
SALES_ORDER_NOT_MADE = "NOT MADE - not sent to NAV"
SALES_ORDER_UNKNOWN = "UNKNOWN - search NAV before re-running"
last_sales_order_status = None

def request_cancel_processing():
    """Called when the user clicks X on the loading popup."""
    global base_message
    if nav_upload_locked.is_set():
        return  # Uploading to Navision - too late to cancel, keep the popup locked
    if not processing_cancel_event.is_set():
        processing_cancel_event.set()
        base_message = "Cancelling order"  # picked up by animate_dots

def show_loading_popup():
    global loading_popup, loading_label, dot_index, base_message
    # Reset cancellation state for this new run
    processing_cancel_event.clear()
    nav_upload_locked.clear()
    loading_popup = Toplevel(root)
    loading_popup.title("Loading...")
    icon_image_loading = load_icon_image(icon_path, size=(32, 32))
    if icon_image_loading:
        loading_popup.iconphoto(False, icon_image_loading)
        loading_popup.icon_image = icon_image_loading

    loading_popup.resizable(False, False)
    loading_popup.protocol("WM_DELETE_WINDOW", request_cancel_processing)

    root.update_idletasks()
    x = root.winfo_x() + (root.winfo_width() // 2) - (300 // 2)
    y = root.winfo_y() + (root.winfo_height() // 2) - (100 // 2)
    loading_popup.geometry(f"300x100+{x}+{y}")

    loading_popup.transient(root)
    loading_popup.grab_set()

    base_message = "Please wait, reading the file"
    loading_label = ttk.Label(loading_popup, text=f"{base_message}\n", font=FONT_LOADING)
    loading_label.pack(expand=True, pady=20)

    dot_index = 0
    animate_dots()
    root.attributes('-disabled', True)

def animate_dots():
    global dot_index, base_message
    dots = ['.', '..', '...', '']
    loading_label.config(text=f"{base_message}\n{dots[dot_index]}")
    dot_index = (dot_index + 1) % len(dots)
    loading_popup.after(500, animate_dots)

def close_loading_popup():
    try:
        loading_popup.destroy()
    except Exception:
        pass  # Already destroyed (e.g. closed once by the cancel path and again by a finally block)
    root.attributes('-disabled', False)
    root.focus_force()

def clear_results_display():
    """Blank the results panel as soon as a new PDF starts processing.

    display_results only clears the panel when results arrive, so an order that fails
    before that point (bad AutoDocRef, clinic not found, NAV unreachable...) used to
    leave the PREVIOUS order's codes on screen - easy to mistake for the new one.
    """
    global last_requested_delivery_date, last_sales_order_status
    last_requested_delivery_date = None
    last_sales_order_status = None
    # Through set_info_entry, so the full text it remembers for re-fitting is cleared too -
    # otherwise resizing the window would bring back the previous order's values.
    for entry in (auto_doc_ref_entry, datetime_entry, clinic_entry, delivery_date_entry,
                  sales_order_entry):
        set_info_entry(entry, '')
    result_text.config(state=tk.NORMAL)
    result_text.delete('1.0', tk.END)
    result_text.config(state=tk.DISABLED)


# The full, untrimmed value of each info box, so a box can be re-fitted when the window is
# resized: widening the window then shows more of a long clinic name instead of keeping the
# '...' it was cut to when the window was smaller.
_info_entry_full_text = {}


def _fit_text_to_entry(entry, text):
    """Cut text with '...' so it fits the box as drawn, measured in real pixels.

    The boxes stretch with the window, so a fixed character count no longer matches their
    size. Before the window has been drawn a box has no width yet, so fall back to its
    character width then.
    """
    available = entry.winfo_width()
    if available <= 1:
        width = int(entry.cget('width'))
        return text if len(text) <= width else text[:max(width - 3, 1)] + '...'
    font = tkfont.Font(font=style.lookup('TEntry', 'font') or FONT_BODY)
    # Leave room for the box's border and the padding ttkbootstrap puts inside it.
    available -= 2 * int(font.measure('0')) + 8
    if font.measure(text) <= available:
        return text
    ellipsis = '...'
    while text and font.measure(text + ellipsis) > available:
        text = text[:-1]
    return text.rstrip() + ellipsis


def _draw_info_entry(entry):
    text = _fit_text_to_entry(entry, _info_entry_full_text.get(entry, ''))
    entry.config(state=tk.NORMAL)
    entry.delete(0, tk.END)
    entry.insert(0, text)
    entry.icursor(0)
    entry.xview_moveto(0)
    entry.config(state='readonly')


def set_info_entry(entry, text):
    """Show text in one of the read-only info boxes, from the start, cut off with '...'.

    Without this, Entry.insert leaves the cursor at the end of the text, so a value too
    long for the box scrolls to show its TAIL - a long clinic name would appear to start
    mid-word. The text is trimmed to the box's width so the ellipsis is always visible.

    Nothing reads these boxes back (the copy buttons work from the results panel and from
    last_requested_delivery_date), so shortening what is displayed loses nothing.
    """
    _info_entry_full_text[entry] = '' if text is None else str(text)
    _draw_info_entry(entry)


def _refit_info_entries(event=None):
    for entry in _info_entry_full_text:
        _draw_info_entry(entry)


# after_idle, because when the frame reports its new size the boxes inside it have not been
# resized yet - measuring straight away would fit the text to the old width.
info_frame.bind('<Configure>', lambda event: root.after_idle(_refit_info_entries))

def set_delivery_date_display(date_str):
    """Write the requested delivery date into its box once it has been worked out.

    Separate from display_results because that runs earlier, before the date exists.
    Always call it on the main thread (root.after) - the worker thread must not touch
    tkinter widgets directly.
    """
    set_info_entry(delivery_date_entry, format_date_display(date_str) if date_str else '')

def set_sales_order_display(status):
    """Show the order's sales order number, or that none was made, once the upload is over.
    Main thread only (root.after). This is the last step of every order, so with Auto-copy on
    this is where the codes are copied: by now the number and every kick reason are on screen."""
    global last_sales_order_status
    last_sales_order_status = status
    set_info_entry(sales_order_entry, status)
    if auto_copy_var.get():
        copy_final_codes()

def display_results(formatted_datetime, AutoDocRef, clinic, price_codes, messages=None):
    set_info_entry(auto_doc_ref_entry, AutoDocRef)
    set_info_entry(datetime_entry, formatted_datetime)
    set_info_entry(clinic_entry, clinic if clinic else "N/A")

    result_text.config(state=tk.NORMAL)
    result_text.delete('1.0', tk.END)

    result_text.tag_configure('center', justify='center')
    configure_result_tags()  # 'bold' and 'warning', in the current theme's colours

    lines = price_codes.split('\n')
    for line in lines:
        stripped_line = line.strip()
        if stripped_line.startswith('**') and stripped_line.endswith('**'):
            content = stripped_line.strip('*')
            result_text.insert(tk.END, content + '\n', ('center', 'bold'))
        elif stripped_line.startswith('*') and stripped_line.endswith('*'):
            content = stripped_line.strip('*')
            result_text.insert(tk.END, content + '\n', ('center', 'bold'))
        else:
            result_text.insert(tk.END, line + '\n', 'center')

    if messages:
        result_text.insert(tk.END, "\n\n")
        result_text.insert(tk.END, messages, 'warning')

    # The warnings for this order go below Final Codes, so Copy to Clipboard takes them with the
    # codes and the code checker can see WHY the order was kicked. Marked so the block can be
    # redrawn in place if another kick arrives after the codes are on screen.
    result_text.mark_set('warnings_start', 'end-1c')
    result_text.mark_gravity('warnings_start', 'left')
    result_text.mark_set('warnings_end', 'end-1c')
    result_text.mark_gravity('warnings_end', 'left')
    pdf_handler.results_shown = True
    render_warning_block()

    result_text.see(tk.END)
    result_text.config(state=tk.DISABLED)

    # Copied early too, in case the order stops before set_sales_order_display - which copies
    # again, with the sales order number and any later kicks.
    if auto_copy_var.get():
        copy_final_codes()

def warning_block_text():
    """The kick reasons as one short numbered list, then any other warnings. Empty if none."""
    lines = []
    if pdf_handler.kick_reasons:
        lines.append("Kicked to Code Checker:")
        lines += [f"{number}. {reason}" for number, reason in enumerate(pdf_handler.kick_reasons, 1)]
    lines += pdf_handler.order_warnings
    return "\n" + "\n".join(lines) + "\n" if lines else ""


def render_warning_block():
    """Draw (or redraw) the warning block between the marks display_results set."""
    if 'warnings_start' not in result_text.mark_names():
        return
    previous_state = result_text.cget('state')
    result_text.config(state=tk.NORMAL)
    result_text.delete('warnings_start', 'warnings_end')
    block = warning_block_text()
    result_text.insert('warnings_start', block, 'warning')
    # Both marks have left gravity, so the end mark stayed put during the insert - move it to
    # the end of the new block. Later lines (e.g. the NAV upload result) still go after it.
    result_text.mark_set('warnings_end', f"warnings_start + {len(block)} chars")
    result_text.config(state=previous_state)


def copy_final_codes():
    """
    Copies all text from the last occurrence of 'Final Codes'
    (case-sensitive) through the end of the result_text widget,
    and flashes the button instead of showing a popup.
    """
    full_text = result_text.get("1.0", tk.END)
    last_index = full_text.rfind("Final Codes")
    if last_index != -1:
        final_codes_text = full_text[last_index:].rstrip()
    elif pdf_handler.kick_reasons:
        # No codes came back (e.g. the AI step failed), but the order was kicked - still copy
        # the reasons, so they can be stamped on the paperwork.
        final_codes_text = "Final Codes:\nNone\n" + warning_block_text().rstrip()
    elif last_sales_order_status:
        final_codes_text = ""
    else:
        return
    # The "Kicked to Code Checker:" list is already in the copied text when there are reasons;
    # only add the plain line if, somehow, the order was kicked without one.
    if pdf_handler.kicked_to_code_checker and not pdf_handler.kick_reasons:
        final_codes_text += "\nKicked to Code Checker"
    if last_sales_order_status:
        final_codes_text = (f"Sales Order: {last_sales_order_status}\n\n{final_codes_text}").rstrip()
    root.clipboard_clear()
    root.clipboard_append(final_codes_text)
    original_style = copy_codes_button.cget("style")
    style.configure("Flash.TButton", background=style.colors.fg, foreground=style.colors.bg)
    copy_codes_button.configure(style="Flash.TButton")
    def revert_style():
        copy_codes_button.configure(style=original_style)
    root.after(300, revert_style)

def copy_sales_order_number():
    full_text = result_text.get("1.0", tk.END)
    lines = full_text.split('\n')
    for line in lines:
        if "Created Sales Order: " in line:
            match = re.search(r'GB-SOA\d+', line)
            if match:
                order_number = match.group(0)
                root.clipboard_clear()
                root.clipboard_append(order_number)
                messagebox.showinfo("Copied", f"Sales Order Number {order_number} copied to clipboard.")
                return
    messagebox.showinfo("No SO Number", "No sales order number found in the results.")

def copy_requested_delivery_date():
    """Copy the requested delivery date worked out for the order on screen.

    Taken from last_requested_delivery_date rather than scraped out of the results panel,
    because the date is sent to NAV but never printed on screen.
    """
    if not last_requested_delivery_date:
        messagebox.showinfo("No Delivery Date",
                            "No requested delivery date found. Process a form first.")
        return
    display_date = format_date_display(last_requested_delivery_date)
    root.clipboard_clear()
    root.clipboard_append(display_date)
    messagebox.showinfo("Copied", f"Requested Delivery Date {display_date} copied to clipboard.")

# Instantiate PdfButtonHandler
pdf_handler = PdfButtonHandler(
    root=root,
    result_text=result_text,
    auto_doc_ref_entry=auto_doc_ref_entry,
    datetime_entry=datetime_entry,
    clinic_entry=clinic_entry,
    show_loading_popup=show_loading_popup,
    close_loading_popup=close_loading_popup,
    display_results=display_results,
    model_id_var=model_id_var
)
auto_watch_var = tk.BooleanVar(value=False)
# Auto-copy on/off: on (the default) puts the codes, kicks and sales order number on the
# clipboard as soon as an order finishes, ready to paste onto the form. It used to happen only
# with auto-detect on; now it is its own switch.
auto_copy_var = tk.BooleanVar(value=True)

# Manufacturing on/off. On (the default): an insole order that reaches NAV is also posted to the
# SharePoint production list. Off: NAV only. The upload runs on a worker thread, which must not
# touch tk variables, so the tick box keeps this plain flag up to date for it to read.
manufacturing_var = tk.BooleanVar(value=True)
manufacturing_enabled = True


def on_manufacturing_toggled():
    global manufacturing_enabled
    manufacturing_enabled = bool(manufacturing_var.get())

# We'll track which files we've seen so we don't re-process them
known_downloads = set()
# The Downloads folder being watched, once one has been found and checked. None while off.
watched_downloads_folder = None

# Where Downloads is redirected to on the deployed VM, named after the user's firstname.lastname.
REDIRECTED_DOWNLOADS = "\\\\halo-dc\\folderredirects$\\{}\\Downloads"


def windows_downloads_folder():
    """The current user's Downloads folder, as Windows itself reports it (the same answer File
    Explorer uses). Follows folder redirection, so on the VM this should be the halo-dc share and
    on a local PC it is C:\\Users\\<name>\\Downloads. None if Windows can't say."""
    try:
        import ctypes
        import uuid
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                        ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]

        folder_id = uuid.UUID('{374DE290-123F-4565-9164-39C4925E467B}')  # FOLDERID_Downloads
        guid = GUID(folder_id.fields[0], folder_id.fields[1], folder_id.fields[2],
                    (ctypes.c_ubyte * 8)(*folder_id.bytes[8:]))
        path = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(path)) != 0:
            return None
        try:
            return path.value
        finally:
            ctypes.windll.ole32.CoTaskMemFree(path)
    except Exception as e:
        print(f"Could not ask Windows for the Downloads folder: {e}")
        return None


def find_downloads_folder():
    """Work out which Downloads folder to watch without asking, where possible.

    1. The folder Windows reports (works here and, if Downloads is redirected, on the VM).
    2. The VM's halo-dc share under the Windows login name, in case that is firstname.lastname.
    3. Only if neither exists: ask for firstname.lastname, as it used to every time.
    Returns the folder, or None if none was found or the question was cancelled.
    """
    candidates = [windows_downloads_folder(),
                  REDIRECTED_DOWNLOADS.format(os.environ.get('USERNAME', ''))]
    for folder in candidates:
        if folder and os.path.isdir(folder):
            return folder
    username = simpledialog.askstring(
        "Username Required",
        "Your Downloads folder could not be found automatically.\n"
        "Please enter your firstname.lastname:")
    if not username or not username.strip():
        return None  # Cancelled - just switch back off, no need to say so
    folder = REDIRECTED_DOWNLOADS.format(username.strip())
    if not os.path.isdir(folder):
        messagebox.showwarning("Warning", f"Downloads folder not found at {folder}")
        return None
    return folder


def on_auto_watch_toggled():
    """Switching auto-detect on: find the Downloads folder and mark the PDFs already in it as
    seen, so only new ones are processed."""
    global watched_downloads_folder
    # Forget the old folder straight away, and only store the new one once it has been checked.
    # The watcher keeps ticking while any prompt is open, and with the switch already on it used
    # to check the OLD folder - so after one failure, every attempt to switch back on failed again.
    watched_downloads_folder = None
    if not auto_watch_var.get():
        return
    folder = find_downloads_folder()
    if folder is None:
        auto_watch_var.set(False)
        return
    try:
        known_downloads.update(f for f in os.listdir(folder) if f.lower().endswith('.pdf'))
    except OSError as e:
        messagebox.showwarning("Warning", f"Could not read the Downloads folder at {folder}:\n{e}")
        auto_watch_var.set(False)
        return
    watched_downloads_folder = folder  # Checked - the watcher can start now
    print(f"Auto-detect ON, watching: {folder}")


def stop_auto_watch(reason):
    """Switch auto-detect OFF and say why, so the switch never shows 'on' while nothing is
    being watched. It used to stop silently and leave the box ticked."""
    global watched_downloads_folder
    auto_watch_var.set(False)
    watched_downloads_folder = None
    print(f"Auto-detect switched OFF: {reason}")
    messagebox.showwarning("Auto-detect switched off", reason)


def watch_downloads_folder():
    """Checks the Downloads folder once a second. Always reschedules itself (the finally), so
    one bad check can never stop it for good."""
    try:
        if auto_watch_var.get() and watched_downloads_folder is not None:
            downloads_folder = watched_downloads_folder
            print(f"Checking folder: {downloads_folder}")
            if not os.path.isdir(downloads_folder):
                stop_auto_watch(f"The Downloads folder can't be reached:\n{downloads_folder}\n\n"
                                f"Switch auto-detect back on once the network is back.")
                return
            # Wait while a form is still being processed - starting another one now would run
            # two at once. The new PDF is not marked as seen, so the next check picks it up.
            if str(pdf_handler.upload_pdf_button.cget('state')) == 'disabled':
                return
            try:
                pdf_files = [f for f in os.listdir(downloads_folder) if f.lower().endswith('.pdf')]
                print(f"Found {len(pdf_files)} PDF files")
                if pdf_files:
                    pdf_files.sort(key=lambda f: os.path.getmtime(os.path.join(downloads_folder, f)))
            except OSError as e:
                # Usually a file deleted or renamed between listing and reading it, or a brief
                # network blip. Skip this check - the next one a second later will be fine.
                print(f"Auto-detect: skipped one check ({e})")
                return
            if pdf_files:
                newest_pdf = pdf_files[-1]
                pdf_path = os.path.join(downloads_folder, newest_pdf)
                if newest_pdf not in known_downloads:
                    print(f"Processing new PDF: {pdf_path}")
                    known_downloads.add(newest_pdf)
                    pdf_handler.show_loading_popup()
                    pdf_handler.upload_pdf_button.config(state='disabled')
                    threading.Thread(target=pdf_handler.process_pdf_entry, args=(pdf_path,)).start()
    except Exception as e:
        print(f"Auto-detect: unexpected error, skipped one check ({e})")
    finally:
        root.after(1000, watch_downloads_folder)

# The action buttons, in one row inside controls_frame (packed side='bottom' further up, so
# they keep their space on a short screen). They used to be a tall stack of five buttons, each
# a different width - now they share one width and sit side by side, in the same left-to-right
# order as the old top-to-bottom stack so nothing moves in people's heads.
button_row = ttk.Frame(controls_frame)
button_row.pack(pady=(2, 10))

copy_codes_button = ttk.Button(button_row, text="Copy to Clipboard", command=copy_final_codes)
copy_so_button = ttk.Button(button_row, text="Copy SO Number", command=copy_sales_order_number)
copy_delivery_date_button = ttk.Button(button_row, text="Copy Delivery Date", command=copy_requested_delivery_date)
upload_pdf_button = ttk.Button(button_row, text="Upload PDF", command=pdf_handler.upload_pdf_file)

pdf_handler.set_upload_pdf_button(upload_pdf_button)

# Exit is muted and set apart with a gap, so it is not mistaken for - or clicked instead of -
# Upload PDF beside it. Filled rather than outlined: outline text is unreadable on Grey.
exit_button = ttk.Button(button_row, text="Exit", command=root.quit, bootstyle='secondary')

for column, button in enumerate((copy_codes_button, copy_so_button,
                                 copy_delivery_date_button, upload_pdf_button)):
    button_row.grid_columnconfigure(column, uniform='action_buttons')
    button.grid(row=0, column=column, padx=4, sticky='ew')
# An empty column of fixed width is the gap before Exit. Padding on Exit itself would not do:
# it would widen every button, because they are all sized as one uniform group.
button_row.grid_columnconfigure(4, minsize=24)
button_row.grid_columnconfigure(5, uniform='action_buttons')
exit_button.grid(row=0, column=5, padx=4, sticky='ew')

# Make 'X' button trigger the same action as the "Exit" button
root.protocol("WM_DELETE_WINDOW", on_closing)

# The footer: settings on the left (theme, and auto-detect, which is a setting rather than an
# action), version on the right. bottom_frame itself is created and packed further up, with the
# other bottom-anchored rows, so that it claims its space before the results box does.
theme_label = ttk.Label(bottom_frame, text='Theme')
theme_label.pack(side='left', padx=(0, 6))

theme_var = tk.StringVar(value=THEME_DISPLAY_NAMES.get(selected_theme, 'White'))
# width is in characters and "White" is the longest option, so 6 is enough.
theme_combobox = ttk.Combobox(
    bottom_frame, textvariable=theme_var, values=theme_list, state='readonly', width=6
)
theme_combobox.pack(side='left')

# An on/off switch rather than a tick box, so it is obvious at a glance whether auto-detect is
# running. Green when on. It switches itself off if the Downloads folder can't be reached.
auto_watch_check = ttk.Checkbutton(
    bottom_frame,
    text="Auto-detect new PDF in Downloads",
    variable=auto_watch_var,
    command=on_auto_watch_toggled,
    bootstyle='success-round-toggle'
)
auto_watch_check.pack(side='left', padx=(22, 0))

manufacturing_check = ttk.Checkbutton(
    bottom_frame,
    text="Manufacturing (post to SharePoint)",
    variable=manufacturing_var,
    command=on_manufacturing_toggled,
    bootstyle='success-round-toggle'
)
manufacturing_check.pack(side='left', padx=(22, 0))

auto_copy_check = ttk.Checkbutton(
    bottom_frame,
    text="Auto-copy to clipboard",
    variable=auto_copy_var,
    bootstyle='success-round-toggle'
)
auto_copy_check.pack(side='left', padx=(22, 0))

spacer = ttk.Frame(bottom_frame)
spacer.pack(side='left', expand=True, fill='x')

version_label = ttk.Label(
    bottom_frame, text=f"Version {VERSION}", font=FONT_SMALL
)
version_label.pack(side='right')

# How many people have the app open on this machine, in small muted text beside the version -
# meant for the developer, so it stays out of the way. Filled in by refresh_status_indicators.
users_online_label = ttk.Label(bottom_frame, text="", font=FONT_SMALL, bootstyle='secondary')
users_online_label.pack(side='right', padx=(0, 10))

theme_combobox.bind('<<ComboboxSelected>>', change_theme)

# ---------------------------
# TABs

# The Results Analysis tab is built the first time it is opened rather than at startup:
# it imports matplotlib (~1.5s) and renders a chart read from result_logs/, which together
# are the largest single cost when the app opens. Until then the notebook carries a
# lightweight empty frame in its place.
analysis_tab = None
analysis_handles = None
analysis_placeholder = None
_building_analysis = False

def build_analysis_tab():
    """Swap the placeholder for the real Results Analysis tab. Only ever runs once."""
    global analysis_tab, analysis_handles, analysis_placeholder, _building_analysis
    if analysis_handles is not None:
        return
    _building_analysis = True
    try:
        # Deferred import - this is what pulls in matplotlib.
        from analysis_tab import create_analysis_tab
        # Build the real tab BEFORE dropping the placeholder, so a failure here leaves
        # the placeholder in place rather than removing the tab altogether.
        analysis_tab, analysis_handles = create_analysis_tab(notebook, style)
        if analysis_placeholder is not None:
            notebook.forget(analysis_placeholder)
            analysis_placeholder = None
        notebook.select(analysis_tab)
    finally:
        _building_analysis = False

# Bind the event to refresh when specific tabs are selected
def on_tab_selected(event):
    # Adding/removing tabs during the swap fires this event again; ignore that churn.
    if _building_analysis:
        return
    selected_tab_text = event.widget.tab(event.widget.index("current"), "text")
    if selected_tab_text == "Results Analysis":
        if analysis_handles is None:
            build_analysis_tab()  # create_analysis_tab draws the chart itself
        else:
            analysis_handles["refresh_chart"]()
    elif selected_tab_text == "Missing Contacts":
        populate_tree()
        update_missing_contacts_count()
    elif selected_tab_text == "Clinics":
        populate_clinics_tree()
    elif selected_tab_text == "Clinicians":
        populate_clinicians_tree()
    elif selected_tab_text == "Required By Data":
        populate_required_by_tree()
    elif selected_tab_text == "Holiday":
        populate_holidays_tree()

notebook.bind("<<NotebookTabChanged>>", on_tab_selected)

# Ensure database tables exist
ensure_customers_table()
ensure_holidays_table()

# Create tabs
missing_tab, populate_tree = create_missing_contacts_tab(notebook)
clinics_tab, populate_clinics_tree = create_clinics_tab(notebook)
clinicians_tab, populate_clinicians_tree = create_clinicians_tab(notebook)
required_by_tab, populate_required_by_tree = create_required_by_data_tab(notebook)
holidays_tab, populate_holidays_tree = create_holidays_tab(notebook)
# Placeholder for the lazily-built Results Analysis tab (see build_analysis_tab above).
# It must be the LAST tab added, so the real tab lands in the same position when swapped in.
analysis_placeholder = ttk.Frame(notebook)
notebook.add(analysis_placeholder, text="Results Analysis")

# Start watching the Downloads folder in the background
watch_downloads_folder()


# The name of the running program, used to count how many copies are open. When run from
# Python rather than the built exe, look for the deployed exe's name instead (normally none).
APP_EXE_NAME = (os.path.basename(sys.executable) if getattr(sys, 'frozen', False)
                else 'Code Automation Program.exe').lower()


def count_running_copies():
    """How many copies of the app are running on this machine, across every logged-in user.

    Everyone uses the app on the same shared VM, so this is the number of people with it open.
    Uses the Windows process list (the same one Task Manager reads): no files, no extra
    permissions, and it takes a few milliseconds. Returns None if Windows can't say.
    """
    try:
        import ctypes
        from ctypes import wintypes

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                        ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_void_p),
                        ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                        ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                        ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]

        kernel32 = ctypes.windll.kernel32
        kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        snapshot = kernel32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
        if snapshot in (None, wintypes.HANDLE(-1).value):
            return None
        try:
            entry = PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            count = 0
            more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
            while more:
                if entry.szExeFile.lower() == APP_EXE_NAME:
                    count += 1
                more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
            return count
        finally:
            kernel32.CloseHandle(snapshot)
    except Exception as e:
        print(f"Could not count running copies of the app: {e}")
        return None


def count_missing_contacts():
    try:
        ensure_missing_contacts_table()
        conn = sqlite3.connect(missing_db_path)
        try:
            return conn.execute("SELECT COUNT(*) FROM missing_entries").fetchone()[0]
        finally:
            conn.close()
    except Exception as e:
        print(f"Could not count missing contacts: {e}")
        return None


BADGE_RED = (220, 53, 69)
_badge_images = {}  # count -> PhotoImage, kept so tkinter doesn't garbage-collect them


def make_count_badge(count):
    """A red circle with the count in white, like a phone's notification badge. Two or more
    digits make it a rounded pill instead. Drawn at 4x and shrunk, so the edges are smooth,
    and sized from the tab font so it matches the text on any display scaling."""
    if count in _badge_images:
        return _badge_images[count]
    from PIL import ImageDraw, ImageFont
    height = tkfont.Font(font=FONT_BODY).metrics('linespace')
    scale = 4
    text = str(count) if count < 100 else '99+'
    big_h = height * scale
    font = None
    for font_file in ('seguisb.ttf', 'segoeuib.ttf', 'arialbd.ttf'):
        try:
            font = ImageFont.truetype(font_file, int(big_h * 0.62))
            break
        except OSError:
            continue
    if font is None:
        font = ImageFont.load_default()
    left, top, right, bottom = font.getbbox(text)
    big_w = max(big_h, (right - left) + int(big_h * 0.55))
    image = Image.new('RGBA', (big_w, big_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, big_w - 1, big_h - 1), radius=big_h // 2, fill=BADGE_RED + (255,))
    draw.text(((big_w - (right - left)) / 2 - left, (big_h - (bottom - top)) / 2 - top),
              text, font=font, fill=(255, 255, 255, 255))
    image = image.resize((max(1, big_w // scale), height), Image.LANCZOS)
    _badge_images[count] = ImageTk.PhotoImage(image)
    return _badge_images[count]


def update_missing_contacts_count():
    """Show how many entries are waiting as a red badge on the Missing Contacts tab. No badge
    when there are none."""
    count = count_missing_contacts()
    if count:
        notebook.tab(missing_tab, image=make_count_badge(count), compound='right')
    else:
        notebook.tab(missing_tab, image='')


def refresh_status_indicators():
    """Update the users-online text and the Missing Contacts count. Runs every 30 seconds, so
    other people's orders and edits show up too."""
    if TEST_COMPANY_LABEL:
        # Pointed at a test copy of NAV - TEST or TRAIN in orange, instead of "online"/"offline".
        users_online_label.config(text=f"{TEST_COMPANY_LABEL}  ·", bootstyle='warning')
        update_missing_contacts_count()
        return
    copies = count_running_copies()
    # 0 means this isn't the deployed app (e.g. run from Python on a dev PC); None means
    # Windows couldn't say. Either way it isn't counting the VM's users.
    users_online_label.config(text=f"{copies} online  ·" if copies else "offline  ·")
    update_missing_contacts_count()


def refresh_status_indicators_every_30s():
    try:
        refresh_status_indicators()
    finally:
        root.after(30000, refresh_status_indicators_every_30s)


refresh_status_indicators_every_30s()


# ---------------------------------------------------------------------------------------
# Closing itself so updates can go on.
# Windows won't let the program's files be replaced while ANY copy is open on the VM, and
# ending other people's copies needs admin rights. So the app closes itself when it is safe to:
#   - after AFTER_HOURS_CLOSE, once nobody has touched it for IDLE_CLOSE_MINUTES (forgotten PCs);
#   - when an update is waiting (UPDATE_FLAG_FILE next to the exe): a banner asks people to close
#     it, and it closes itself once it has been left alone for UPDATE_IDLE_MINUTES.
# Never while an order is being processed.
# To update: create update_waiting.txt next to the exe, wait for "offline" in the corner,
# copy the new files over, then delete update_waiting.txt.
# ---------------------------------------------------------------------------------------
AFTER_HOURS_CLOSE = datetime.time(17, 0)
IDLE_CLOSE_MINUTES = 15
UPDATE_IDLE_MINUTES = 2
UPDATE_FLAG_FILE = os.path.join(base_path, 'update_waiting.txt')

last_activity = time.time()


def note_activity(event=None):
    global last_activity
    last_activity = time.time()


for activity_event in ('<Any-KeyPress>', '<Any-ButtonPress>', '<MouseWheel>', '<Motion>'):
    root.bind_all(activity_event, note_activity, add='+')

update_banner = ttk.Label(
    main_tab, font=FONT_BODY, bootstyle='inverse-warning', anchor='center', padding=(10, 6),
    text="A new version of the app is ready - please close it when you have finished this order.")


def order_in_progress():
    return str(upload_pdf_button.cget('state')) == 'disabled'


def close_app_now(reason):
    """Close straight away. Only called when no order is being processed and nobody has used
    the app for a while, so there is nothing to lose. os._exit rather than a normal quit,
    because a normal quit waits for any open pop-up to be dismissed - and on a forgotten PC
    nobody will ever dismiss it, so the files would stay locked."""
    print(f"Closing the app automatically: {reason}")
    os._exit(0)


_was_processing = False


def check_auto_close():
    global _was_processing
    try:
        update_waiting = os.path.exists(UPDATE_FLAG_FILE)
        banner_shown = update_banner.winfo_manager() == 'pack'
        if update_waiting and not banner_shown:
            update_banner.pack(fill='x', before=main_tab.winfo_children()[0])
        elif not update_waiting and banner_shown:
            update_banner.pack_forget()

        processing = order_in_progress()
        if _was_processing and not processing:
            # An order has just finished - count from now, so nobody loses results they are
            # still reading or copying.
            note_activity()
        _was_processing = processing

        if not processing:
            idle_minutes = (time.time() - last_activity) / 60
            if update_waiting and idle_minutes >= UPDATE_IDLE_MINUTES:
                close_app_now("an update is waiting")
            elif (datetime.datetime.now().time() >= AFTER_HOURS_CLOSE
                  and idle_minutes >= IDLE_CLOSE_MINUTES):
                close_app_now(f"after {AFTER_HOURS_CLOSE.strftime('%H:%M')} and unused for "
                              f"{IDLE_CLOSE_MINUTES} minutes")
    except Exception as e:
        print(f"Auto-close check failed (not fatal): {e}")
    finally:
        root.after(20000, check_auto_close)


root.after(20000, check_auto_close)

# Match the title bar to the saved theme once the window exists on screen - before that there
# is no window frame for Windows to recolour.
root.after(50, apply_title_bar_theme)


def warn_missing_sharepoint_files():
    """Say at start-up if any SharePoint settings files are missing. Otherwise it only shows after
    an insole order reaches NAV. A warning, not a prompt like the NAV files: the app still works
    without SharePoint, so nobody is stopped from using it."""
    missing = missing_settings_files()
    if missing:
        messagebox.showwarning(
            "SharePoint settings missing",
            "These files are missing, so insole orders will not be added to the SharePoint "
            "production lists. NAV uploads still work.\n\n" + "\n".join(missing) +
            "\n\nPut them in the app folder and restart the app.")


root.after(500, warn_missing_sharepoint_files)


def set_minimum_window_width():
    """Stop the window being narrowed past the widest row that cannot shrink.

    The action buttons sit side by side, as do the form-type choices and the tabs. Narrower
    than the widest of those and the last ones fall off the right-hand edge - with the buttons
    that is Exit. Worked out from the laid-out widgets, so it stays right whatever the display
    scaling. Never set wider than the screen, so the window still fits on a small one.
    """
    root.update_idletasks()
    tab_font = tkfont.Font(font=FONT_BODY)
    tabs_width = sum(tab_font.measure(notebook.tab(tab, 'text')) + 2 * 14 + 6
                     for tab in notebook.tabs())
    widest_row = max(button_row.winfo_reqwidth(), model_frame.winfo_reqwidth(), tabs_width)
    minimum_width = min(widest_row + 50, work_width)
    current_min_width, current_min_height = root.minsize()
    root.minsize(max(current_min_width, minimum_width), current_min_height)


set_minimum_window_width()

# Start the GUI event loop
root.mainloop()