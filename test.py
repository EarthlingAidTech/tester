#!/usr/bin/env python3
"""
Selenium Stress Testing Tool for Exam Systems
Automates concurrent user sessions to test system load and performance.
"""

import argparse
import time
import traceback
import tempfile
import os
import sys
from datetime import datetime
from typing import Dict, List, Optional, Any
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.common.exceptions import WebDriverException, TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from pymongo import MongoClient
import shutil


# ============================================================================
# ANSI Color Codes for Terminal Output
# ============================================================================
class Colors:
    """ANSI color codes for terminal output"""
    HEADER = '\033[95m'
    OKBLUE = '\033[94m'
    OKCYAN = '\033[96m'
    OKGREEN = '\033[92m'
    WARNING = '\033[93m'
    FAIL = '\033[91m'
    ENDC = '\033[0m'
    BOLD = '\033[1m'
    UNDERLINE = '\033[4m'

    @staticmethod
    def disable():
        """Disable colors (for non-TTY environments)"""
        Colors.HEADER = ''
        Colors.OKBLUE = ''
        Colors.OKCYAN = ''
        Colors.OKGREEN = ''
        Colors.WARNING = ''
        Colors.FAIL = ''
        Colors.ENDC = ''
        Colors.BOLD = ''
        Colors.UNDERLINE = ''


# ============================================================================
# Configuration
# ============================================================================
SELECTORS = {
    "login_path": "/authenticate/login",
    "username_field_name": "email",
    "password_field_name": "password",
    "login_button_css": "button[type='submit']",
    "dashboard_path": "/dashboard",
    "start_exam_css": "button#start-exam"
}


@dataclass
class TestOptions:
    """Configuration options for stress testing"""
    mongo_uri: str
    db_name: str
    user_collection: str
    base_url: str
    concurrency: int
    duration: int
    test_password: str
    limit: int
    page_timeout: int
    post_login_wait: int
    reload_interval: int
    headless: bool


# ============================================================================
# Utility Functions
# ============================================================================
def log(level: str, user: str, message: str) -> None:
    """
    Print formatted log message with timestamp and color coding.

    Args:
        level: Log level (INFO, SUCCESS, ERROR, WARNING)
        user: User identifier
        message: Log message
    """
    timestamp = datetime.now().strftime("%H:%M:%S")

    level_colors = {
        "INFO": Colors.OKCYAN,
        "SUCCESS": Colors.OKGREEN,
        "ERROR": Colors.FAIL,
        "WARNING": Colors.WARNING,
        "HEADER": Colors.HEADER
    }

    color = level_colors.get(level, Colors.ENDC)
    prefix = f"[{timestamp}]"

    if user:
        print(f"{Colors.BOLD}{prefix}{Colors.ENDC} {color}[{level}]{Colors.ENDC} {user}: {message}")
    else:
        print(f"{Colors.BOLD}{prefix}{Colors.ENDC} {color}[{level}]{Colors.ENDC} {message}")


def print_banner(text: str) -> None:
    """Print a formatted banner"""
    width = 80
    print(f"\n{Colors.HEADER}{Colors.BOLD}{'=' * width}")
    print(f"{text.center(width)}")
    print(f"{'=' * width}{Colors.ENDC}\n")


def print_progress_bar(current: int, total: int, prefix: str = "Progress") -> None:
    """Print a simple progress indicator"""
    percentage = (current / total) * 100 if total > 0 else 0
    filled = int(percentage / 2)
    bar = '█' * filled + '░' * (50 - filled)
    print(f"\r{prefix}: |{bar}| {percentage:.1f}% ({current}/{total})", end='', flush=True)


def find_chromedriver() -> Optional[str]:
    """
    Locate chromedriver executable in common paths.

    Returns:
        Path to chromedriver or None if not found
    """
    path = shutil.which("chromedriver")
    if path:
        return path

    candidates = [
        "/usr/local/bin/chromedriver",
        "/opt/homebrew/bin/chromedriver",
        "/usr/bin/chromedriver"
    ]

    for candidate in candidates:
        if os.path.exists(candidate):
            return candidate

    return None


# ============================================================================
# Database Operations
# ============================================================================
def get_users_from_mongo(mongo_uri: str, db_name: str, collection_name: str, limit: int) -> List[Dict[str, Any]]:
    """
    Fetch test users from MongoDB.

    Args:
        mongo_uri: MongoDB connection string
        db_name: Database name
        collection_name: Collection name
        limit: Maximum number of users to fetch

    Returns:
        List of user documents
    """
    log("INFO", "", f"Connecting to MongoDB database '{db_name}'...")

    client = MongoClient(mongo_uri)
    db = client[db_name]
    collection = db[collection_name]

    query = {"usertype": "student", "userallowed": True, "Semester": 4}
    projection = {"email": 1, "_id": 1, "Semester": 1}

    docs = list(collection.find(query, projection).limit(limit))
    client.close()

    log("SUCCESS", "", f"Retrieved {len(docs)} users from database")
    return docs


# ============================================================================
# Selenium Test Execution
# ============================================================================
def simulate_user_task(user_doc: Dict[str, Any], opts: TestOptions, index: int) -> Dict[str, Any]:
    """
    Simulate a single user's exam session.

    Args:
        user_doc: User document from MongoDB
        opts: Test configuration options
        index: User index for window positioning

    Returns:
        Dictionary with test results
    """
    email = user_doc.get("email") or user_doc.get("username") or f"user_{index}@missing"
    password = opts.test_password
    base_url = opts.base_url.rstrip("/")

    chrome_path = find_chromedriver()
    if not chrome_path:
        log("ERROR", email, "chromedriver not found on PATH")
        return {"user": email, "success": False, "error": "chromedriver-not-found"}

    # Create isolated profile directory
    profile_dir = os.path.join(tempfile.gettempdir(), f"selenium_profile_{os.getpid()}_{index}")
    os.makedirs(profile_dir, exist_ok=True)

    # Configure Chrome options
    options = Options()
    if opts.headless:
        options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument(f"--user-data-dir={profile_dir}")

    # Position windows in a grid layout
    x_pos = 20 + (index % 5) * 420
    y_pos = 20 + (index // 5) * 50
    options.add_argument(f"--window-size=1200,900")
    options.add_argument(f"--window-position={x_pos},{y_pos}")

    service = Service(chrome_path)
    driver = None

    try:
        driver = webdriver.Chrome(service=service, options=options)
        driver.set_page_load_timeout(opts.page_timeout)

        # ===== Login Phase =====
        login_url = base_url + SELECTORS["login_path"]
        log("INFO", email, "Navigating to login page...")
        driver.get(login_url)

        # Fill credentials
        user_field = driver.find_element(By.NAME, SELECTORS["username_field_name"])
        pass_field = driver.find_element(By.NAME, SELECTORS["password_field_name"])
        user_field.clear()
        user_field.send_keys(email)
        pass_field.clear()
        pass_field.send_keys(password)

        # Submit login
        try:
            login_button = driver.find_element(By.CSS_SELECTOR, SELECTORS["login_button_css"])
            login_button.click()
        except Exception:
            pass_field.send_keys("\n")

        time.sleep(opts.post_login_wait)
        log("SUCCESS", email, "Login successful")

        # Wait before starting exam flow
        log("INFO", email, "Waiting 15s before exam flow...")
        time.sleep(15)

        # ===== Exam Flow =====
        # 1. Click first "Start Test" button on dashboard
        log("INFO", email, "Clicking first Start Test button...")
        first_btn = driver.find_element(By.CSS_SELECTOR, ".start-test-btn")
        first_btn.click()

        # 2. Wait for new tab and switch to it
        WebDriverWait(driver, 10).until(lambda d: len(d.window_handles) > 1)
        driver.switch_to.window(driver.window_handles[-1])
        log("INFO", email, "Switched to exam tab")

        # 3. Click second "Start Exam" button in new tab
        try:
            second_btn = WebDriverWait(driver, 30).until(
                EC.element_to_be_clickable((By.ID, "startExamButton"))
            )
            second_btn.click()
            log("SUCCESS", email, "Exam started")
        except TimeoutException:
            log("ERROR", email, "startExamButton not found after 30s timeout")
            raise

        # 4. Wait for exam duration (1 minute)
        log("INFO", email, "Taking exam (60s)...")
        time.sleep(60)

        # 5. Submit exam
        submit_btn = driver.find_element(By.ID, "submitExam")
        submit_btn.click()
        log("SUCCESS", email, "Exam submitted")
        time.sleep(10)

        # 6. Navigate to profile page
        profile_url = base_url + "/profile"
        driver.get(profile_url)
        log("INFO", email, "Viewing profile page (10s)...")
        time.sleep(10)

        log("SUCCESS", email, "Session completed successfully")
        return {"user": email, "success": True, "error": None}

    except Exception as e:
        tb = traceback.format_exc()
        log("ERROR", email, f"Exception occurred: {str(e)}")
        if "--verbose" in sys.argv:
            print(f"{Colors.FAIL}{tb}{Colors.ENDC}")
        return {"user": email, "success": False, "error": str(e)}

    finally:
        try:
            if driver:
                driver.quit()
        except Exception:
            pass


# ============================================================================
# Main Execution
# ============================================================================
def print_summary(results: List[Dict[str, Any]]) -> None:
    """Print formatted test summary"""
    print_banner("TEST SUMMARY")

    total = len(results)
    succeeded = sum(1 for r in results if r["success"])
    failed = total - succeeded
    success_rate = (succeeded / total * 100) if total > 0 else 0

    print(f"{Colors.BOLD}Total Sessions:{Colors.ENDC}    {total}")
    print(f"{Colors.OKGREEN}{Colors.BOLD}✓ Succeeded:{Colors.ENDC}      {succeeded}")
    print(f"{Colors.FAIL}{Colors.BOLD}✗ Failed:{Colors.ENDC}         {failed}")
    print(f"{Colors.BOLD}Success Rate:{Colors.ENDC}     {success_rate:.1f}%\n")

    if failed > 0:
        print(f"{Colors.WARNING}{Colors.BOLD}Failed Sessions:{Colors.ENDC}")
        for r in results:
            if not r["success"]:
                print(f"  {Colors.FAIL}✗{Colors.ENDC} {r['user']}: {r['error']}")
        print()


def main():
    """Main entry point for stress testing application"""
    parser = argparse.ArgumentParser(
        description="Selenium Stress Testing Tool for Exam Systems",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --concurrency 10 --limit 10
  %(prog)s --headless --concurrency 50 --duration 120
  %(prog)s --base-url https://example.com --test-password mypass
        """
    )

    # MongoDB options
    parser.add_argument("--mongo-uri",
                       default="mongodb+srv://earthlingaidtech:prep@cluster0.zsi3qjh.mongodb.net/bmsitdb?retryWrites=true&w=majority",
                       help="MongoDB URI")
    parser.add_argument("--db", default="bmsitdb",
                       help="MongoDB database name")
    parser.add_argument("--user-collection", default="users",
                       help="User collection name")

    # Application options
    parser.add_argument("--base-url", default='http://172.16.5.242:3000/',
                       help="Base URL of the application")
    parser.add_argument("--test-password", default="11111111",
                       help="Password for test accounts")

    # Test execution options
    parser.add_argument("--concurrency", type=int, default=55,
                       help="Number of parallel browser sessions")
    parser.add_argument("--limit", type=int, default=55,
                       help="Maximum number of users to fetch from database")
    parser.add_argument("--duration", type=int, default=60,
                       help="Session duration in seconds")

    # Timing options
    parser.add_argument("--page-timeout", type=int, default=30,
                       help="Page load timeout in seconds")
    parser.add_argument("--post-login-wait", type=int, default=3,
                       help="Wait time after login in seconds")
    parser.add_argument("--reload-interval", type=int, default=4,
                       help="Interval between page reloads in seconds")

    # Display options
    parser.add_argument("--headless", action="store_true",
                       help="Run browsers in headless mode")
    parser.add_argument("--no-color", action="store_true",
                       help="Disable colored output")
    parser.add_argument("--verbose", action="store_true",
                       help="Show detailed error tracebacks")

    args = parser.parse_args()

    # Disable colors if requested or not a TTY
    if args.no_color or not sys.stdout.isatty():
        Colors.disable()

    # Print welcome banner
    print_banner("SELENIUM STRESS TESTING TOOL")

    # Create options object
    opts = TestOptions(
        mongo_uri=args.mongo_uri,
        db_name=args.db,
        user_collection=args.user_collection,
        base_url=args.base_url,
        concurrency=args.concurrency,
        duration=args.duration,
        test_password=args.test_password,
        limit=args.limit if args.limit and args.limit > 0 else args.concurrency,
        page_timeout=args.page_timeout,
        post_login_wait=args.post_login_wait,
        reload_interval=args.reload_interval,
        headless=args.headless
    )

    # Fetch users from database
    users = get_users_from_mongo(opts.mongo_uri, opts.db_name, opts.user_collection, opts.limit)
    if not users:
        log("ERROR", "", "No users found. Check MongoDB connection and query criteria.")
        sys.exit(1)

    total_to_launch = min(opts.concurrency, len(users))
    log("INFO", "", f"Launching {total_to_launch} concurrent sessions...")

    print(f"\n{Colors.BOLD}Configuration:{Colors.ENDC}")
    print(f"  Base URL:      {opts.base_url}")
    print(f"  Concurrency:   {total_to_launch}")
    print(f"  Headless Mode: {'Yes' if opts.headless else 'No'}")
    print()

    # Execute tests with thread pool
    results = []
    completed = 0

    with ThreadPoolExecutor(max_workers=total_to_launch) as executor:
        futures = []
        for i, user in enumerate(users[:total_to_launch]):
            future = executor.submit(simulate_user_task, user, opts, i)
            futures.append(future)

        # Process results as they complete
        for future in as_completed(futures):
            try:
                result = future.result()
            except Exception as e:
                result = {"user": "<unknown>", "success": False, "error": str(e)}

            results.append(result)
            completed += 1
            print_progress_bar(completed, total_to_launch, "Overall Progress")

    print("\n")  # New line after progress bar

    # Print summary
    print_summary(results)

    # Exit with appropriate code
    failed_count = sum(1 for r in results if not r["success"])
    sys.exit(0 if failed_count == 0 else 1)


if __name__ == "__main__":
    main()
