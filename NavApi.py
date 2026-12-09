#NavApi.py
import requests
from requests_ntlm import HttpNtlmAuth
import json
import urllib.parse
import re
import datetime
import os
import random
import time
import base64
from config_files import config_path, config_write_path
import tkinter as tk
from tkinter import simpledialog, messagebox
import sys


def parse_code_string(code_str):
    """Parse a code string like 'B55A x2' into (item_no, quantity)."""
    print(f"[{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 🔍 Parsing code string: '{code_str}'")
    code_str = code_str.strip()
    if 'x' in code_str:
        parts = code_str.split('x')
        if len(parts) == 2:
            code = parts[0].strip()
            try:
                quantity = int(parts[1].strip())
                print(f"[{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ✅ Parsed: code='{code}', quantity={quantity}")
                return code, quantity
            except ValueError:
                print(f"[{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ❌ Failed to parse quantity in '{code_str}'")
    else:
        print(f"[{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ⚠️ No 'x' found in '{code_str}', assuming quantity 1")
    return code_str, 1

def read_nav_config_file(filename, config_name):
    file_path = config_path(filename)
    if os.path.exists(file_path):
        try:
            with open(file_path, 'rb') as f:
                encoded_data = f.read()
                decoded_data = base64.b64decode(encoded_data).decode('utf-8').strip()
            if not decoded_data:
                raise ValueError(f"{config_name} file is empty.")
            return decoded_data
        except Exception as e:
            messagebox.showerror("Error", f"Error reading {config_name}: {str(e)}")
            sys.exit()
    else:
        value = simpledialog.askstring(f"{config_name} Required", f"Please enter your {config_name}:")
        if not value:
            messagebox.showerror("Error", f"No {config_name} entered. The application will exit.")
            sys.exit()
        write_nav_config_file(filename, value.strip())
        return value.strip()

def write_nav_config_file(filename, value):
    file_path = config_write_path(filename)
    encoded_data = base64.b64encode(value.encode('utf-8'))
    with open(file_path, 'wb') as f:
        f.write(encoded_data)
    print(f"{filename} saved to {file_path}")

nav_url = read_nav_config_file('nav_url.txt', 'NAV URL')
company = read_nav_config_file('nav_company.txt', 'NAV Company')
username = read_nav_config_file('nav_username.txt', 'NAV Username')
password = read_nav_config_file('nav_password.txt', 'NAV Password')

encoded_company = urllib.parse.quote(company)
# A test copy of NAV ("TEST Medfac UK", "TRAIN Halo Medical"), not live: 'TEST' or 'TRAIN',
# else None. Shown in the bottom-right corner of the app, so a test copy is never mistaken for
# the real one.
TEST_COMPANY_LABEL = next((word for word in ('TEST', 'TRAIN')
                           if company.strip().upper().startswith(word)), None)
headers = {
    "Content-Type": "application/json",
    "Accept": "application/json"
}
auth = HttpNtlmAuth(username, password)

# Define specific work order functions
def work_order_insole(auto_doc_ref):
    target_operation = "Special Instructions"
    target_text = "Refer to Prescription form " + auto_doc_ref
    return target_operation, target_text

def work_order_bespoke(auto_doc_ref):
    target_operation = "Special Instructions"
    target_text = "Refer to Prescription form " + auto_doc_ref
    return target_operation, target_text

def work_order_modular(auto_doc_ref):
    target_operation = "Special Instructions"
    target_text = "Refer to Prescription form " + auto_doc_ref
    return target_operation, target_text

def work_order_afo(auto_doc_ref):
    target_operation = "Special Instructions"
    target_text = "Refer to Prescription form " + auto_doc_ref
    return target_operation, target_text

def work_order_a_and_r(auto_doc_ref):
    target_operation = "Special Instructions"
    target_text = "Refer to Prescription form " + auto_doc_ref
    return target_operation, target_text

def work_order_kafo(auto_doc_ref):
    target_operation = "Special Instructions"
    target_text = "Refer to Prescription form " + auto_doc_ref
    return target_operation, target_text

def parse_pre_app_date(date_str):
    """Parse 'pre app date' from formats 'dd.mm.yy', 'd/m/yyyy', or 'YYYY-MM-DD'. Returns None if invalid."""
    if not date_str:
        return None
    # Remove "Date:" prefix if present
    date_str = re.sub(r'^Date:\s*', '', date_str).strip()
    # The reader leaves spaces round the separators of a handwritten date: '29 /12 /2026'
    date_str = re.sub(r'\s*([./-])\s*', r'\1', date_str)
    formats = ["%d.%m.%y", "%d.%m.%Y", "%d/%m/%y", "%d/%m/%Y", "%Y-%m-%d"]
    for fmt in formats:
        try:
            dt = datetime.datetime.strptime(date_str, fmt)
            return dt.strftime('%Y-%m-%d')
        except ValueError:
            continue
    return None

def work_order_repairs(auto_doc_ref):
    target_operation = "Special Instructions"
    target_text = "Refer to Prescription form " + auto_doc_ref
    return target_operation, target_text

def work_order_adapts_and_modifications(auto_doc_ref):
    target_operation = "Special Instructions"
    target_text = "Refer to Prescription form " + auto_doc_ref
    return target_operation, target_text

def find_existing_order(auto_doc_ref, sell_to_customer_no, timeout=10):
    """Ask NAV whether this order is already there - the same check create_sales_order makes.

    Returns ('exists', order_no), ('new', None), or ('unknown', reason) if NAV couldn't be asked
    or gave an answer that couldn't be read. Used BEFORE the AI step, so a re-run of an order
    that is already uploaded stops straight away instead of being coded again for nothing.
    'unknown' must never be treated as 'new' for uploading - create_sales_order checks again.
    """
    filter_existing = f"$filter=Pad_No eq '{auto_doc_ref}' and Sell_to_Customer_No eq '{sell_to_customer_no}'"
    check_url = f"{nav_url}/Company('{encoded_company}')/SalesOrderService?{filter_existing}"
    try:
        response = requests.get(check_url, headers=headers, auth=auth, timeout=timeout)
        if response.status_code != 200:
            return 'unknown', f"NAV replied {response.status_code}"
        orders = response.json()['value']
    except Exception as e:
        return 'unknown', f"{type(e).__name__}"
    if orders:
        return 'exists', orders[0].get('No')
    return 'new', None


# --- Sales order numbers -------------------------------------------------------------------
# The app numbers its own orders GB-SOA00001, GB-SOA00002... (staff orders in NAV are GB-SO).
# It asks NAV for the highest GB-SOA number and uses the next one.
#
# Dec 2026: on 7-8 Dec every order failed for 7 hours. About 70 numbers after the last one the
# app could see were already taken, but NAV wasn't showing those orders to the app, so it kept
# choosing taken numbers - and it only ever tried the next 5. Now, when a number is taken, it asks
# NAV again (another copy of the app may have just used it) and, after a few clashes in a row,
# jumps further each time, so a hidden block is passed in a few tries. Gaps in the numbers are
# harmless. Every step is written to the order's log as [NAV] lines.
SOA_PREFIX = 'GB-SOA'
MAX_HEADER_ATTEMPTS = 40      # tries before giving up on making the order
MAX_JUMP = 64                 # the biggest single step forward after repeated clashes
MAX_DISTANCE = 2000           # never go further than this past the highest number NAV shows
NAV_TIMEOUT = 30              # seconds to wait for NAV to answer one request


def _soa_number(order_no):
    """12345 for 'GB-SOA12345', else None."""
    match = re.fullmatch(rf"{SOA_PREFIX}(\d+)", str(order_no or ''))
    return int(match.group(1)) if match else None


def _highest_soa(nav_log, last_seen=None):
    """The highest GB-SOA number NAV shows the app, or None if NAV couldn't be asked.

    Reads the top 10 by number and takes the biggest as a NUMBER, so the sort being by text
    can't mislead it (as text, GB-SOA99999 comes after GB-SOA100000)."""
    query = f"$filter=startswith(No,'{SOA_PREFIX}')&$orderby=No desc&$top=10&$select=No"
    url = f"{nav_url}/Company('{encoded_company}')/SalesOrderService?{query}"
    try:
        response = requests.get(url, headers=headers, auth=auth, timeout=NAV_TIMEOUT)
    except requests.RequestException as e:
        nav_log.append(f"highest {SOA_PREFIX}: NAV didn't reply ({type(e).__name__})")
        return None
    if response.status_code != 200:
        nav_log.append(f"highest {SOA_PREFIX}: NAV replied {response.status_code}: "
                       f"{response.text[:200]}")
        return None
    try:
        numbers = [n for n in (_soa_number(o.get('No')) for o in response.json()['value'])
                   if n is not None]
    except (ValueError, KeyError, TypeError, AttributeError):
        nav_log.append(f"highest {SOA_PREFIX}: NAV's reply couldn't be read")
        return None
    highest = max(numbers) if numbers else 0
    if highest != last_seen:  # only logged when it changes, to keep the log short
        nav_log.append(f"highest {SOA_PREFIX} NAV shows: {SOA_PREFIX}{highest:05d}")
    return highest


def _nav_error(response):
    """(NAV's error code, NAV's message) from a failed reply."""
    try:
        error = response.json().get('error', {})
        return error.get('code', ''), error.get('message', '')
    except (ValueError, AttributeError):
        return '', response.text[:300]


def _create_order_header(order_data, auto_doc_ref, sell_to_customer_no, nav_log):
    """Create the sales order header in NAV with the next free GB-SOA number.

    Returns (sales_order_no, NAV's copy of the order or None, error message or None)."""
    post_url = f"{nav_url}/Company('{encoded_company}')/SalesOrderService"
    highest = _highest_soa(nav_log)
    if highest is None:
        return None, None, "Could not get the latest sales order number from NAV. No order was created."
    start = highest
    next_num = highest + 1
    clashes = 0          # numbers found taken, in a row
    tries = 0
    for attempt in range(1, MAX_HEADER_ATTEMPTS + 1):
        if next_num > start + MAX_DISTANCE:
            break
        tries = attempt
        order_no = f"{SOA_PREFIX}{next_num:05d}"
        order_data["No"] = order_no
        started = time.monotonic()
        try:
            response = requests.post(post_url, headers=headers, data=json.dumps(order_data),
                                     auth=auth, timeout=NAV_TIMEOUT)
        except requests.RequestException as e:
            # NAV may have made the order and the reply got lost - check before trying again,
            # or the order could be made twice.
            nav_log.append(f"try {attempt}: {order_no} -> no reply from NAV ({type(e).__name__}, "
                           f"{time.monotonic() - started:.1f}s)")
            state, found = find_existing_order(auto_doc_ref, sell_to_customer_no)
            if state == 'exists':
                nav_log.append(f"re-check: the order was made after all, as {found}")
                return found, None, None
            if state == 'unknown':
                nav_log.append(f"re-check: NAV still not answering ({found})")
                return None, None, (f"NAV stopped replying while creating the order, and couldn't "
                                    f"be checked afterwards. Check NAV for {auto_doc_ref} before "
                                    f"running it again.")
            nav_log.append("re-check: not made - trying again")
            time.sleep(2)
            continue
        seconds = time.monotonic() - started
        if response.status_code == 201:
            nav_log.append(f"try {attempt}: {order_no} -> created ({seconds:.1f}s)")
            try:
                return order_no, response.json(), None
            except ValueError:
                return order_no, None, None
        code, message = _nav_error(response)
        nav_log.append(f"try {attempt}: {order_no} -> {response.status_code} {code} ({seconds:.1f}s)")
        if code == 'Internal_EntityWithSameKeyExists':
            clashes += 1
            # Ask again: another copy of the app may have just used this number.
            now_highest = _highest_soa(nav_log, last_seen=highest)
            if now_highest is not None:
                highest = now_highest
            step = 1 if clashes <= 3 else min(2 ** (clashes - 3), MAX_JUMP)
            next_num = max(next_num + step, (now_highest or 0) + 1)
            # A short random wait, so two copies of the app that clash don't keep clashing.
            time.sleep(random.uniform(0.1, 0.6))
            continue
        if 'locked by another user' in message:
            # Someone else is saving an order in NAV at the same moment - wait, then same number.
            nav_log.append(f"   NAV: {message[:200]}")
            time.sleep(min(2 * attempt, 10))
            continue
        nav_log.append(f"   NAV: {message[:300]}")
        return None, None, f"Failed to create sales order: {response.status_code} - {response.text}"
    nav_log.append(f"gave up after {tries} tries: {clashes} numbers taken, last tried "
                   f"{order_data['No']}")
    return None, None, (f"Failed to create sales order after {tries} tries (numbers taken from "
                        f"{SOA_PREFIX}{start + 1:05d} onwards, or NAV busy). See the [NAV] lines "
                        f"in the log.")


def create_sales_order(sell_to_customer_no, prescriber, original_order_date, request_delivery_date, auto_doc_ref, order_category_code, form_type, final_codes=None, patient_name=None, gender=None, pre_app_date=None, external_document_no=None):
    print(f"Starting create_sales_order for customer {sell_to_customer_no} with auto_doc_ref {auto_doc_ref}")
    # Every NAV step, written to the order's log as [NAV] lines.
    nav_log = [f"{datetime.datetime.now():%H:%M:%S} upload started"]
    error_messages = []
    sales_order_no = None
    nav_order = None  # NAV's own copy of the created order (clinic name, patient number...)

    # Check if the sales order already exists
    filter_existing = f"$filter=Pad_No eq '{auto_doc_ref}' and Sell_to_Customer_No eq '{sell_to_customer_no}'"
    check_url = f"{nav_url}/Company('{encoded_company}')/SalesOrderService?{filter_existing}"
    check_response = requests.get(check_url, headers=headers, auth=auth, timeout=NAV_TIMEOUT)

    # Duplicate safety net. This check used to treat ANY failed answer from NAV (an error
    # status, or a reply it couldn't read) as "not in NAV yet" and go on to create the order -
    # so a re-run during a NAV hiccup could create a second order for the same AutoDocRef.
    # Now, if NAV can't tell us, nothing is created.
    existing_orders = None
    if check_response.status_code == 200:
        try:
            existing_orders = check_response.json()['value']
        except (ValueError, KeyError, TypeError):
            existing_orders = None
    if existing_orders is None:
        error_msg = (f"Could not check whether {auto_doc_ref} is already in NAV "
                     f"(NAV replied {check_response.status_code}: {check_response.text[:300]}). "
                     f"No order was created, to avoid a duplicate.")
        print(f"❌ {error_msg}")
        nav_log.append(f"duplicate check: NAV replied {check_response.status_code}")
        return {'success': False, 'sales_order_no': None, 'error_messages': [error_msg],
                'duplicate_check_failed': True, 'nav_log': nav_log}

    if existing_orders:
        existing_order = existing_orders[0]
        sales_order_no = existing_order['No']
        message = f"Auto doc reference {auto_doc_ref} has already been uploaded to nav"
        # No pop-up here any more: this ran on the worker thread and was a second, separate
        # pop-up. main.py shows it in the single end-of-order pop-up instead.
        print(message)
        nav_log.append(f"duplicate check: already in NAV as {sales_order_no}")
        return {'success': True, 'sales_order_no': sales_order_no, 'error_messages': [message], 'already_exists': True,
                'nav_log': nav_log}
    else:
        nav_log.append(f"duplicate check: {auto_doc_ref} is not in NAV yet - creating a new order")
        today = datetime.date.today().strftime("%Y-%m-%d")
        order_data = {
            "No": None,  # filled in by _create_order_header
            "Sell_to_Customer_No": sell_to_customer_no,
            "Original_Order_Date": original_order_date,
            "Order_Date": original_order_date,
            "Document_Date": today,
            "Order_Category_Code": order_category_code,
            "Prescriber": prescriber,
            "Send_For": "Send for Finish",
            "Requested_Delivery_Date": request_delivery_date,
            "Pad_No": auto_doc_ref,
            "Patient_Name": patient_name if patient_name else "Unknown",
            "Patient_Gender": gender,
            # Worked out per clinic by external_document_number() in generate_code_logic.py.
            "External_Document_No": external_document_no or f"DNI/{auto_doc_ref}"
        }
        print(f"Requested_Delivery_Date: {request_delivery_date}")
        print(f"Original_Order_Date: {original_order_date}")
        if pre_app_date:
            print(f"Pre App Date (Formatted): {pre_app_date}")
            order_data["Pre_appointed_Date"] = pre_app_date

        sales_order_no, nav_order, error_msg = _create_order_header(
            order_data, auto_doc_ref, sell_to_customer_no, nav_log)
        if error_msg:
            error_messages.append(error_msg)
            return {'success': False, 'sales_order_no': None, 'error_messages': error_messages,
                    'nav_log': nav_log}
        if nav_order is None:
            # Made, but NAV's reply was lost (no reply, then found on a re-check) - the lines
            # below still go on. Only the SharePoint patient number needs NAV's copy.
            nav_log.append(f"{sales_order_no}: NAV's copy of the order wasn't returned")

    filter_medical = f"$filter=Document_No eq '{sales_order_no}'"
    medical_get_url = f"{nav_url}/Company('{encoded_company}')/MedicalDetails?{filter_medical}"
    medical_response = requests.get(medical_get_url, headers=headers, auth=auth)
    
    work_order_funcs = {
        'insoles': work_order_insole,
        'bespoke': work_order_bespoke,
        'modular': work_order_modular,
        'afos': work_order_afo,
        'a&r': work_order_a_and_r,
        'kafo': work_order_a_and_r,
        'repairs': work_order_repairs,
        'a&m': work_order_adapts_and_modifications
    }
    work_order_func = work_order_funcs.get(form_type.lower())
    target_operation, target_text = work_order_func(auto_doc_ref)
    
    if medical_response.status_code == 200:
        existing_details = medical_response.json()['value']
        matching_details = [
            detail for detail in existing_details
            if detail['Operation'].strip().lower() == target_operation.lower() and
               detail['Medical_Detail_Text'].strip().lower() == target_text.lower()
        ]
        
        if len(matching_details) > 1:
            for detail in matching_details[1:]:
                delete_url = f"{nav_url}/Company('{encoded_company}')/MedicalDetails(Document_No='{sales_order_no}',Line_No={detail['Line_No']})"
                delete_response = requests.delete(delete_url, headers=headers, auth=auth)
                if delete_response.status_code != 204:
                    error_msg = f"Failed to delete duplicate: {delete_response.status_code} - {delete_response.text}"
                    error_messages.append(error_msg)
        elif len(matching_details) == 0:
            next_line_no = 100000 if not existing_details else max(detail['Line_No'] for detail in existing_details) + 10000
            medical_url = f"{nav_url}/Company('{encoded_company}')/MedicalDetails"
            payload = {
                "Document_No": sales_order_no,
                "Line_No": next_line_no,
                "Operation": target_operation,
                "Medical_Detail_Text": target_text
            }
            response = requests.post(medical_url, headers=headers, data=json.dumps(payload), auth=auth)
            if response.status_code != 201:
                error_msg = f"Failed to add medical detail: {response.status_code} - {response.text}"
                error_messages.append(error_msg)
    else:
        error_msg = f"Failed to retrieve medical details: {medical_response.status_code} - {medical_response.text}"
        error_messages.append(error_msg)

    lines_url = f"{nav_url}/Company('{encoded_company}')/SalesOrderLineService"
    if final_codes and len(final_codes) > 0:
        valid_codes = [code for code in final_codes if code.strip() != "```"]
        item_lines = [parse_code_string(code_str) for code_str in valid_codes]

        for item_no, quantity in item_lines:
            filter_lines = f"$filter=Document_No eq '{sales_order_no}' and Document_Type eq 'Order'"
            existing_lines_url = f"{lines_url}?{filter_lines}"
            lines_response = requests.get(existing_lines_url, headers=headers, auth=auth)

            if lines_response.status_code == 200:
                existing_lines = lines_response.json()['value']
                next_line_no = 10000 if not existing_lines else max(line['Line_No'] for line in existing_lines) + 10000
            else:
                error_msg = f"Failed to retrieve existing lines: {lines_response.status_code} - {lines_response.text}"
                error_messages.append(error_msg)
                next_line_no = 10000

            line_data = {
                "Document_Type": "Order",
                "Document_No": sales_order_no,
                "Line_No": next_line_no,
                "Type": "Item",
                "No": item_no,
                "Quantity": quantity,
                "Location_Code": "WAREHOUSE",
            }
            response = requests.post(lines_url, headers=headers, data=json.dumps(line_data), auth=auth)
            if response.status_code != 201:
                error_msg = f"Failed to add line {item_no}: {response.status_code} - {response.text}"
                error_messages.append(error_msg)

    success = len(error_messages) == 0
    nav_log.append(f"{sales_order_no}: {len(error_messages)} problem(s) adding the details and lines"
                   if error_messages else f"{sales_order_no}: details and lines added")
    return {'success': success, 'sales_order_no': sales_order_no, 'error_messages': error_messages,
            'nav_order': nav_order, 'nav_log': nav_log}

def get_next_medical_detail_line_no(document_no, step=10000):
    """Return the next free Line_No for MedicalDetails on the given document.

    Returns `step` if no details exist yet, otherwise the highest existing
    Line_No plus `step`. This prevents work-ticket lines from colliding with
    detail lines already written during create_sales_order (e.g. the
    'Special Instructions' line placed at Line_No 100000).
    """
    filter_medical = f"$filter=Document_No eq '{document_no}'"
    get_url = f"{nav_url}/Company('{encoded_company}')/MedicalDetails?{filter_medical}"
    response = requests.get(get_url, headers=headers, auth=auth)
    if response.status_code == 200:
        existing = response.json().get('value', [])
        if existing:
            return max(detail['Line_No'] for detail in existing) + step
    return step

def post_to_nav_medical_detail(document_no, operation, detail_text, line_no=10000):
    cons_medical_url = f"{nav_url}/Company('{encoded_company}')/MedicalDetails"

    payload = {
        "Document_No": document_no,
        "Line_No": line_no,
        "Operation": operation,
        "Medical_Detail_Text": detail_text
    }

    print(f" Uploading | Document: {document_no} | Operation: {operation}")
    print("Payload being sent:\n" + json.dumps(payload, indent=4))
    response = requests.post(cons_medical_url, headers=headers, data=json.dumps(payload), auth=auth)

    if response.status_code == 201:
        print(f"Successfully uploaded: {operation}")
        return True
    else:
        print(f"Failed to upload: {operation}")
        print(f"Status: {response.status_code}")
        try:
            print(json.dumps(response.json(), indent=4))
        except:
            print(response.text)
        return False