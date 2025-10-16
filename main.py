# main.py
"""
Command-line entry for eCourts Cause List Scraper.
Scrapes cause lists from eCourts, saves JSON and PDF reports.

Examples:
  python main.py --date 16-10-2025 --case-type civil --output data/cause_16-10-2025.pdf
  python main.py --date today --case-type criminal --output out.json
  python main.py --date tomorrow --case-type civil --output out.pdf --attempts 8 --no-headless

Date format: DD-MM-YYYY or 'today' / 'tomorrow'
"""
import argparse
import json
import os
import sys
from datetime import date, timedelta
from scraper import HybridScraper

try:
    from pdf_generator import save_as_pdf
    HAVE_PDF = True
except Exception:
    HAVE_PDF = False

EXAMPLES = """
Examples:
  python main.py --date 16-10-2025 --case-type civil --output data/cause_16-10-2025.pdf
  python main.py --date today --case-type criminal --output out.json
  python main.py --date tomorrow --case-type civil --output out.pdf --attempts 8 --no-headless

Date format: DD-MM-YYYY or 'today' / 'tomorrow'
"""

class CustomArgParser(argparse.ArgumentParser):
    def format_help(self):
        help_text = super().format_help()
        return f"{help_text}\n{EXAMPLES}"

    def error(self, message):
        sys.stdout.write(f"error: {message}\n\n")
        self.print_help()
        sys.exit(2)

def validate_date(s):
    if s.lower() in ("today", "tomorrow"):
        return s.lower()
    parts = s.split("-")
    if len(parts) != 3:
        raise argparse.ArgumentTypeError("Date must be 'today', 'tomorrow' or DD-MM-YYYY")
    dd, mm, yyyy = parts
    try:
        dd_i = int(dd); mm_i = int(mm); yy_i = int(yyyy)
    except ValueError:
        raise argparse.ArgumentTypeError("Date must be numeric DD-MM-YYYY")
    if not (1 <= dd_i <= 31 and 1 <= mm_i <= 12 and 1900 <= yy_i <= 9999):
        raise argparse.ArgumentTypeError("Invalid date components")
    return s

def main():
    parser = CustomArgParser(description="Selenium-based cause list scraper")
    parser.set_defaults(headless=True)
    parser.add_argument("--date", required=True, type=validate_date,
                        help="DD-MM-YYYY or 'today'/'tomorrow' (required)")
    parser.add_argument("--case-type", required=True, choices=['civil', 'criminal'],
                        help="Which cause list to request (civil or criminal) (required)")
    parser.add_argument("--output", required=True,
                        help="Output filename (PDF if pdf_generator present; JSON always saved under data/). (required)")
    parser.add_argument("--attempts", type=int, default=5, help="Max captcha attempts (default: 5)")
    parser.add_argument("--no-headless", dest="headless", action="store_false",
                        help="Run with visible browser (override default headless)")

    args = parser.parse_args()

    if args.date.lower() == "today":
        target_date = date.today().strftime("%d-%m-%Y")
    elif args.date.lower() == "tomorrow":
        target_date = (date.today() + timedelta(days=1)).strftime("%d-%m-%Y")
    else:
        target_date = args.date

    scraper = HybridScraper(max_captcha_attempts=args.attempts, headless=args.headless, use_ocr=True)
    try:
        selection = scraper.perform_interactive_selection()
        if not selection:
            print("Selection failed — exiting.")
            return

        cases = scraper.get_cause_list_with_retries(target_date, args.case_type)
        if cases is None:
            print("Failed to fetch cause list due to repeated errors.")
            return

        safe = f"{selection['complex_name'].replace('/','_').replace(' ','_')}_{target_date.replace('-','_')}"
        os.makedirs("data", exist_ok=True)
        json_path = os.path.join("data", f"cause_{safe}.json")

        output_data = {
            "meta": {
                "state": selection['state_name'],
                "district": selection['dist_name'],
                "complex": selection['complex_name'],
                "court": selection.get('court_name', ''),
                "date": target_date,
                "case_type": args.case_type
            },
            "cases": cases
        }

        with open(json_path, "w", encoding="utf-8") as fh:
            json.dump(output_data, fh, ensure_ascii=False, indent=2)
        print("Saved JSON to", json_path)

        if not cases:
            print("\n=== No records found ===")
            print(f"No cause list records were found for '{selection['complex_name']}'")
            print(f"Date: {target_date}   Case type: {args.case_type}")

        if HAVE_PDF:
            full_court_name = output_data["meta"].get("complex", "")
            specific_court = output_data["meta"].get("court", "")
            if specific_court:
                full_court_name += f" ({specific_court})"

            court_info = {
                "court": full_court_name,
                "district": output_data["meta"].get("district",""),
                "state": output_data["meta"].get("state",""),
                "date": output_data["meta"].get("date",""),
                "case_type": output_data["meta"].get("case_type","")
            }
            save_as_pdf(cases, args.output, court_info)
            print("Saved PDF to", args.output)
        else:
            print("pdf_generator not present — JSON saved. If you want a PDF, add pdf_generator.py and re-run.")
    finally:
        print("Cleaning up.")
        scraper.close()

if __name__ == "__main__":
    main()
