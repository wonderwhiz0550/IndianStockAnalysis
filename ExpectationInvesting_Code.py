import yfinance as yf
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import streamlit as st

# Configuration Dictionary for Customization (India-specific)
config = {
    "risk_free_rate": 0.072,        # India 10Y G-Sec ~7.2%
    "market_return": 0.12,          # Long-term equity return ~12%
    "terminal_growth_rate": 0.05,   # India GDP growth ~5%
    "default_discount_rate": 0.11,
    "default_analyst_growth_rate": 0.08,  # fallback ~8%
    "high_growth_period": 8,
    "transition_period": 5,
    "sensitivity_range": 0.04,
    "num_monte_carlo_sims": 10000,
    "terminal_method": "exit_multiple",
    "exit_multiple": 20,
    "confidence_level": 0.95,
}

#genAI code

from google import genai
#from google.colab import userdata

def fetch_genai_stock_analysis(ticker):
    """
    Generates a structured analysis of a stock ticker using the Gemini API,
    evaluating Tech, Geopolitics, Economic Outlook, Legal, and Management aspects.
    """
    try:
        api_key = st.secrets["GOOGLE_API_KEY"]
        client = genai.Client(api_key=api_key)
    except Exception as e:
        return f"Could not retrieve GOOGLE_API_KEY from secrets manager: {e}"

    prompt = f"""
    You are a senior equity research analyst. Produce a decision-oriented investment brief on {ticker} as of {date}. Use current data (latest earnings, filings, news); if a figure is unavailable or uncertain, say so rather than estimating.
    HARD LIMIT: 500 words maximum. No preamble, no disclaimers, no restating the question.
    Structure (word budgets in brackets):
    **1. Snapshot (40)**: One-line business description, market cap, price, forward P/E (or EV/Sales if unprofitable), and one-sentence investment thesis.
    **2. Technology & Innovation (80)**: Durable moats (IP, scale, switching costs, network effects), R&D intensity vs. peers, and the 1-2 tech-driven growth vectors that matter most to earnings over 3-5 years.
    **3. Geopolitics & Supply Chain (70)**: Revenue/manufacturing exposure by region, tariff or export-control sensitivity, single-source dependencies. Quantify exposure (% of revenue/COGS) where possible.
    **4. Macro Sensitivity (70)**: Impact of rates, inflation, FX and the economic cycle on margins, demand and debt servicing. State the sensitivity directly (high/medium/low) and why.
    **5. Legal & Regulatory (70)**: Active or probable antitrust, IP, privacy or compliance matters. For each, state the potential financial impact and timeline.
    **6. Management & Governance (70)**: Track record on capital allocation and guidance accuracy, insider ownership/recent insider activity, board independence, dual-class or related-party red flags.
    **7. Verdict (100)**:
    - Rating: Buy / Hold / Avoid, with confidence level (Low/Med/High)
    - Bull case, base case and bear case: one line each with an approximate price target and probability
    - Top 3 catalysts (with dates if known)
    - Top 3 risks that would invalidate the thesis
    - What to monitor next quarter
    Style: Direct, quantified, and specific to {ticker}. Prefer numbers over adjectives. Use bullets. Flag the single most important insight in bold. Cite data sources and dates inline in brackets, e.g. [Q3 FY26 10-Q].
    """

    try:
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=prompt,
        )
        return response.text
    except Exception as e:
        return f"GenAI Analysis failed: {e}"

# Helper function
def validate_data(data, key, default=None):
    if data is not None and key in data and data[key] is not None:
        return data[key]
    return default if default is not None else np.nan

def fetch_stock_data_DONOTUSE(ticker, max_retries=3):
    stock = yf.Ticker(ticker)
    retries = 0
    while retries < max_retries:
        try:
            stock_price_data = stock.history(period="1d")
            stock_price = validate_data(stock_price_data, "Close").iloc[-1] if not stock_price_data.empty else np.nan
            
            income_statement = stock.financials
            cashflow = stock.cashflow
            
            revenue = income_statement.loc['Total Revenue'].iloc[0]
            operating_cash_flow = cashflow.loc['Operating Cash Flow'].iloc[0]
            capital_expenditure = cashflow.loc['Capital Expenditure'].iloc[0] if 'Capital Expenditure' in cashflow.index else 0
            free_cash_flow = operating_cash_flow - capital_expenditure
            
            shares_outstanding = stock.info.get("sharesOutstanding", 1)
            debt = validate_data(stock.info, "totalDebt", 0)
            market_cap = validate_data(stock.info, "marketCap", np.nan)
            
            return stock_price, revenue, free_cash_flow, shares_outstanding, debt, market_cap
        except Exception:
            retries += 1
    return np.nan, np.nan, np.nan, np.nan, np.nan, np.nan

def fetch_stock_data(ticker, max_retries=3):
    stock = yf.Ticker(ticker)
    retries = 0
    while retries < max_retries:
        try:
            # Get latest stock price
            stock_price_data = stock.history(period="1d")
            stock_price = stock_price_data["Close"].iloc[-1] if not stock_price_data.empty else np.nan

            # --- Revenue (TTM) ---
            income_statement_q = stock.quarterly_financials
            if "Total Revenue" in income_statement_q.index:
                revenue_ttm = income_statement_q.loc["Total Revenue"].iloc[:4].sum()
            else:
                revenue_ttm = np.nan

            # --- Free Cash Flow (TTM) ---
            cashflow_q = stock.quarterly_cashflow
            if "Operating Cash Flow" in cashflow_q.index:
                operating_cf_ttm = cashflow_q.loc["Operating Cash Flow"].iloc[:4].sum()
            else:
                operating_cf_ttm = 0

            if "Capital Expenditure" in cashflow_q.index:
                capex_ttm = cashflow_q.loc["Capital Expenditure"].iloc[:4].sum()
            else:
                capex_ttm = 0

            free_cash_flow_ttm = operating_cf_ttm - capex_ttm

            # --- Other metrics ---
            shares_outstanding = stock.info.get("sharesOutstanding", 1)
            debt = stock.info.get("totalDebt", 0)
            market_cap = stock.info.get("marketCap", np.nan)

            return stock_price, revenue_ttm, free_cash_flow_ttm, shares_outstanding, debt, market_cap
        except Exception as e:
            print(f"Error: {e}")
            retries += 1

    return np.nan, np.nan, np.nan, np.nan, np.nan, np.nan


def fetch_analyst_growth_rate(ticker):
    """For NSE stocks, fallback: use net income CAGR from yfinance."""
    stock = yf.Ticker(ticker)
    try:
        financials = stock.financials
        if 'Net Income' in financials.index:
            net_income = financials.loc['Net Income'].dropna().values
            if len(net_income) >= 2:
                latest = net_income[0]
                prev = net_income[1]
                if prev != 0:
                    return (latest - prev) / abs(prev)
    except Exception:
        pass
    return config["default_analyst_growth_rate"]

def calculate_discount_rate(ticker, debt, market_cap):
    stock = yf.Ticker(ticker)
    try:
        beta = validate_data(stock.info, "beta", 1)
        cost_of_equity = config["risk_free_rate"] + beta * (config["market_return"] - config["risk_free_rate"])
        cost_of_debt = config["risk_free_rate"]
        if not np.isnan(debt) and not np.isnan(market_cap) and (debt + market_cap) > 0:
            wacc = (cost_of_equity * market_cap + cost_of_debt * debt) / (debt + market_cap)
        else:
            wacc = cost_of_equity
        return wacc
    except Exception:
        return config["default_discount_rate"]

def multi_stage_dcf(revenue, growth_rates, fcf_margin, discount_rate, terminal_growth_rate, shares_outstanding, config):
    high_growth_period = config["high_growth_period"]
    transition_period = config["transition_period"]
    high_growth_rate, transition_growth_rate = growth_rates

    revenues = [revenue * (1 + high_growth_rate)**t for t in range(1, high_growth_period + 1)]
    revenues += [revenues[-1] * (1 + transition_growth_rate)**t for t in range(1, transition_period + 1)]

    if config["terminal_method"] == "perpetual_growth":
        terminal_revenue = revenues[-1] * (1 + terminal_growth_rate)
        terminal_fcf = terminal_revenue * fcf_margin
        terminal_value = terminal_fcf / (discount_rate - terminal_growth_rate)
    elif config["terminal_method"] == "exit_multiple":
        terminal_ebitda = revenues[-1] * fcf_margin
        terminal_value = terminal_ebitda * config["exit_multiple"]
    else:
        raise ValueError("Invalid terminal method.")

    fcfs = [rev * fcf_margin for rev in revenues]
    npv = sum(fcf / (1 + discount_rate)**t for t, fcf in enumerate(fcfs, start=1))
    npv += terminal_value / (1 + discount_rate)**(high_growth_period + transition_period)
    return npv / shares_outstanding

def monte_carlo_simulation(stock_price, revenue, fcf_margin, discount_rate, terminal_growth_rate, shares_outstanding, config):
    simulated_prices = []
    for _ in range(config["num_monte_carlo_sims"]):
        growth_rate = np.clip(np.random.normal(0.08, config["sensitivity_range"]), -0.2, 0.5)
        discount_rate_sim = np.clip(np.random.normal(discount_rate, config["sensitivity_range"] * discount_rate), 0.05, 0.25)
        terminal_growth_rate_sim = np.clip(np.random.normal(terminal_growth_rate, config["sensitivity_range"] * terminal_growth_rate), 0.02, 0.07)

        try:
            price = multi_stage_dcf(
                revenue, [growth_rate, growth_rate * 0.5], fcf_margin, discount_rate_sim,
                terminal_growth_rate_sim, shares_outstanding, config
            )
            if price > 0:
                simulated_prices.append(price)
        except ValueError:
            continue
    return simulated_prices

def compare_prices(stock_price, implied_price):
    if stock_price < implied_price * 0.9:
        return "Undervalued"
    elif stock_price > implied_price * 1.1:
        return "Overvalued"
    return "Fairly Priced"

def evaluate_stock(ticker, config):
    stock_price, revenue, free_cash_flow, shares_outstanding, debt, market_cap = fetch_stock_data(ticker)
    if any(np.isnan(x) for x in [stock_price, revenue, free_cash_flow, shares_outstanding]):
        return None, "Failed to fetch stock data", None

    if revenue == 0:
        return None, "Revenue is zero", None

    fcf_margin = free_cash_flow / revenue
    discount_rate = calculate_discount_rate(ticker, debt, market_cap)
    terminal_growth_rate = config["terminal_growth_rate"]

    simulated_prices = monte_carlo_simulation(
        stock_price, revenue, fcf_margin, discount_rate, terminal_growth_rate, shares_outstanding, config
    )

    if not simulated_prices:
        return None, "No valid simulations", None

    mean_price = np.mean(simulated_prices)
    valuation_status = compare_prices(stock_price, mean_price)

    plt.figure(figsize=(8, 5))
    plt.hist(simulated_prices, bins=50, alpha=0.75, color='white', edgecolor='black')
    plt.axvline(stock_price, color='red', linestyle='dashed', label="Stock Price")
    plt.axvline(mean_price, color='green', linestyle='dashed', label="Mean Simulated Price")
    lower_bound = np.percentile(simulated_prices, (1 - config["confidence_level"]) / 2 * 100)
    upper_bound = np.percentile(simulated_prices, (1 + config["confidence_level"]) / 2 * 100)
    plt.axvline(lower_bound, color='blue', linestyle='dotted', label="CI Lower")
    plt.axvline(upper_bound, color='blue', linestyle='dotted', label="CI Upper")
    plt.title(f"Monte Carlo Valuation for {ticker}")
    plt.xlabel("Price")
    plt.ylabel("Frequency")
    plt.legend()
    plt.tight_layout()
    plt.savefig("valuation_plot.png")
    plt.close()

    # Generate optional insights
    #analyst_overview = fetch_analyst_overview(ticker)
    genai_analysis = fetch_genai_stock_analysis(ticker)
    
    output = {
        "stock_price": stock_price,
        "mean_simulated_price": mean_price,
        "valuation_status": valuation_status,
        "revenue": revenue,
        "free_cash_flow": free_cash_flow,
        "fcf_margin": fcf_margin,
         "genai_analysis": genai_analysis
    }

    return output, "Success", "valuation_plot.png"

__all__ = ["evaluate_stock", "config"]

