import requests
from bs4 import BeautifulSoup
import pandas as pd
import time

# List of companies with CIKs
companies = {
    "Apple": "0000320193",
    "Microsoft": "0000789019"
}

# List to store scraped data
filings_data = []

# Base URL template for SEC filings
base_url = "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik}&type={form_type}&count=100"

# Headers with contact info (recommended by SEC)
headers = {
    "User-Agent": "Your Name your.email@example.com"
}

for company, cik in companies.items():
    for form_type in ["10-K", "10-Q"]:
        url = base_url.format(cik=cik, form_type=form_type)
        response = requests.get(url, headers=headers)
        soup = BeautifulSoup(response.text, "html.parser")
        
        # Find the filings table
        table = soup.find("table", class_="tableFile2")
        if not table:
            print(f"No filings table found for {company} ({form_type})")
            continue

        rows = table.find_all("tr")[1:]  # skip header
        for row in rows:
            cols = row.find_all("td")
            if len(cols) >= 4:
                filing_type_text = cols[0].text.strip()
                filing_date = cols[3].text.strip()
                filing_link = "https://www.sec.gov" + cols[1].a['href'] if cols[1].a else None

                filings_data.append({
                    "Company": company,
                    "Form Type": filing_type_text,
                    "Filing Date": filing_date,
                    "Link": filing_link
                })
        
        time.sleep(1)  # Respect SEC rate limits

# Save to CSV
df = pd.DataFrame(filings_data)
df.to_csv("data/filings.csv", index=False)
print(f"Scraping completed. {len(filings_data)} filings saved to data/filings.csv")
