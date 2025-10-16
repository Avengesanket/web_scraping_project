# web_scraping_project
eCourts Cause List Scraper — Quick Start
A small CLI tool that scrapes eCourts cause lists (by date and case type) and saves results as JSON and PDF.

# Prerequisites
- Python 3.8+ installed and on PATH.
- Google Chrome installed (ChromeDriver is handled automatically via webdriver_manager).  
(Optional) Tesseract OCR if you want automated CAPTCHA suggestions:  
Download from: https://github.com/UB-Mannheim/tesseract/wiki  
- If installed in a non-system location, set environment variable TESSERACT_CMD (see below).

# Setup (Windows / macOS / Linux)
- Clone or download the project and open a terminal in the project folder.
- Create virtual environment:
```
python -m venv venv  
```  
- Activate the virtual environment:  

Windows:  
```  
.\venv\Scripts\activate  
```  
macOS / Linux:  
```  
source venv/bin/activate  
```  
- If the virtualenv creation/activation fails due to permissions:  

- Run your terminal or IDE as Administrator (Windows)  
- Then re-run the python -m venv venv and activation commands.  

# Upgrade pip (recommended) and install dependencies:  
```  
python -m pip install --upgrade pip  
pip install selenium webdriver-manager beautifulsoup4 lxml requests fpdf pillow pytesseract  
```  

# Tesseract OCR (optional)  

- Download and install Tesseract from:  
https://github.com/UB-Mannheim/tesseract/wiki  

- If installed at custom path, set environment variable before running the script:  
Windows (PowerShell) Within the IDE terminal:
```  
$env:TESSERACT_CMD="C:\Program Files\Tesseract-OCR\tesseract.exe"
```  

macOS / Linux (bash) Within the IDE terminal:  
```
export TESSERACT_CMD="/usr/local/bin/tesseract"
```  

# How to run (required arguments)
--date, --case-type, and --output are required.  
```  
python main.py --date <DATE> --case-type <civil|criminal> --output <OUTPUT_PDF_OR_PATH> [--attempts N] [--no-headless]
```  

# Examples  
- Specific date, civil, save to PDF  
```  
python main.py --date 16-10-2025 --case-type civil --output data/pune_16-10-2025.pdf
```  

- To view help (and usage examples shown when argument error happens):
```  
python main.py --help
```  

# Behavior & outputs

- JSON: always saved into data/ as cause_<complex>_<date>.json.
- PDF: saved at the path you pass with --output. If pdf_generator.py is present, a clean PDF is produced.

- If the website indicates No Records for your selection/date, the program:
- Saves an empty JSON (with meta),
- STILL generates a PDF that explicitly says "No Records Found".
- CAPTCHA: The program will prompt you to enter the CAPTCHA. If OCR is available it will suggest text (you must confirm/edit).

# Troubleshooting

- Virtualenv/permissions: Run terminal/IDE as Administrator (Windows) or use elevated privileges, then recreate the venv.
- Chromedriver errors: Chrome must be installed. webdriver_manager should download the matching driver automatically. If Chrome is very old/new, update Chrome browser.
- Tesseract not working: Ensure Tesseract binary is installed and TESSERACT_CMD is set to the full executable path. Restart the terminal after setting setx or $env.
- If scraping fails repeatedly: Try --no-headless to watch the browser and confirm selections/CAPTCHA flow.
