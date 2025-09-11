# 10-K Web Scraper

## Description
The 10-K Web Scraper is a Python project designed to automatically fetch and extract financial filings (10-K reports) from the U.S. Securities and Exchange Commission (SEC) EDGAR database. 

10-K filings are annual reports publicly traded companies must submit to the SEC, containing detailed information about their financial performance, risks, and operations. This project allows users to programmatically access these filings for analysis, research, or data-driven projects in finance and business intelligence.

By scraping and parsing these documents, you can:  
- Analyze company financials over time  
- Extract textual information for natural language processing (NLP) tasks  
- Build dashboards or datasets for investment research  

---

## Features
- Fetches 10-K filings for specific companies using their ticker symbols  
- Parses HTML or plain text content of filings  
- Saves extracted data in structured formats like CSV or JSON  
- Can be extended for bulk downloading or automated monitoring  

---

## Installation
Clone the repository and install dependencies:

```bash
git clone https://github.com/yourusername/10K-WebScraper.git
cd 10K-WebScraper
pip install -r requirements.txt
```
## Usage
Run the scraper for a specific company:
```bash
python scraper.py --ticker AAPL
```
Sample output will be saved in the data/ folder (or as specified in your script).

## Dependencies

- Python 3.x
- requests
- BeautifulSoup4
- pandas
