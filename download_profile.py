#!/usr/bin/env python3
"""
Xiaohongshu Profile Video Downloader
Downloads all videos from a profile with proper titles in one automated process

Usage:
    python3 download_profile.py <PROFILE_ID> --cookies <COOKIES_FILE>
    python3 download_profile.py <PROFILE_ID> --cookies-from-browser <BROWSER>

Examples:
    python3 download_profile.py 67ca0634000000000d0097ee --cookies cookies.txt
    python3 download_profile.py 67ca0634000000000d0097ee --cookies-from-browser firefox
    python3 download_profile.py 67ca0634000000000d0097ee --cookies-from-browser chrome
"""
import json
import os
import re
import sys
import time
import requests
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By

try:
    import browser_cookie3
    BROWSER_COOKIE3_AVAILABLE = True
except ImportError:
    BROWSER_COOKIE3_AVAILABLE = False

def load_cookies_from_file(driver, cookie_file):
    """Load cookies from Netscape format file"""
    with open(cookie_file, 'r') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            parts = line.split('\t')
            if len(parts) == 7:
                try:
                    cookie = {
                        'name': parts[5],
                        'value': parts[6],
                        'domain': parts[0],
                        'path': parts[2],
                        'secure': parts[3].upper() == 'TRUE'
                    }
                    if parts[4].isdigit() and int(parts[4]) > 0:
                        cookie['expiry'] = int(parts[4])
                    driver.add_cookie(cookie)
                except:
                    pass

def load_cookies_from_browser(driver, browser_name):
    """Load cookies directly from browser"""
    if not BROWSER_COOKIE3_AVAILABLE:
        print("Error: browser_cookie3 not installed")
        print("Install with: pip install browser-cookie3")
        sys.exit(1)

    print(f"Extracting cookies from {browser_name}...")

    try:
        # Get cookies from browser
        if browser_name.lower() == 'firefox':
            cookies = browser_cookie3.firefox(domain_name='xiaohongshu.com')
        elif browser_name.lower() == 'chrome':
            cookies = browser_cookie3.chrome(domain_name='xiaohongshu.com')
        elif browser_name.lower() == 'chromium':
            cookies = browser_cookie3.chromium(domain_name='xiaohongshu.com')
        elif browser_name.lower() == 'edge':
            cookies = browser_cookie3.edge(domain_name='xiaohongshu.com')
        else:
            print(f"Error: Unsupported browser '{browser_name}'")
            print("Supported browsers: firefox, chrome, chromium, edge")
            sys.exit(1)

        # Add cookies to driver
        count = 0
        for cookie in cookies:
            try:
                cookie_dict = {
                    'name': cookie.name,
                    'value': cookie.value,
                    'domain': cookie.domain,
                    'path': cookie.path,
                    'secure': cookie.secure,
                }
                if cookie.expires:
                    cookie_dict['expiry'] = int(cookie.expires)
                driver.add_cookie(cookie_dict)
                count += 1
            except:
                pass

        print(f"✓ Loaded {count} cookies from {browser_name}")

    except Exception as e:
        print(f"Error loading cookies from {browser_name}: {e}")
        print("\nMake sure:")
        print(f"  1. {browser_name.title()} is installed")
        print(f"  2. You're logged into xiaohongshu.com in {browser_name.title()}")
        print(f"  3. {browser_name.title()} is closed (some browsers lock the cookie database)")
        sys.exit(1)

def sanitize_filename(title):
    """Clean title for use as filename"""
    title = re.sub(r'[<>:"/\\|?*]', '', title)
    title = re.sub(r'\s+', ' ', title)
    title = title.strip()
    if len(title) > 100:
        title = title[:100]
    return title

def extract_video_links(driver):
    """Extract all video links from the current page"""
    video_pattern = r'https://www\.xiaohongshu\.com/user/profile/[^/]+/[^/?]+\?xsec_token=[^&]+&xsec_source=pc_user'

    links = driver.find_elements(By.TAG_NAME, 'a')
    video_links = set()

    for link in links:
        try:
            href = link.get_attribute('href')
            if href and re.match(video_pattern, href):
                video_links.add(href)
        except:
            pass

    return video_links

def scroll_and_extract_all_links(driver, profile_url, max_scrolls=1000):
    """Scroll profile page and extract all video links"""
    print(f"\nNavigating to profile: {profile_url}")
    driver.get(profile_url)
    time.sleep(5)

    print("Scrolling to load all videos...")
    last_height = driver.execute_script("return document.body.scrollHeight")
    no_change_count = 0
    scroll_count = 0
    all_video_links = set()

    while scroll_count < max_scrolls:
        current_links = extract_video_links(driver)
        new_links = current_links - all_video_links

        if new_links:
            all_video_links.update(new_links)
            print(f"  Found {len(new_links)} new links. Total: {len(all_video_links)}")

        driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        scroll_count += 1
        time.sleep(2)

        new_height = driver.execute_script("return document.body.scrollHeight")

        if new_height == last_height:
            no_change_count += 1
            if no_change_count >= 5:
                print("  Reached end of profile")
                break
        else:
            no_change_count = 0
            last_height = new_height

    final_links = extract_video_links(driver)
    all_video_links.update(final_links)

    return sorted(all_video_links)

def extract_title_from_page(driver):
    """Extract video title from the current page"""
    try:
        page_title = driver.title
        if page_title:
            title = page_title.replace(' - 小红书', '').strip()
            title = title.replace('小红书 - ', '').strip()

            if title and title != '小红书' and '沪ICP备' not in title and len(title) > 3:
                return sanitize_filename(title)
        return None
    except:
        return None

def find_video_urls_in_logs(driver):
    """Find .mp4 URLs in browser network logs"""
    logs = driver.get_log('performance')
    video_urls = []

    for entry in logs:
        try:
            log = json.loads(entry['message'])['message']

            if log['method'] == 'Network.responseReceived':
                url = log['params']['response']['url']

                if any(ext in url.lower() for ext in ['.mp4', '.m3u8', '.ts']):
                    if 'xiaohongshu' in url or 'xhscdn' in url:
                        video_urls.append(url)
        except:
            pass

    return video_urls

def download_video(url, output_path):
    """Download video from URL"""
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36',
            'Referer': 'https://www.xiaohongshu.com/',
        }

        response = requests.get(url, headers=headers, stream=True, timeout=60)
        response.raise_for_status()

        with open(output_path, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)

        return True
    except Exception as e:
        if os.path.exists(output_path):
            os.remove(output_path)
        return False

def extract_post_id(link):
    """Extract post ID from link"""
    parts = link.split('/')
    if len(parts) >= 6:
        return parts[-1].split('?')[0]
    return None

def download_all_videos(driver, links, output_dir):
    """Download all videos from the links"""
    downloaded = 0
    skipped = 0
    failed = 0

    for i, link in enumerate(links, 1):
        post_id = extract_post_id(link)
        if not post_id:
            print(f"[{i}/{len(links)}] Invalid link format")
            failed += 1
            continue

        # Check if already downloaded
        existing_files = [f for f in os.listdir(output_dir)
                        if f.endswith(f"[{post_id}].mp4") or f == f"{post_id}.mp4"]
        if existing_files:
            print(f"[{i}/{len(links)}] Already exists: {existing_files[0]}")
            skipped += 1
            continue

        print(f"[{i}/{len(links)}] Processing: {post_id}")

        try:
            # Clear previous logs
            driver.get_log('performance')

            # Navigate to page
            driver.get(link)

            # Extract title (wait a bit for page to load)
            time.sleep(3)
            title = extract_title_from_page(driver)

            # Wait for video to load
            video_urls = []
            for wait_time in [0, 2, 5]:
                if not video_urls:
                    if wait_time > 0:
                        time.sleep(wait_time)
                    video_urls = find_video_urls_in_logs(driver)

            if video_urls:
                # Determine output filename
                if title:
                    filename = f"{title} [{post_id}].mp4"
                    print(f"  Title: {title}")
                else:
                    filename = f"{post_id}.mp4"
                    print(f"  No title found, using ID")

                output_path = os.path.join(output_dir, filename)

                # Try downloading
                success = False
                for video_url in video_urls:
                    if download_video(video_url, output_path):
                        file_size = os.path.getsize(output_path)
                        print(f"  ✓ Downloaded: {file_size / 1024 / 1024:.2f} MB")
                        downloaded += 1
                        success = True
                        break

                if not success:
                    print(f"  ✗ Download failed")
                    failed += 1
            else:
                print(f"  - No video found (likely image post)")
                skipped += 1

        except Exception as e:
            print(f"  ✗ Error: {e}")
            failed += 1

        time.sleep(1)  # Rate limiting

    return downloaded, skipped, failed

def main():
    if len(sys.argv) < 2:
        print("=" * 60)
        print("Xiaohongshu Profile Video Downloader")
        print("=" * 60)
        print("\nUsage:")
        print(f"  {sys.argv[0]} <PROFILE_ID> --cookies <FILE>")
        print(f"  {sys.argv[0]} <PROFILE_ID> --cookies-from-browser <BROWSER>")
        print("\nExamples:")
        print(f"  {sys.argv[0]} 67ca0634000000000d0097ee --cookies cookies.txt")
        print(f"  {sys.argv[0]} 67ca0634000000000d0097ee --cookies-from-browser firefox")
        print(f"  {sys.argv[0]} 67ca0634000000000d0097ee --cookies-from-browser chrome")
        print("\nDescription:")
        print("  Automatically downloads all videos from a Xiaohongshu profile")
        print("  with proper Chinese titles.")
        print("\nArguments:")
        print("  PROFILE_ID               - User's profile ID (24-char hex string)")
        print("  --cookies FILE           - Path to cookies file (Netscape format)")
        print("  --cookies-from-browser   - Extract cookies from browser")
        print("                             (firefox, chrome, chromium, edge)")
        print("\nOptions:")
        print("  -o, --output DIR         - Output directory (default: downloads)")
        print("=" * 60)
        sys.exit(1)

    profile_id = sys.argv[1]
    cookies_file = None
    browser_name = None
    output_dir = "downloads"

    # Parse arguments
    i = 2
    while i < len(sys.argv):
        arg = sys.argv[i]
        if arg == '--cookies':
            if i + 1 >= len(sys.argv):
                print("Error: --cookies requires a file path")
                sys.exit(1)
            cookies_file = sys.argv[i + 1]
            i += 2
        elif arg == '--cookies-from-browser':
            if i + 1 >= len(sys.argv):
                print("Error: --cookies-from-browser requires a browser name")
                sys.exit(1)
            browser_name = sys.argv[i + 1]
            i += 2
        elif arg in ['-o', '--output']:
            if i + 1 >= len(sys.argv):
                print("Error: -o/--output requires a directory path")
                sys.exit(1)
            output_dir = sys.argv[i + 1]
            i += 2
        else:
            print(f"Error: Unknown argument '{arg}'")
            sys.exit(1)

    # Validate that we have cookies from somewhere
    if not cookies_file and not browser_name:
        print("Error: Must provide either --cookies or --cookies-from-browser")
        sys.exit(1)

    if cookies_file and browser_name:
        print("Error: Cannot use both --cookies and --cookies-from-browser")
        sys.exit(1)

    # Validate cookies file exists
    if cookies_file and not os.path.exists(cookies_file):
        print(f"Error: Cookies file '{cookies_file}' not found")
        sys.exit(1)

    if not re.match(r'^[a-f0-9]{24}$', profile_id):
        print(f"Warning: Profile ID '{profile_id}' doesn't match expected format")
        print("Expected: 24-character hex string (e.g., 67ca0634000000000d0097ee)")
        response = input("Continue anyway? (y/n): ")
        if response.lower() != 'y':
            sys.exit(1)

    os.makedirs(output_dir, exist_ok=True)

    profile_url = f"https://www.xiaohongshu.com/user/profile/{profile_id}"

    print("=" * 60)
    print("Xiaohongshu Profile Video Downloader")
    print("=" * 60)
    print(f"Profile ID:   {profile_id}")
    print(f"Profile URL:  {profile_url}")
    if cookies_file:
        print(f"Cookies:      {cookies_file}")
    else:
        print(f"Cookies:      From {browser_name}")
    print(f"Output:       {output_dir}/")
    print("=" * 60)

    # Setup Chrome
    options = Options()
    options.add_argument('--headless=new')
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-dev-shm-usage')
    options.add_argument('--window-size=1920,1080')
    options.add_argument('--user-agent=Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36')
    options.set_capability('goog:loggingPrefs', {'performance': 'ALL'})

    service = Service('/usr/bin/chromedriver')
    driver = webdriver.Chrome(service=service, options=options)

    try:
        # Load cookies
        print("\nLoading cookies...")
        driver.get("https://www.xiaohongshu.com")
        time.sleep(2)

        if cookies_file:
            load_cookies_from_file(driver, cookies_file)
            print("✓ Cookies loaded from file")
        else:
            load_cookies_from_browser(driver, browser_name)

        # Extract all video links
        print("\n" + "=" * 60)
        print("PHASE 1: Extracting Video Links")
        print("=" * 60)
        links = scroll_and_extract_all_links(driver, profile_url)
        print(f"\n✓ Found {len(links)} total video links")

        if not links:
            print("\n❌ No videos found on profile!")
            print("Possible reasons:")
            print("  - Profile is private (need to be logged in)")
            print("  - Profile has no videos")
            print("  - Cookies expired")
            sys.exit(1)

        # Download all videos
        print("\n" + "=" * 60)
        print("PHASE 2: Downloading Videos")
        print("=" * 60)
        downloaded, skipped, failed = download_all_videos(driver, links, output_dir)

        # Summary
        print("\n" + "=" * 60)
        print("DOWNLOAD COMPLETE")
        print("=" * 60)
        print(f"Total videos found:  {len(links)}")
        print(f"Downloaded:          {downloaded}")
        print(f"Skipped (existing):  {skipped}")
        print(f"Failed:              {failed}")
        print(f"Output directory:    {output_dir}/")
        print("=" * 60)

    finally:
        driver.quit()

if __name__ == "__main__":
    main()
