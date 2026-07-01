"""
cli.py — terminal usage.

    python cli.py "coffee shops in Lahore" --max-results 40
    python cli.py "dentists near me" -o dentists.xlsx --headless false
"""

import argparse
import re

from core import scrape_google_maps, save_to_excel


def cli_event_printer(event, data):
    if event == "status":
        print(data)
    elif event == "progress":
        print(f"  -> [{data['current']}/{data['total']}] scraping...")
    elif event == "record":
        print(f"  -> got: {data.get('name')}")


def main():
    parser = argparse.ArgumentParser(description="Scrape Google Maps listings to Excel.")
    parser.add_argument("query", help='Search query, e.g. "coffee shops in Lahore"')
    parser.add_argument("-o", "--output", default=None, help="Output .xlsx path")
    parser.add_argument("--max-results", type=int, default=30, help="Max listings to scrape")
    parser.add_argument("--headless", default="true", choices=["true", "false"],
                         help="Run browser headless (true/false)")
    args = parser.parse_args()

    output_path = args.output or f"{re.sub(r'[^a-zA-Z0-9]+', '_', args.query).strip('_')}.xlsx"

    records = scrape_google_maps(
        query=args.query,
        max_results=args.max_results,
        headless=(args.headless.lower() == "true"),
        on_event=cli_event_printer,
    )
    save_to_excel(records, output_path)
    print(f"Saved {len(records)} records to {output_path}")


if __name__ == "__main__":
    main()
