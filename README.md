# Rhode Beauty Budget Finder

A Python desktop application that helps users discover Rhode skincare products based on their budget.

The application collects product information from the Rhode website, displays product prices and images, and filters products according to the user's selected budget.

## Features

- Live product data collection using Selenium
- Automatic product price extraction
- Product image downloading and display
- Budget-based product filtering
- EUR and USD currency support
- Currency conversion using the European Central Bank reference rate
- Product recommendations up to €15 above the selected budget
- Direct links to product pages
- Responsive scrollable product catalog
- Background loading for improved user experience
- Minimal and modern graphical interface

## Technologies Used

- Python 3
- Tkinter
- Selenium
- Pillow (PIL)
- XML parsing
- Threading
- European Central Bank Exchange Rate Data

## Requirements

- Python 3
- Google Chrome
- An active internet connection

## Installation

1. Download or clone this repository.
2. Install the required Python packages:

```bash
pip install -r requirements.txt
```

3. Make sure Google Chrome is installed on your computer.

## How to Run

Run the following command in the project directory:

```bash
python rhode.py
```

The application automatically loads product information, images, and the latest available EUR/USD reference exchange rate.

## How It Works

Users enter their budget and select EUR or USD as their preferred currency.

The application converts the entered budget to EUR when necessary and compares it with product prices collected from the Rhode skincare collection.

Products within the selected budget are displayed alongside products costing up to €15 more.

Users can view individual product pages directly from the application.

## Important Notes

- An active internet connection is required.
- Product availability and prices may change.
- Product information is collected from the Rhode website and depends on its current page structure.
- Currency conversion uses the European Central Bank's published reference exchange rate.
- Selenium may need to download or configure a compatible ChromeDriver through Selenium Manager.

## Disclaimer

This is an independent educational project and is not affiliated with, endorsed by, or officially connected to Rhode.

## Project Purpose

Developed as a Python desktop application to explore web scraping, GUI development, data processing, and currency conversion.
