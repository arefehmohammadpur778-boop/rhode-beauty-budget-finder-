
import tkinter as tk
from tkinter import ttk, messagebox
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

from PIL import Image, ImageTk, ImageOps
from io import BytesIO

import threading
import re
import urllib.request
import xml.etree.ElementTree as ET
import webbrowser
import time


# =========================================================
# CONFIGURATION
# =========================================================

SITE = "https://www.rhodeskin.com/en-de/collections/skincare"

EXCHANGE_URL = (
    "https://www.ecb.europa.eu/stats/eurofxref/"
    "eurofxref-daily.xml"
)

EXTRA_LIMIT_EUR = 15.0

IMAGE_WIDTH = 190
IMAGE_HEIGHT = 150


# =========================================================
# COLORS
# =========================================================

BG = "#F7F5F2"
WHITE = "#FFFFFF"
DARK = "#282522"
MUTED = "#88817B"
BORDER = "#E8E2DC"
BLUSH = "#E9D8D2"
LIGHT = "#F0EBE6"
ACCENT = "#927D70"


# =========================================================
# GLOBAL DATA
# =========================================================

products = []
exchange_rate = None

catalog_loaded = False
catalog_error = None
exchange_error = None

closing = False
render_version = 0

photo_refs = {}
visible_cards = {}


# =========================================================
# EXCHANGE RATE
# =========================================================

def get_usd_rate():

    request = urllib.request.Request(
        EXCHANGE_URL,
        headers={"User-Agent": "Mozilla/5.0"}
    )

    with urllib.request.urlopen(
        request, timeout=15
    ) as response:

        xml_data = response.read()

    root = ET.fromstring(xml_data)

    namespaces = {
        "eurofx": "http://www.ecb.int/vocabulary/2002-08-01/eurofxref"
    }

    for cube in root.findall(".//eurofx:Cube", namespaces):

        if cube.attrib.get("currency") == "USD":
            return float(cube.attrib["rate"])

    raise ValueError("USD exchange rate was not found.")


def convert_to_eur(amount, currency):

    if currency == "EUR":
        return amount

    if exchange_rate is None:
        raise ValueError(
            "Exchange rate is unavailable. Please try again later."
        )

    return amount / exchange_rate


# =========================================================
# PRICE EXTRACTION
# =========================================================

def extract_price(text):

    if not text:
        return None

    match = re.search(
        r"€\s*(\d+(?:[.,]\d{1,2})?)",
        text
    )

    if not match:
        return None

    return float(match.group(1).replace(",", "."))


# =========================================================
# PRODUCT SCRAPER
# Only product information is collected here.
# Images are downloaded separately.
# =========================================================

def get_products():

    options = webdriver.ChromeOptions()

    options.add_argument("--headless=new")
    options.add_argument("--disable-gpu")
    options.add_argument("--log-level=3")
    options.add_argument("--window-size=1440,1200")

    options.page_load_strategy = "eager"

    driver = None

    try:

        driver = webdriver.Chrome(options=options)

        driver.get(SITE)

        WebDriverWait(driver, 30).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, "a[href*='/products/']")
            )
        )

        time.sleep(2)

        cards = driver.execute_script("""
            const links = document.querySelectorAll(
                "a[href*='/products/']"
            );

            const results = [];
            const seen = new Set();

            for (const link of links) {

                const url = link.href;

                if (!url || seen.has(url)) {
                    continue;
                }

                seen.add(url);

                let node = link;
                let card = null;

                for (let i = 0; i < 10 && node; i++) {

                    const text = node.innerText || "";
                    const image = node.querySelector("img");

                    if (image && /€\\s*\\d/.test(text)) {
                        card = node;
                        break;
                    }

                    node = node.parentElement;
                }

                if (!card) {
                    continue;
                }

                const image = card.querySelector("img");

                const heading = card.querySelector(
                    "h1, h2, h3, h4"
                );

                results.push({
                    url: url,
                    text: card.innerText || "",
                    name: heading
                        ? heading.innerText.trim()
                        : (
                            image
                            ? image.alt
                            : link.innerText
                        ),
                    image_url: image
                        ? (image.currentSrc || image.src)
                        : ""
                });
            }

            return results;
        """)

        found = []
        seen_names = set()

        for item in cards:

            text = item["text"]

            if re.search(
                r"sold out|join the waitlist",
                text,
                re.IGNORECASE
            ):
                continue

            price = extract_price(text)

            if price is None or price <= 0:
                continue

            name = (item["name"] or "").strip()

            if not name:
                continue

            name = " ".join(name.split())

            if name.lower() in seen_names:
                continue

            seen_names.add(name.lower())

            found.append({
                "name": name,
                "price": price,
                "url": item["url"],
                "image_url": item["image_url"],
                "image_data": None
            })

        if not found:
            raise ValueError(
                "No products were found. "
                "The website structure may have changed."
            )

        found.sort(key=lambda item: item["price"])

        return found

    finally:

        if driver is not None:
            driver.quit()


# =========================================================
# IMAGE LOADING
# Runs in a separate background thread.
# =========================================================

def download_product_images():

    for product in products:

        if closing:
            return

        image_url = product.get("image_url")

        if not image_url:
            continue

        try:

            request = urllib.request.Request(
                image_url,
                headers={
                    "User-Agent": "Mozilla/5.0"
                }
            )

            with urllib.request.urlopen(
                request, timeout=15
            ) as response:

                image_data = response.read()

            # Check that the downloaded file is a valid image.

            Image.open(
                BytesIO(image_data)
            ).verify()

            product["image_data"] = image_data

            try:
                root.after(
                    0,
                    lambda url=product["url"], data=image_data:
                    display_product_image(url, data)
                )
            except tk.TclError:
                return

        except Exception:
            continue


def display_product_image(url, image_data):

    if closing:
        return

    image_label = visible_cards.get(url)

    if image_label is None:
        return

    try:

        if not image_label.winfo_exists():
            return

        original = Image.open(
            BytesIO(image_data)
        ).convert("RGBA")

        resized = ImageOps.contain(
            original,
            (IMAGE_WIDTH, IMAGE_HEIGHT),
            method=Image.Resampling.LANCZOS
        )

        final_image = Image.new(
            "RGBA",
            (IMAGE_WIDTH, IMAGE_HEIGHT),
            LIGHT
        )

        x = (IMAGE_WIDTH - resized.width) // 2
        y = (IMAGE_HEIGHT - resized.height) // 2

        final_image.alpha_composite(
            resized,
            (x, y)
        )

        photo = ImageTk.PhotoImage(final_image)

        photo_refs[url] = photo

        image_label.config(
            image=photo,
            text=""
        )

    except Exception:
        pass


# =========================================================
# BACKGROUND CATALOG LOADING
# =========================================================

def load_catalog():

    global products
    global catalog_loaded
    global catalog_error
    global exchange_rate
    global exchange_error

    try:

        products = get_products()

        # Show prices immediately after product information loads.

        root.after(0, update_catalog_info)

        # Start image downloads separately.

        threading.Thread(
            target=download_product_images,
            daemon=True
        ).start()

    except Exception as error:

        catalog_error = str(error)

        try:
            root.after(0, update_catalog_info)
        except tk.TclError:
            return

    # Exchange rate is loaded independently.

    try:

        exchange_rate = get_usd_rate()

    except Exception as error:

        exchange_error = str(error)

    try:
        root.after(0, update_exchange_info)
    except tk.TclError:
        pass


def update_catalog_info():

    global catalog_loaded

    if catalog_error:

        status_label.config(
            text="Unable to load products: " + catalog_error[:100]
        )

        search_button.config(state="disabled")

        return

    if not products:
        return

    prices = [
        product["price"]
        for product in products
    ]

    min_price_label.config(
        text=f"€{min(prices):.2f}"
    )

    max_price_label.config(
        text=f"€{max(prices):.2f}"
    )

    catalog_loaded = True

    status_label.config(
        text=f"{len(products)} products loaded. Images are loading..."
    )

    search_button.config(state="normal")


def update_exchange_info():

    if exchange_rate:

        rate_label.config(
            text=f"1 EUR = {exchange_rate:.4f} USD"
        )

    else:

        rate_label.config(
            text="USD conversion unavailable"
        )


# =========================================================
# BUDGET FUNCTIONS
# =========================================================

def parse_budget(value):

    value = value.strip().replace(",", ".").replace(" ", "")

    try:

        amount = float(value)

        if amount <= 0:
            return None

        return amount

    except ValueError:
        return None


def search_products():

    global render_version

    if not catalog_loaded:

        messagebox.showinfo(
            "Please wait",
            "Products are still loading."
        )

        return

    budget = parse_budget(budget_entry.get())

    if budget is None:

        messagebox.showerror(
            "Invalid budget",
            "Please enter a valid amount."
        )

        return

    try:

        budget_eur = convert_to_eur(
            budget,
            currency_var.get()
        )

    except ValueError as error:

        messagebox.showerror(
            "Currency error",
            str(error)
        )

        return

    maximum_budget = budget_eur + EXTRA_LIMIT_EUR

    affordable = []

    for product in products:

        if product["price"] <= maximum_budget:

            item = product.copy()

            if item["price"] <= budget_eur:

                remaining = budget_eur - item["price"]

                item["status"] = (
                    f"€{remaining:.2f} remaining"
                )

                item["above"] = False

            else:

                difference = item["price"] - budget_eur

                item["status"] = (
                    f"€{difference:.2f} above budget"
                )

                item["above"] = True

            affordable.append(item)

    affordable.sort(
        key=lambda item: item["price"]
    )

    render_version += 1
    version = render_version

    clear_results()

    if not affordable:

        result_count_label.config(
            text="No matching products found."
        )

        status_label.config(
            text="Try increasing your budget."
        )

        return

    for index, product in enumerate(affordable):

        make_product_card(
            product,
            index,
            version
        )

    result_count_label.config(
        text=f"{len(affordable)} products found"
    )

    status_label.config(
        text=f"Showing products up to €{maximum_budget:.2f}"
    )

    canvas.yview_moveto(0)


# =========================================================
# PRODUCT CARDS
# =========================================================

def clear_results():

    visible_cards.clear()

    for widget in results_frame.winfo_children():
        widget.destroy()

    photo_refs.clear()


def open_product(url):

    if url:
        webbrowser.open(url)


def make_product_card(product, index, version):

    card = tk.Frame(
        results_frame,
        bg=WHITE,
        highlightbackground=BORDER,
        highlightthickness=1
    )

    card.grid(
        row=index // 3,
        column=index % 3,
        sticky="nsew",
        padx=9,
        pady=10
    )

    image_frame = tk.Frame(
        card,
        width=IMAGE_WIDTH,
        height=IMAGE_HEIGHT,
        bg=LIGHT
    )

    image_frame.pack(
        padx=10,
        pady=(10, 8)
    )

    image_frame.pack_propagate(False)

    image_label = tk.Label(
        image_frame,
        text="IMAGE LOADING",
        font=("Arial", 9),
        bg=LIGHT,
        fg=MUTED
    )

    image_label.place(
        relx=0.5,
        rely=0.5,
        anchor="center"
    )

    visible_cards[product["url"]] = image_label

    name_label = tk.Label(
        card,
        text=product["name"],
        font=("Arial", 11, "bold"),
        bg=WHITE,
        fg=DARK,
        wraplength=220,
        justify="center",
        height=2
    )

    name_label.pack(
        fill="x",
        padx=8
    )

    price_label = tk.Label(
        card,
        text=f'€{product["price"]:.2f}',
        font=("Arial", 15, "bold"),
        bg=WHITE,
        fg=DARK
    )

    price_label.pack(
        pady=(8, 3)
    )

    status_color = ACCENT if product["above"] else MUTED

    status = tk.Label(
        card,
        text=product["status"],
        font=("Arial", 9),
        bg=WHITE,
        fg=status_color
    )

    status.pack(
        pady=(0, 9)
    )

    button = tk.Button(
        card,
        text="VIEW PRODUCT",
        font=("Arial", 9, "bold"),
        bg=DARK,
        fg=WHITE,
        activebackground=ACCENT,
        activeforeground=WHITE,
        relief="flat",
        cursor="hand2",
        command=lambda url=product["url"]: open_product(url)
    )

    button.pack(
        fill="x",
        padx=18,
        pady=(0, 13),
        ipady=7
    )

    # If the image has already downloaded, display it immediately.

    if product.get("image_data"):

        display_product_image(
            product["url"],
            product["image_data"]
        )


# =========================================================
# MAIN WINDOW
# =========================================================

root = tk.Tk()

root.title("RHODE | BEAUTY BUDGET")
root.geometry("1120x850")
root.minsize(850, 650)
root.configure(bg=BG)


# =========================================================
# HEADER
# =========================================================

header = tk.Frame(
    root,
    bg=WHITE,
    padx=30,
    pady=22
)

header.pack(fill="x")

tk.Label(
    header,
    text="rhode",
    font=("Georgia", 31),
    bg=WHITE,
    fg=DARK
).pack(anchor="center")

tk.Label(
    header,
    text="BEAUTY BUDGET FINDER",
    font=("Arial", 9, "bold"),
    bg=WHITE,
    fg=MUTED
).pack(pady=(5, 0))

tk.Frame(
    root,
    height=1,
    bg=BORDER
).pack(fill="x")


# =========================================================
# INTRO
# =========================================================

intro = tk.Frame(
    root,
    bg=BG,
    padx=30,
    pady=22
)

intro.pack(fill="x")

tk.Label(
    intro,
    text="Find your favorites.",
    font=("Georgia", 25),
    bg=BG,
    fg=DARK
).pack(anchor="w")

tk.Label(
    intro,
    text="Discover Rhode products that fit your budget.",
    font=("Arial", 10),
    bg=BG,
    fg=MUTED
).pack(anchor="w", pady=(7, 0))


# =========================================================
# MAIN CONTENT
# =========================================================

main = tk.Frame(
    root,
    bg=BG,
    padx=24,
    pady=8
)

main.pack(
    fill="both",
    expand=True
)


# =========================================================
# PRICE RANGE
# =========================================================

range_frame = tk.Frame(
    main,
    bg=BG
)

range_frame.pack(
    fill="x",
    pady=(0, 15)
)


def create_info_card(parent, title):

    frame = tk.Frame(
        parent,
        bg=WHITE,
        padx=16,
        pady=13,
        highlightbackground=BORDER,
        highlightthickness=1
    )

    frame.pack(
        side="left",
        fill="x",
        expand=True,
        padx=5
    )

    tk.Label(
        frame,
        text=title,
        font=("Arial", 9),
        bg=WHITE,
        fg=MUTED
    ).pack(anchor="w")

    value = tk.Label(
        frame,
        text="Loading...",
        font=("Arial", 16, "bold"),
        bg=WHITE,
        fg=DARK
    )

    value.pack(
        anchor="w",
        pady=(5, 0)
    )

    return value


min_price_label = create_info_card(
    range_frame,
    "LOWEST PRICE"
)

max_price_label = create_info_card(
    range_frame,
    "HIGHEST PRICE"
)


# =========================================================
# BUDGET PANEL
# =========================================================

budget_panel = tk.Frame(
    main,
    bg=BLUSH,
    padx=20,
    pady=18
)

budget_panel.pack(
    fill="x",
    pady=(0, 15)
)

tk.Label(
    budget_panel,
    text="What's your budget?",
    font=("Georgia", 19),
    bg=BLUSH,
    fg=DARK
).pack(anchor="w")

tk.Label(
    budget_panel,
    text="Enter your budget and choose your currency.",
    font=("Arial", 9),
    bg=BLUSH,
    fg=MUTED
).pack(anchor="w", pady=(5, 12))


input_row = tk.Frame(
    budget_panel,
    bg=BLUSH
)

input_row.pack(fill="x")

budget_entry = tk.Entry(
    input_row,
    font=("Arial", 16),
    bg=WHITE,
    fg=DARK,
    relief="flat",
    justify="center"
)

budget_entry.pack(
    side="left",
    fill="x",
    expand=True,
    ipady=10,
    padx=(0, 8)
)


currency_var = tk.StringVar(value="EUR")

currency_menu = ttk.Combobox(
    input_row,
    textvariable=currency_var,
    values=["EUR", "USD"],
    state="readonly",
    width=8,
    font=("Arial", 11)
)

currency_menu.pack(
    side="left",
    ipady=7
)


search_button = tk.Button(
    budget_panel,
    text="FIND PRODUCTS",
    font=("Arial", 10, "bold"),
    bg=DARK,
    fg=WHITE,
    activebackground=ACCENT,
    activeforeground=WHITE,
    relief="flat",
    cursor="hand2",
    command=search_products,
    state="disabled"
)

search_button.pack(
    fill="x",
    pady=(12, 0),
    ipady=10
)

budget_entry.bind(
    "<Return>",
    lambda event: search_products()
)


# =========================================================
# EXCHANGE RATE INFO
# =========================================================

rate_label = tk.Label(
    main,
    text="Loading exchange rate...",
    font=("Arial", 8),
    bg=BG,
    fg=MUTED
)

rate_label.pack(
    anchor="w",
    pady=(0, 10)
)


# =========================================================
# RESULTS HEADER
# =========================================================

result_header = tk.Frame(
    main,
    bg=BG
)

result_header.pack(
    fill="x",
    pady=(0, 8)
)

tk.Label(
    result_header,
    text="YOUR MATCHES",
    font=("Arial", 12, "bold"),
    bg=BG,
    fg=DARK
).pack(side="left")

result_count_label = tk.Label(
    result_header,
    text="",
    font=("Arial", 9),
    bg=BG,
    fg=MUTED
)

result_count_label.pack(side="right")


# =========================================================
# SCROLLABLE PRODUCTS
# =========================================================

results_container = tk.Frame(
    main,
    bg=BG
)

results_container.pack(
    fill="both",
    expand=True
)

canvas = tk.Canvas(
    results_container,
    bg=BG,
    highlightthickness=0
)

scrollbar = ttk.Scrollbar(
    results_container,
    orient="vertical",
    command=canvas.yview
)

results_frame = tk.Frame(
    canvas,
    bg=BG
)

results_window = canvas.create_window(
    (0, 0),
    window=results_frame,
    anchor="nw"
)


def update_scroll_region(event=None):

    canvas.configure(
        scrollregion=canvas.bbox("all")
    )


def resize_results_frame(event):

    canvas.itemconfigure(
        results_window,
        width=event.width
    )


results_frame.bind(
    "<Configure>",
    update_scroll_region
)

canvas.bind(
    "<Configure>",
    resize_results_frame
)

canvas.configure(
    yscrollcommand=scrollbar.set
)


def on_mousewheel(event):

    canvas.yview_scroll(
        int(-1 * (event.delta / 120)),
        "units"
    )


canvas.bind_all(
    "<MouseWheel>",
    on_mousewheel
)

canvas.pack(
    side="left",
    fill="both",
    expand=True
)

scrollbar.pack(
    side="right",
    fill="y"
)


for column in range(3):

    results_frame.grid_columnconfigure(
        column,
        weight=1
    )


# =========================================================
# STATUS
# =========================================================

status_label = tk.Label(
    main,
    text="Connecting to Rhode...",
    font=("Arial", 8),
    bg=BG,
    fg=MUTED,
    pady=8
)

status_label.pack(anchor="w")


# =========================================================
# CLOSE APP
# =========================================================

def close_app():

    global closing

    closing = True

    root.destroy()


root.protocol(
    "WM_DELETE_WINDOW",
    close_app
)


# =========================================================
# START
# =========================================================

threading.Thread(
    target=load_catalog,
    daemon=True
).start()


root.mainloop()
