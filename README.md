![Libreta Logo](static/logo.svg)

Libreta is a lending bookskeeping tool for small businesses in Latin America who conduct a credit practice known as "fiado" where they lend small amounts of money to their customers so they can complete their purchases. Business owners usually keep track of their "fiado" on paper notebooks and have to go over their pages of records to figure out how much a customer owes them.

Libreta digitizes these records by using a Large Language Model to extract customer's balances. With Libreta, business owners don't have to change their habits or take out their phone every time they lend a customer money, and they gain the ability to see how much someone owes them at a glance.

## Video

[Project Video](https://youtu.be/sZGhyMcMaok)

## Features

- **Scan the notebook.** Take a photo of your notebook. Our LLM turns that photo into structured data
- **Review before saving.** Every entry is shown in an editable form. Entries the AI wasn't sure about are highlighted. Names are matched to existing clients, and new names become new clients.
- **Dashboard.** The home page shows how much you're owed in total and your most recent transactions.
- **Transactions.** See every transaction, add one by hand, edit one (client, type, amount, date, note) or delete it.
- **Clients.** See every client and their balance. Open a client to see their full history, edit their name and phone number, or delete them.
- **Share links.** Every client has a private link that shows their balance and history, with no account needed. Send it when a customer disputes what they owe. The public page never shows their phone number.
- **Account.** Change your name, store name, email, phone number and password.

## Setup

To run Libreta, you'll need Python 3 and an API key for an AI provider that supports the OpenAI API format and image input.

1. Clone the repository and go into it:
    ```bash
    cd libreta
    ```

2. Create a virtual environment and install the dependencies:
    ```bash
    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    ```

3. Create the database:
    ```bash
    sqlite3 libreta.db < schema.sql
    ```

4. Copy `.env.example` to `.env` and fill it in:
    ```bash
    cp .env.example .env
    ```

    - `SECRET`: a random string for signing sessions. Generate one with:

        ```bash
        python -c "import secrets; print(secrets.token_hex())"
        ```

    - `AI_API_KEY`: your AI provider's API key.
    - `AI_BASE_URL`: your provider's base URL. It must support the OpenAI API format.

5. Start the app:

    ```bash
    flask run
    ```

6. Open http://127.0.0.1:5000 in your browser.

## Using Libreta

1. **Sign up** with your name, store name, email, phone number and a password.
2. On the home page, choose **Scan my Libreta**. Allow camera access, point it at a notebook page and take the photo. Retake it if it's blurry, then choose to use it.
3. Wait a few seconds while the AI reads the page. If the photo isn't readable as a notebook, you'll be asked to take another one.
4. **Review** the entries. Fix any highlighted ones, pick the right client for each row, and save.
5. Go to **Clients** and open a client. Use **Share** to send them their link: on a phone it opens your share menu (WhatsApp, SMS…), and on a computer it copies the link.
6. Use **Transactions** to add, edit or delete entries by hand.
