
# stress_visible.py
import argparse
import time
import traceback
import tempfile
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.common.exceptions import WebDriverException
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

from pymongo import MongoClient
import shutil
import sys

SELECTORS = {
    "login_path": "/authenticate/login",
    "username_field_name": "email",
    "password_field_name": "password",
    "login_button_css": "button[type='submit']",
    "dashboard_path": "/dashboard",
    "start_exam_css": "button#start-exam"
}

def find_chromedriver():
    path = shutil.which("chromedriver")
    if path:
        return path
    candidates = ["/usr/local/bin/chromedriver", "/opt/homebrew/bin/chromedriver", "/usr/bin/chromedriver"]
    for c in candidates:
        try:
            with open(c):
                return c
        except Exception:
            continue
    return None

def get_users_from_mongo(mongo_uri, db_name, collection_name, limit):
    client = MongoClient(mongo_uri)
    db = client[db_name]
    coll = db[collection_name]
    query = {"usertype": "student", "userallowed": True, "Semester":4}
    projection = {"email": 1, "_id": 1, "Semester":4}
    docs = list(coll.find(query, projection).limit(limit))
    client.close()
    return docs

# def simulate_user_task(user_doc, opts, index):
#     email = user_doc.get("email") or user_doc.get("username") or f"user_{index}@missing"
#     password = opts.test_password
#     base_url = opts.base_url.rstrip("/")

#     # ✅ Paths to test after login
#     TARGET_PATHS = ["/profile"]  # you can add more, e.g. ["/profile", "/dashboard", "/settings"]

#     chrome_path = find_chromedriver()
#     if not chrome_path:
#         print(f"[!] chromedriver not found on PATH. Please install and ensure chromedriver is available.")
#         return {"user": email, "success": False, "error": "chromedriver-not-found"}

#     profile_dir = os.path.join(tempfile.gettempdir(), f"selenium_profile_{os.getpid()}_{index}")
#     os.makedirs(profile_dir, exist_ok=True)

#     options = Options()
#     if opts.headless:
#         options.add_argument("--headless=new")
#     options.add_argument("--no-sandbox")
#     options.add_argument("--disable-dev-shm-usage")
#     options.add_argument(f"--user-data-dir={profile_dir}")

#     x_pos = 20 + (index % 5) * 420
#     y_pos = 20 + (index // 5) * 50
#     options.add_argument(f"--window-size=1200,900")
#     options.add_argument(f"--window-position={x_pos},{y_pos}")

#     service = Service(chrome_path)
#     driver = None
#     try:
#         driver = webdriver.Chrome(service=service, options=options)
#         driver.set_page_load_timeout(opts.page_timeout)

#         login_url = base_url + SELECTORS["login_path"]
#         driver.get(login_url)

#         # fill credentials
#         try:
#             user_field = driver.find_element(By.NAME, SELECTORS["username_field_name"])
#             pass_field = driver.find_element(By.NAME, SELECTORS["password_field_name"])
#             user_field.clear(); user_field.send_keys(email)
#             pass_field.clear(); pass_field.send_keys(password)
#         except Exception:
#             try:
#                 user_field = driver.find_element(By.ID, SELECTORS["username_field_name"])
#                 pass_field = driver.find_element(By.ID, SELECTORS["password_field_name"])
#                 user_field.clear(); user_field.send_keys(email)
#                 pass_field.clear(); pass_field.send_keys(password)
#             except Exception as e2:
#                 print(f"[!] {email}: could not locate login inputs: {e2}")
#                 raise

#         # click login or press enter
#         try:
#             login_button = driver.find_element(By.CSS_SELECTOR, SELECTORS["login_button_css"])
#             login_button.click()
#         except Exception:
#             try:
#                 pass_field.send_keys("\n")
#             except Exception:
#                 pass

#         time.sleep(opts.post_login_wait)

#         print(f"[i] {email}: logged in successfully, waiting 15 seconds before refresh...")
#         time.sleep(15)

#         start = time.time()
#         while time.time() - start < opts.duration:
#             for path in TARGET_PATHS:
#                 page_url = base_url + path
#                 try:
#                     driver.get(page_url)
#                     print(f"[+] {email}: refreshed {path}")
#                 except WebDriverException:
#                     print(f"[!] {email}: failed to load {path}")
#                 time.sleep(opts.reload_interval)

#         print(f"[+] {email}: completed (duration {opts.duration}s)")
#         return {"user": email, "success": True, "error": None}

#     except Exception as e:
#         tb = traceback.format_exc()
#         print(f"[!] {email}: Exception: {e}\n{tb}")
#         return {"user": email, "success": False, "error": str(e)}

#     finally:
#         try:
#             if driver:
#                 driver.quit()
#         except Exception:
#             pass
def simulate_user_task(user_doc, opts, index):
    email = user_doc.get("email") or user_doc.get("username") or f"user_{index}@missing"
    password = opts.test_password
    base_url = opts.base_url.rstrip("/")

    TARGET_PATHS = ["/profile"]

    chrome_path = find_chromedriver()
    if not chrome_path:
        print(f"[!] chromedriver not found on PATH.")
        return {"user": email, "success": False, "error": "chromedriver-not-found"}

    profile_dir = os.path.join(tempfile.gettempdir(), f"selenium_profile_{os.getpid()}_{index}")
    os.makedirs(profile_dir, exist_ok=True)

    options = Options()
    if opts.headless:
        options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument(f"--user-data-dir={profile_dir}")

    x_pos = 20 + (index % 5) * 420
    y_pos = 20 + (index // 5) * 50
    options.add_argument(f"--window-size=1200,900")
    options.add_argument(f"--window-position={x_pos},{y_pos}")

    service = Service(chrome_path)
    driver = None
    try:
        driver = webdriver.Chrome(service=service, options=options)
        driver.set_page_load_timeout(opts.page_timeout)

        login_url = base_url + SELECTORS["login_path"]
        driver.get(login_url)

        # Login
        user_field = driver.find_element(By.NAME, SELECTORS["username_field_name"])
        pass_field = driver.find_element(By.NAME, SELECTORS["password_field_name"])
        user_field.clear(); user_field.send_keys(email)
        pass_field.clear(); pass_field.send_keys(password)
        try:
            login_button = driver.find_element(By.CSS_SELECTOR, SELECTORS["login_button_css"])
            login_button.click()
        except Exception:
            pass_field.send_keys("\n")

        time.sleep(opts.post_login_wait)
        print(f"[i] {email}: logged in successfully, waiting 15s before exam flow...")
        time.sleep(15)

        # ---------------- Exam flow ----------------
        # 1️⃣ Click first Start Test button on dashboard
        first_btn = driver.find_element(By.CSS_SELECTOR, ".start-test-btn")
        first_btn.click()
        print(f"[i] {email}: clicked first Start Test button")
            # Wait for the new tab to open
        WebDriverWait(driver, 10).until(lambda d: len(d.window_handles) > 1)

        # Switch to the new tab
        driver.switch_to.window(driver.window_handles[-1])  # switch to the last opened tab

        # Wait for the second "Start Exam" button to appear in the new tab
        try:
            second_btn = WebDriverWait(driver, 30).until(
                EC.element_to_be_clickable((By.ID, "startExamButton"))
            )
            second_btn.click()
            print("[i] Clicked the second Start Exam button in the new tab")
        except TimeoutException:
            print("[!] startExamButton not found in the new tab after 30s")
                
        # 3️⃣ Wait 1 minute (exam duration)
        time.sleep(60)

        # 4️⃣ Click Submit Exam button
        submit_btn = driver.find_element(By.ID, "submitExam")
        submit_btn.click()
        print(f"[i] {email}: submitted the exam")
        time.sleep(10)

        # 5️⃣ Go to profile page and stay there 10s
        profile_url = base_url + "/profile"
        driver.get(profile_url)
        print(f"[i] {email}: on profile page")
        time.sleep(10)

        return {"user": email, "success": True, "error": None}

    except Exception as e:
        tb = traceback.format_exc()
        print(f"[!] {email}: Exception: {e}\n{tb}")
        return {"user": email, "success": False, "error": str(e)}
    
    finally:
        try:
            if driver:
                driver.quit()
        except Exception:
            pass

def main():
    parser = argparse.ArgumentParser(description="Selenium stress tester (visible Chrome windows by default)")
    parser.add_argument("--mongo-uri", default="mongodb+srv://earthlingaidtech:prep@cluster0.zsi3qjh.mongodb.net/bmsitdb?retryWrites=true&w=majority",help="MongoDB URI")
    parser.add_argument("--db", default="bmsitdb", help="MongoDB database name (default: bmsitdb)")
    parser.add_argument("--user-collection", default="users", help="User collection name (default: users)")
    parser.add_argument("--base-url",default='http://172.16.5.242:3000/', help="Base URL of the app (e.g. https://prepzer0.co.in)")
    parser.add_argument("--concurrency", type=int, default=55, help="Parallel browser sessions (default: 5)")
    parser.add_argument("--duration", type=int, default=60, help="How long each session stays active (seconds)")
    parser.add_argument("--test-password", default="11111111", help="Plaintext password used by test accounts")
    parser.add_argument("--limit", type=int, default=55, help="Limit number of users fetched from DB (default:25)")
    parser.add_argument("--page-timeout", type=int, default=30, help="Per-page load timeout seconds")
    parser.add_argument("--post-login-wait", type=int, default=3, help="Wait after login to allow redirect (sec)")
    parser.add_argument("--reload-interval", type=int, default=4, help="Seconds between reloads while active")
    parser.add_argument("--headless", action="store_true", help="Run browsers headless (useful for CI). By default windows are visible.")
    opts = parser.parse_args()

    limit = opts.limit if opts.limit and opts.limit > 0 else opts.concurrency
    print(f"[i] Fetching up to {limit} users from MongoDB...")
    users = get_users_from_mongo(opts.mongo_uri, opts.db, opts.user_collection, limit)
    if not users:
        print("[!] No users found. Check your MongoDB URI, database/collection names, and query criteria.")
        sys.exit(1)

    total_to_launch = min(opts.concurrency, len(users))
    print(f"[i] Found {len(users)} users. Launching {total_to_launch} isolated sessions...")

    results = []
    with ThreadPoolExecutor(max_workers=total_to_launch) as ex:
        futures = []
        for i, u in enumerate(users[:total_to_launch]):
            futures.append(ex.submit(simulate_user_task, u, opts, i))

        for future in as_completed(futures):
            try:
                r = future.result()
            except Exception as e:
                r = {"user": "<unknown>", "success": False, "error": str(e)}
            results.append(r)

    succ = sum(1 for r in results if r["success"])
    fail = len(results) - succ
    print("=== Summary ===")
    print(f"Total sessions attempted: {len(results)}")
    print(f"Succeeded: {succ}")
    print(f"Failed: {fail}")
    print("Sample results (first 20):")
    for r in results[:20]:
        print(r)

if __name__ == "__main__":
    main()
