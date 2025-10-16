# scraper.py
import time
import os
import re
import webbrowser
import platform
from pathlib import Path
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service as ChromeService
from selenium.webdriver.support.ui import Select, WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException
from webdriver_manager.chrome import ChromeDriverManager
from bs4 import BeautifulSoup

_pytesseract = None
_PIL_Image = None

class HybridScraper:
    """
    Selenium-based scraper for the eCourts cause-list UI.
    Optionally uses OCR (tesseract) to suggest CAPTCHAs; user confirmation is still required.
    """

    def __init__(self, max_captcha_attempts=5, headless=True, use_ocr=True):
        self.max_attempts = max_captcha_attempts
        opts = webdriver.ChromeOptions()
        if headless:
            opts.add_argument("--headless=new")
            opts.add_argument("--disable-gpu")
            opts.add_argument("--window-size=1920,1080")
        opts.add_argument("--start-maximized")
        opts.add_experimental_option('excludeSwitches', ['enable-logging'])
        self.driver = webdriver.Chrome(service=ChromeService(ChromeDriverManager().install()), options=opts)

        self.base_root = "https://services.ecourts.gov.in"
        self.cause_list_index = f"{self.base_root}/ecourtindia_v6/?p=cause_list/index"
        Path("data").mkdir(exist_ok=True)

        self.use_ocr = use_ocr
        self.ocr_available = False
        if use_ocr:
            try:
                import pytesseract as _pt
                from PIL import Image as _Image
                global _pytesseract, _PIL_Image
                _pytesseract = _pt
                _PIL_Image = _Image
                tess_cmd = os.environ.get("TESSERACT_CMD") or os.environ.get("TESSERACT_PATH")
                if tess_cmd:
                    try:
                        _pytesseract.pytesseract.tesseract_cmd = tess_cmd
                    except Exception:
                        pass
                try:
                    _pytesseract.get_tesseract_version()
                    self.ocr_available = True
                except Exception:
                    raise RuntimeError("Tesseract binary not found.")
            except Exception:
                print("\nOCR requested but unavailable or misconfigured. Continuing with manual captcha input.\n")
                self.ocr_available = False

    def perform_interactive_selection(self):
        """Interactive selection of state → district → court complex → (optional) court name."""
        try:
            self.driver.get(self.cause_list_index)
            wait = WebDriverWait(self.driver, 25)

            def build_select_options(sel):
                opts = {}
                for opt in sel.options:
                    val = opt.get_attribute("value")
                    is_disabled = opt.get_attribute("disabled") or (not opt.is_enabled())
                    if val and val != "0" and not is_disabled:
                        text = opt.text.strip()
                        opts[text] = val
                return opts

            state_el = wait.until(EC.presence_of_element_located((By.ID, "sess_state_code")))
            state_sel = Select(state_el)
            states = build_select_options(state_sel)
            if not states:
                print("No selectable states found.")
                return None
            state_name, state_val = self._get_user_choice("Please select a state:", states)
            state_sel.select_by_value(state_val)

            wait.until(lambda d: len(Select(d.find_element(By.ID, "sess_dist_code")).options) > 1)
            dist_sel = Select(self.driver.find_element(By.ID, "sess_dist_code"))
            districts = build_select_options(dist_sel)
            if not districts:
                print("No selectable districts found for selected state.")
                return None
            dist_name, dist_val = self._get_user_choice("Please select a district:", districts)
            dist_sel.select_by_value(dist_val)

            wait.until(lambda d: len(Select(d.find_element(By.ID, "court_complex_code")).options) > 1)
            complex_sel = Select(self.driver.find_element(By.ID, "court_complex_code"))
            complexes = build_select_options(complex_sel)
            if not complexes:
                print("No selectable complexes found for selected district.")
                return None
            complex_name, complex_val = self._get_user_choice("Please select a court complex:", complexes)
            complex_sel.select_by_value(complex_val)

            court_name = ""
            try:
                short_wait = WebDriverWait(self.driver, 5)
                def has_court(d):
                    for id_ in ("CL_court_no", "court_code", "court_no"):
                        try:
                            sel = Select(d.find_element(By.ID, id_))
                            for o in sel.options:
                                if o.get_attribute("value") and o.get_attribute("value") != "0" and o.is_enabled():
                                    return True
                        except Exception:
                            continue
                    return False
                short_wait.until(has_court)
                for id_ in ("CL_court_no", "court_code", "court_no"):
                    try:
                        sel = Select(self.driver.find_element(By.ID, id_))
                        courts = {}
                        for opt in sel.options:
                            val = opt.get_attribute("value")
                            if val and val != "0" and opt.is_enabled():
                                courts[opt.text.strip()] = val
                        if courts:
                            court_name, court_val = self._get_user_choice("Please select a Court Name (Judge/Room):", courts)
                            sel.select_by_value(court_val)
                            break
                    except Exception:
                        continue
            except TimeoutException:
                print("Court Name selection not required/populated for this complex. Proceeding.")

            print("Selections complete.")
            return {"state_name": state_name, "dist_name": dist_name, "complex_name": complex_name, "court_name": court_name}
        except Exception as e:
            print("Error during interactive selection:", e)
            return None

    def get_cause_list_with_retries(self, target_date, case_type):
        """
        Submit request with captcha retry loop. Returns list of cases, [] for 'no records',
        or None on unrecoverable error.
        """
        cicri_map = {"civil": "civ", "criminal": "cri", "civ": "civ", "cri": "cri"}
        cicri_value = cicri_map.get(case_type.lower(), "civ")

        for attempt in range(1, self.max_attempts + 1):
            print(f"\n--- Attempt {attempt} / {self.max_attempts} ---")
            try:
                try:
                    date_el = WebDriverWait(self.driver, 5).until(EC.presence_of_element_located((By.ID, "causelist_date")))
                    self.driver.execute_script("arguments[0].value = arguments[1];", date_el, target_date)
                except Exception:
                    try:
                        self.driver.execute_script(
                            "var el=document.querySelector('input[name=\"causelist_date\"]'); if(el) el.value = arguments[0];",
                            target_date
                        )
                    except Exception:
                        print("Warning: could not set date via known selectors; continuing.")

                self._remove_validation_modal()

                try:
                    img = self.driver.find_element(By.ID, "captcha_image")
                    img_path = "captcha.png"
                    img.screenshot(img_path)
                    print("Saved captcha image to", img_path)
                except Exception:
                    print("Could not screenshot captcha element; refreshing page and retrying.")
                    try:
                        self.driver.refresh()
                        time.sleep(1)
                        img = self.driver.find_element(By.ID, "captcha_image")
                        img_path = "captcha.png"
                        img.screenshot(img_path)
                        print("Saved captcha image to", img_path)
                    except Exception as e_img:
                        print("Failed to locate/save captcha image:", e_img)
                        return None

                self._open_file_for_user(img_path)

                captcha_text = None
                if getattr(self, "ocr_available", False):
                    try:
                        suggestion = self._get_captcha_text(img_path) or ""
                        if suggestion:
                            print("OCR suggestion:", repr(suggestion))
                            user_input = input("Press Enter to accept, type correction, or 'r' to refresh captcha: ").strip()
                            if user_input.lower() == "r":
                                self._refresh_captcha()
                                continue
                            elif user_input == "":
                                captcha_text = suggestion
                            else:
                                captcha_text = user_input
                        else:
                            print("OCR produced no reliable text. Please enter captcha manually.")
                            captcha_text = input("Enter CAPTCHA text (captcha.png): ").strip()
                    except Exception:
                        print("OCR attempt failed; falling back to manual input.")
                        captcha_text = input("Enter CAPTCHA text (captcha.png): ").strip()
                else:
                    captcha_text = input("Enter CAPTCHA text (captcha.png): ").strip()

                if not captcha_text:
                    print("No captcha entered — refreshing captcha and retrying.")
                    self._refresh_captcha()
                    continue

                try:
                    self.driver.execute_script("document.getElementById('cause_list_captcha_code').value = arguments[0];", captcha_text)
                except Exception:
                    try:
                        self.driver.execute_script(
                            "var el=document.querySelector('input[name=\"cause_list_captcha_code\"]'); if(el) el.value = arguments[0];",
                            captcha_text
                        )
                    except Exception:
                        print("Warning: unable to set captcha field directly; continuing.")

                try:
                    self.driver.execute_script(f"submit_causelist('{cicri_value}');")
                except Exception:
                    try:
                        btn_xpath = f"//button[contains(@onclick, \"submit_causelist('{cicri_value}')\") or contains(translate(text(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), '{('civil' if cicri_value=='civ' else 'criminal')}')]"
                        btn = self.driver.find_element(By.XPATH, btn_xpath)
                        self.driver.execute_script("arguments[0].click();", btn)
                    except Exception as exbtn:
                        print("Could not invoke submit via JS or click button:", exbtn)
                        return None

                total_wait_seconds = 12.0
                poll_interval = 1.0
                elapsed = 0.0
                table_found = False
                no_records_confirmed = False
                last_snapshot = None

                time.sleep(0.8)
                elapsed += 0.8

                while elapsed < total_wait_seconds:
                    page_src = self.driver.page_source
                    last_snapshot = page_src

                    try:
                        if self.driver.find_elements(By.ID, "dispTable"):
                            table_found = True
                            break
                    except Exception:
                        pass

                    if self._page_indicates_no_records(page_src):
                        time.sleep(poll_interval)
                        elapsed += poll_interval
                        page_src_2 = self.driver.page_source
                        if self._page_indicates_no_records(page_src_2) and (not self.driver.find_elements(By.ID, "dispTable")):
                            no_records_confirmed = True
                            last_snapshot = page_src_2
                            break
                    time.sleep(poll_interval)
                    elapsed += poll_interval

                if no_records_confirmed:
                    print("Detected server message: no records found for this selection/date (confirmed).")
                    return []

                if not table_found:
                    try:
                        short_wait = WebDriverWait(self.driver, 8)
                        short_wait.until(EC.presence_of_element_located((By.ID, "dispTable")))
                        table_found = True
                    except TimeoutException:
                        page_full = self.driver.page_source
                        if self._page_indicates_no_records(page_full):
                            return []
                        page_low = page_full.lower()
                        if "invalid captcha" in page_low or ("invalid" in page_low and "captcha" in page_low):
                            print("Server/page indicates invalid captcha. Will refresh and retry.")
                            self._refresh_captcha()
                            continue
                        print("Timed out waiting for results; unknown page state. Aborting this attempt.")
                        return None

                try:
                    container = self.driver.find_element(By.ID, "showList")
                    html = container.get_attribute("innerHTML")
                except Exception:
                    html = self.driver.page_source

                parsed = self._parse_html_data(html)
                print(f"Success — parsed {len(parsed)} rows.")
                return parsed

            except Exception as e:
                print("Exception during attempt:", e)
                try:
                    self._remove_validation_modal()
                except Exception:
                    pass
                try:
                    self._refresh_captcha()
                except Exception:
                    pass
                time.sleep(1 + attempt)
                continue

        print("Exceeded maximum captcha attempts.")
        return None

    def _page_indicates_no_records(self, page_text):
        if not page_text:
            return False
        text = page_text.lower()
        patterns = [
            r"record not found", r"no record found", r"no records found",
            r"no record(s)? found", r"no records available", r"no records",
            r"record not available", r"no result found"
        ]
        for p in patterns:
            if re.search(p, text):
                return True
        return False

    def _refresh_captcha(self):
        try:
            self.driver.execute_script("if(typeof refreshCaptcha === 'function'){ refreshCaptcha(); }")
        except Exception:
            try:
                a = self.driver.find_element(By.CSS_SELECTOR, "a[title='Refresh Image']")
                self.driver.execute_script("arguments[0].click();", a)
            except Exception:
                try:
                    self.driver.refresh()
                except Exception:
                    pass
        time.sleep(0.8)

    def _remove_validation_modal(self):
        try:
            self.driver.execute_script("var m=document.getElementById('validateError'); if(m){ m.remove(); }")
        except Exception:
            pass

    def _open_file_for_user(self, path):
        try:
            full = os.path.abspath(path)
            if platform.system() == "Windows":
                os.startfile(full)
            elif platform.system() == "Darwin":
                os.system(f"open {full!s}")
            else:
                webbrowser.open("file://" + full)
        except Exception:
            pass

    def _get_user_choice(self, prompt, options_dict):
        print(f"\n{prompt}")
        keys = list(options_dict.keys())
        for i, k in enumerate(keys, 1):
            print(f"  {i}: {k}")
        while True:
            try:
                idx = int(input("Enter number: ").strip()) - 1
                if 0 <= idx < len(keys):
                    return keys[idx], options_dict[keys[idx]]
                else:
                    print("Invalid choice.")
            except Exception:
                print("Enter a valid number.")

    def _parse_html_data(self, html_content):
        soup = BeautifulSoup(html_content, 'lxml')
        table = soup.find('table', {'id': 'dispTable'})
        if not table:
            return []
        results = []
        tbody = table.find('tbody') or table
        current_category = "General"
        for tr in tbody.find_all('tr', recursive=False):
            cat_td = tr.find('td', attrs={'colspan': True})
            if cat_td and len(tr.find_all('td')) == 1:
                current_category = cat_td.get_text(" ", strip=True)
                continue
            tds = tr.find_all('td')
            if not tds:
                continue
            if len(tds) >= 4:
                sr = tds[0].get_text(" ", strip=True)
                cases_col = tds[1]
                a = cases_col.find('a')
                onclick = a['onclick'] if a and a.has_attr('onclick') else None
                case_text = cases_col.get_text(" ", strip=True).replace("View", "", 1).strip()
                party = tds[2].get_text(" ", strip=True)
                advocate = tds[3].get_text(" ", strip=True)
                results.append({
                    "Category": current_category,
                    "Sr No": sr,
                    "Cases": case_text,
                    "OnClick": onclick,
                    "Party Name": party,
                    "Advocate": advocate
                })
            else:
                results.append({"Category": current_category, "RowText": tr.get_text(" ", strip=True)})
        return results

    def _get_captcha_text(self, img_path):
        global _pytesseract, _PIL_Image
        if not self.ocr_available or _pytesseract is None or _PIL_Image is None:
            return ""
        try:
            img = _PIL_Image.open(img_path)
            img = img.convert("L")
            w, h = img.size
            if w < 200:
                try:
                    resample = _PIL_Image.Resampling.LANCZOS
                except Exception:
                    resample = _PIL_Image.ANTIALIAS if hasattr(_PIL_Image, "ANTIALIAS") else _PIL_Image.BICUBIC
                img = img.resize((int(w * 2), int(h * 2)), resample)
            try:
                from PIL import ImageOps
                img = ImageOps.autocontrast(img)
            except Exception:
                pass
            img = img.point(lambda p: 255 if p > 140 else 0)
            raw = _pytesseract.image_to_string(img, config="--psm 7 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789")
            if not raw:
                raw = _pytesseract.image_to_string(img, config="--psm 8 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789")
            if not raw:
                return ""
            suggestion = re.sub(r'[^A-Za-z0-9]', '', raw).strip()
            return suggestion
        except Exception as e:
            print("Error during OCR:", e)
            return ""

    def close(self):
        try:
            self.driver.quit()
        except Exception:
            pass
        try:
            if os.path.exists("captcha.png"):
                os.remove("captcha.png")
        except Exception:
            pass
