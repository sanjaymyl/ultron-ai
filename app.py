import io
import json
import base64
import requests
import os
import pandas as pd
import streamlit as st
import yfinance as yf
from gtts import gTTS
from google import genai
from google.genai import types, errors

# 1. Paste your Gemini API key inside the quotes below
API_KEY = st.secrets["GEMINI_API_KEY"]

# Auto-Backup Brain: Ultron tries these models in order if one is busy
MODELS = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-4-hydrogen"]
MEMORY_FILE = "ultron_memory.json"
WATCHLIST_FILE = "ultron_watchlist.json"
PORTFOLIO_FILE = "ultron_portfolio.json"
DEFAULT_WATCHLIST = ["RELIANCE.NS", "TCS.NS", "INFY.NS", "NVDA", "AAPL"]

st.set_page_config(page_title="ULTRON: Global AI Market Desk", page_icon="🤖", layout="wide")
# --- PASSWORD PROTECTION ---
if "authenticated" not in st.session_state:
    st.session_state.authenticated = False

if not st.session_state.authenticated:
    st.title("🔐 ULTRON Access Control")
    pwd = st.text_input("Enter password to unlock Ultron:", type="password")
    if st.button("Unlock", type="primary"):
        if pwd == st.secrets.get("APP_PASSWORD"):
            st.session_state.authenticated = True
            st.rerun()
        else:
            st.error("Incorrect password.")
    st.stop()
# --- FILE HELPERS (MEMORY & WATCHLIST) ---
def _gh_config(filename):
    token = st.secrets.get("GITHUB_TOKEN")
    repo = st.secrets.get("GITHUB_DATA_REPO")
    if not token or not repo:
        return None, None
    url = f"https://api.github.com/repos/{repo}/contents/{filename}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    }
    return url, headers

def load_json(filename, default):
    url, headers = _gh_config(filename)
    if url:
        try:
            r = requests.get(url, headers=headers, timeout=10)
            if r.status_code == 200:
                content = base64.b64decode(r.json()["content"]).decode("utf-8")
                return json.loads(content)
        except Exception:
            pass
    if os.path.exists(filename):
        try:
            with open(filename, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default
    return default

def save_json(filename, data):
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    url, headers = _gh_config(filename)
    if url:
        try:
            sha = None
            r = requests.get(url, headers=headers, timeout=10)
            if r.status_code == 200:
                sha = r.json().get("sha")
            encoded = base64.b64encode(json.dumps(data, indent=2).encode("utf-8")).decode("utf-8")
            payload = {"message": f"Update {filename}", "content": encoded}
            if sha:
                payload["sha"] = sha
            res = requests.put(url, headers=headers, json=payload, timeout=10)
            if res.status_code not in (200, 201):
                st.error(f"GitHub Save Error {res.status_code}: {res.text}")
                st.stop()
        except Exception as e:
            st.error(f"GitHub Exception: {e}")
            st.stop()

memories = load_json(MEMORY_FILE, [])
watchlist = load_json(WATCHLIST_FILE, DEFAULT_WATCHLIST)
memory_context = "\n".join(f"- {m}" for m in memories) if memories else "No saved memories yet."

client = genai.Client(api_key=API_KEY)

# --- AUTO-BACKUP AI CALLER ---
def ask_ultron(contents, system_instruction=None):
    """Calls Gemini with automatic fallback if a model returns 503 or 429."""
    last_error = None
    config = types.GenerateContentConfig(system_instruction=system_instruction) if system_instruction else None

    for model_name in MODELS:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=config
            )
            return response.text, model_name
        except errors.APIError as e:
            last_error = e
            if e.code in (429, 500, 503, 504):
                continue
            raise e
    raise last_error

def speak_text(text):
    """Converts Ultron's text reply into playable audio."""
    clean_text = text.replace("*", "").replace("#", "")[:1500]
    tts = gTTS(text=clean_text, lang="en")
    audio_fp = io.BytesIO()
    tts.write_to_fp(audio_fp)
    audio_fp.seek(0)
    st.audio(audio_fp, format="audio/mpeg", autoplay=True)

# --- SIDEBAR SETTINGS ---
with st.sidebar:
    st.header("⚙️ Settings")
    user_name = st.text_input("What should Ultron call you?", value="Sanjay")
    if not user_name.strip():
        user_name = "Boss"
    st.caption(f"Ultron will address you as **{user_name}**.")
    st.divider()
    st.metric("🧠 Saved Memories", len(memories))
    st.metric("📋 Watchlist Stocks", len(watchlist))

st.title("🤖 ULTRON: Global AI Market Desk")
st.caption("Pre-Open Scans • Watchlist Scanner • Instant Stock Analysis • Voice, Chat & Memory")


tab1, tab2, tab3, tab4, tab5, tab6, tab7 = st.tabs([
    "🌍 Global Premarket Brief",
    "📋 Watchlist Scanner",
    "📈 Analyze Any Stock",
    "🎙️ Voice Mode",
    "💬 Chat with Ultron",
    "🧠 Memory Bank",
    "💼 Portfolio Tracker"
])
# --- TAB 1: GLOBAL PREMARKET BRIEF ---
with tab1:
    st.subheader("Global Market Snapshot & AI Premarket Brief")
    if st.button("🚀 Run Premarket Scan", type="primary"):
        with st.spinner("Scanning global futures, indices, and commodities..."):
            symbols = {
                "S&P 500 Futures": "ES=F",
                "Nasdaq Futures": "NQ=F",
                "Nifty 50 (India)": "^NSEI",
                "FTSE 100 (UK)": "^FTSE",
                "Nikkei 225 (Japan)": "^N225",
                "Gold": "GC=F",
                "Crude Oil": "CL=F"
            }
            cols = st.columns(4)
            market_snapshot = []

            for i, (name, sym) in enumerate(symbols.items()):
                try:
                    info = yf.Ticker(sym).info
                    price = info.get("regularMarketPrice") or info.get("previousClose")
                    prev = info.get("previousClose")
                    if price and prev:
                        chg = ((price - prev) / prev) * 100
                        cols[i % 4].metric(name, f"{price:,.2f}", f"{chg:+.2f}%")
                        market_snapshot.append(f"- {name} ({sym}): {price:.2f} ({chg:+.2f}%)")
                except Exception:
                    market_snapshot.append(f"- {name} ({sym}): Data unavailable")

            prompt = f"""
            Act as a Global AI Market Desk briefing {user_name}.
            Known user preferences and notes:
            {memory_context}

            Here is the latest global market snapshot:
            {chr(10).join(market_snapshot)}

            Provide a crisp Premarket Brief with:
            1. Overall Global Risk Sentiment (Risk-On / Risk-Off / Mixed)
            2. Key Takeaways across US, Asia/India, Europe, and Commodities
            3. What traders should watch at the market open (tailored to {user_name}'s notes if relevant).
            """
            reply_text, used_model = ask_ultron(prompt)
            st.markdown("---")
            st.markdown(reply_text)
            st.caption(f"Powered by `{used_model}`")

# --- TAB 2: WATCHLIST SCANNER ---
with tab2:
    st.subheader("📋 Multi-Stock Watchlist Scanner")
    watchlist_input = st.text_input(
        "Your Watchlist (comma-separated tickers; add .NS for NSE India):",
        value=", ".join(watchlist)
    )

    col_save, col_scan = st.columns([1, 2])
    if col_save.button("💾 Save Watchlist"):
        cleaned = [t.strip().upper() for t in watchlist_input.split(",") if t.strip()]
        if cleaned:
            save_json(WATCHLIST_FILE, cleaned)
            st.success("Watchlist saved!")
            st.rerun()

    if col_scan.button("🔍 Scan Entire Watchlist", type="primary"):
        tickers = [t.strip().upper() for t in watchlist_input.split(",") if t.strip()]
        with st.spinner(f"Scanning {len(tickers)} stocks..."):
            rows = []
            for sym in tickers:
                try:
                    info = yf.Ticker(sym).info
                    price = info.get("currentPrice") or info.get("regularMarketPrice")
                    prev = info.get("previousClose")
                    chg = ((price - prev) / prev) * 100 if (price and prev) else None
                    pe = info.get("trailingPE")
                    high_52 = info.get("fiftyTwoWeekHigh")
                    low_52 = info.get("fiftyTwoWeekLow")
                    rows.append({
                        "Ticker": sym,
                        "Company": info.get("shortName", sym),
                        "Price": round(price, 2) if price else None,
                        "Day Change (%)": round(chg, 2) if chg is not None else None,
                        "P/E": round(pe, 2) if isinstance(pe, (int, float)) else None,
                        "52W Low": round(low_52, 2) if low_52 else None,
                        "52W High": round(high_52, 2) if high_52 else None,
                    })
                except Exception:
                    rows.append({"Ticker": sym, "Company": "Error fetching data"})

            df = pd.DataFrame(rows)
            st.dataframe(df, use_container_width=True, hide_index=True)

            prompt = f"""
            Act as an AI Global Equity Copilot briefing {user_name}.
            Known user preferences and notes:
            {memory_context}

            Here is {user_name}'s live watchlist scan:
            {df.to_string(index=False)}

            Provide a crisp Watchlist Action Report:
            1. **Top Mover / Momentum Leader**
            2. **Biggest Dip / Pullback to Watch**
            3. **Valuation & Positioning Check** (who looks stretched vs reasonable)
            4. **Quick Priority Ranking** of which 1-2 tickers deserve attention first today.
            (Include a brief note that this is for informational purposes, not financial advice.)
            """
            reply_text, used_model = ask_ultron(prompt)
            st.markdown("---")
            st.markdown(reply_text)
            st.caption(f"Powered by `{used_model}`")

# --- TAB 3: ANALYZE ANY STOCK ---
# --- TAB 3: ANALYZE ANY STOCK (PRO INDICATORS) ---
with tab3:
    st.subheader("📈 Pro Stock Analyzer (50/200 DMA + RSI 14)")
    c_in, c_btn = st.columns([3, 1])
    ticker_input = c_in.text_input(
        "Enter Stock Ticker (e.g., RELIANCE.NS, TCS.NS, NVDA, AAPL):",
        value="RELIANCE.NS"
    ).strip().upper()

    if c_btn.button("🔍 Analyze Stock", type="primary", use_container_width=True):
        if not ticker_input:
            st.warning("Please enter a stock ticker.")
        else:
            with st.spinner(f"Fetching 1-year data & indicators for {ticker_input}..."):
                try:
                    tk = yf.Ticker(ticker_input)
                    hist = tk.history(period="1y")

                    if hist.empty:
                        st.error(f"No data found for '{ticker_input}'. Check the ticker symbol.")
                    else:
                        # 1. Calculate 50-day & 200-day Moving Averages
                        hist["SMA 50"] = hist["Close"].rolling(window=50).mean()
                        hist["SMA 200"] = hist["Close"].rolling(window=200).mean()

                        # 2. Calculate 14-day RSI
                        delta = hist["Close"].diff()
                        gain = delta.where(delta > 0, 0.0).rolling(window=14).mean()
                        loss = (-delta.where(delta < 0, 0.0)).rolling(window=14).mean()
                        rs = gain / loss
                        hist["RSI (14)"] = 100 - (100 / (1 + rs))

                        latest_close = float(hist["Close"].iloc[-1])
                        prev_close = float(hist["Close"].iloc[-2]) if len(hist) > 1 else latest_close
                        day_chg_pct = ((latest_close - prev_close) / prev_close) * 100
                        latest_sma50 = hist["SMA 50"].iloc[-1]
                        latest_sma200 = hist["SMA 200"].iloc[-1]
                        latest_rsi = hist["RSI (14)"].iloc[-1]

                        sym = "₹" if ticker_input.endswith((".NS", ".BO")) else "$"

                        # RSI status label
                        if pd.isna(latest_rsi):
                            rsi_label = "N/A"
                        elif latest_rsi >= 70:
                            rsi_label = "Overbought"
                        elif latest_rsi <= 30:
                            rsi_label = "Oversold"
                        else:
                            rsi_label = "Neutral"

                        # Trend status (Golden Cross vs Death Cross)
                        if pd.notna(latest_sma50) and pd.notna(latest_sma200):
                            trend = "Bullish (50 > 200)" if latest_sma50 > latest_sma200 else "Bearish (50 < 200)"
                        else:
                            trend = "Insufficient Data"

                        # KPI Row
                        m1, m2, m3, m4 = st.columns(4)
                        m1.metric("Last Price", f"{sym}{latest_close:,.2f}", f"{day_chg_pct:+.2f}%")
                        m2.metric("RSI (14)", f"{latest_rsi:.1f}" if pd.notna(latest_rsi) else "N/A", rsi_label)
                        m3.metric("50-Day MA", f"{sym}{latest_sma50:,.2f}" if pd.notna(latest_sma50) else "N/A")
                        m4.metric("200-Day MA", f"{sym}{latest_sma200:,.2f}" if pd.notna(latest_sma200) else "N/A")

                        st.caption(f"**Trend Signal:** {trend}")

                        # Charts
                        st.markdown("#### Price & Moving Averages (1 Year)")
                        st.line_chart(hist[["Close", "SMA 50", "SMA 200"]])

                        st.markdown("#### RSI (14) Momentum")
                        st.line_chart(hist[["RSI (14)"]])

                        # AI Technical Verdict
                        with st.spinner("Ultron is generating technical analysis..."):
                            prompt = (
                                f"Address the user as {user_name}. Provide a concise technical brief for {ticker_input}:\n"
                                f"- Current Price: {sym}{latest_close:.2f} ({day_chg_pct:+.2f}% today)\n"
                                f"- 50-Day SMA: {f'{sym}{latest_sma50:.2f}' if pd.notna(latest_sma50) else 'N/A'}\n"
                                f"- 200-Day SMA: {f'{sym}{latest_sma200:.2f}' if pd.notna(latest_sma200) else 'N/A'}\n"
                                f"- Trend: {trend}\n"
                                f"- RSI (14): {f'{latest_rsi:.1f} ({rsi_label})' if pd.notna(latest_rsi) else 'N/A'}\n\n"
                                "Summarize the trend, momentum, key support/resistance zones to watch, and a clear risk note."
                            )
                            reply_text, used_model = ask_ultron(prompt)
                            st.markdown("### 🤖 Ultron's Technical Verdict")
                            st.markdown(reply_text)
                            st.caption(f"Analyzed by {used_model}")
                except Exception as e:
                    st.error(f"Error analyzing {ticker_input}: {e}")
# --- TAB 4: VOICE MODE (TALK TO ULTRON) ---
with tab4:
    st.subheader(f"🎙️ Speak to Ultron ({user_name})")
    st.write("Click the microphone icon below, ask Ultron a question, and stop recording to hear him reply.")

    audio_value = st.audio_input("Record your voice message")

    if audio_value:
        with st.spinner("Ultron is listening and thinking..."):
            audio_bytes = audio_value.read()
            reply_text, used_model = ask_ultron([
                types.Part.from_bytes(data=audio_bytes, mime_type="audio/wav"),
                f"Listen to the user's audio and respond directly as Ultron—a sharp, concise, intelligent personal AI assistant. Always address the user as {user_name}. Keep the spoken answer clear and under 4 sentences. Here are {user_name}'s saved memories to keep in mind:\n{memory_context}"
            ])
            st.markdown(f"**Ultron:** {reply_text}")
            speak_text(reply_text)
            st.caption(f"Powered by `{used_model}`")

# --- TAB 5: CHAT WITH ULTRON ---
with tab5:
    st.subheader(f"Talk to Ultron ({user_name})")
    st.caption("Tip: Start any message with `remember:` to save a permanent note to Ultron's memory.")
    if "messages" not in st.session_state:
        st.session_state.messages = []

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    if user_prompt := st.chat_input("Ask Ultron anything..."):
        st.session_state.messages.append({"role": "user", "content": user_prompt})
        with st.chat_message("user"):
            st.markdown(user_prompt)

        if user_prompt.lower().startswith("remember:"):
            note = user_prompt[len("remember:"):].strip()
            if note:
                memories.append(note)
                save_json(MEMORY_FILE, memories)
                reply_text = f"Got it, {user_name}. I have permanently stored this in my memory: **\"{note}\"**"
            else:
                reply_text = f"Tell me what you want me to remember after `remember:`, {user_name}."
            with st.chat_message("assistant"):
                st.markdown(reply_text)
            st.session_state.messages.append({"role": "assistant", "content": reply_text})
            st.rerun()
        else:
            with st.chat_message("assistant"):
                reply_text, used_model = ask_ultron(
                    user_prompt,
                    system_instruction=f"You are Ultron, a sharp, intelligent personal AI assistant and Global Market Analyst. Always address the user as {user_name}. Use these saved memories about {user_name} when relevant:\n{memory_context}"
                )
                st.markdown(reply_text)
                st.caption(f"Powered by `{used_model}`")
            st.session_state.messages.append({"role": "assistant", "content": reply_text})

# --- TAB 6: MEMORY BANK ---
with tab6:
    st.subheader("🧠 Ultron's Long-Term Memory Bank")
    st.write("Anything you add here is saved to `ultron_memory.json` on your PC and remembered across sessions.")

    new_memory = st.text_input("Add a new memory, preference, or goal:", placeholder="e.g., I prefer long-term investing in Indian IT and US AI stocks")
    if st.button("💾 Save Memory", type="primary"):
        if new_memory.strip():
            memories.append(new_memory.strip())
            save_json(MEMORY_FILE, memories)
            st.success("Memory saved!")
            st.rerun()

    st.divider()
    if memories:
        st.markdown("### Saved Memories")
        for idx, mem in enumerate(memories):
            col_text, col_btn = st.columns([5, 1])
            col_text.markdown(f"- {mem}")
            if col_btn.button("🗑️ Delete", key=f"del_{idx}"):
                memories.pop(idx)
                save_json(MEMORY_FILE, memories)
                st.rerun()
    else:
        st.info("No memories saved yet. Add one above or type `remember: ...` in Chat Mode.")

# --- TAB 7: PORTFOLIO TRACKER ---
with tab7:
    st.subheader("💼 Live Portfolio & P&L Tracker")
    portfolio = load_json(PORTFOLIO_FILE, [])

    with st.expander("➕ Add a Stock Holding", expanded=(len(portfolio) == 0)):
        c1, c2, c3 = st.columns(3)
        p_ticker = c1.text_input("Ticker (e.g., RELIANCE.NS, NVDA)").strip().upper()
        p_qty = c2.number_input("Quantity", min_value=0.01, value=1.0, step=1.0)
        p_buy = c3.number_input("Avg Buy Price", min_value=0.01, value=100.0, step=1.0)

        if st.button("💾 Add to Portfolio", type="primary"):
            if p_ticker:
                portfolio.append({"ticker": p_ticker, "qty": p_qty, "buy_price": p_buy})
                save_json(PORTFOLIO_FILE, portfolio)
                st.success(f"Added {p_qty} shares of {p_ticker}.")
                st.rerun()
            else:
                st.warning("Please enter a valid stock ticker.")

    if not portfolio:
        st.info("No holdings yet. Add your first stock above to track live Profit & Loss.")
    else:
        rows = []
        totals = {}

        with st.spinner("Fetching live market prices..."):
            for item in portfolio:
                t = item["ticker"]
                qty = float(item["qty"])
                buy = float(item["buy_price"])
                try:
                    tk = yf.Ticker(t)
                    live_price = tk.fast_info.get("last_price")
                    if not live_price:
                        live_price = float(tk.history(period="5d")["Close"].iloc[-1])
                    currency = "INR" if t.endswith((".NS", ".BO")) else "USD"
                    invested = qty * buy
                    current = qty * live_price
                    pnl = current - invested
                    pnl_pct = (pnl / invested) * 100 if invested else 0.0

                    totals.setdefault(currency, {"invested": 0.0, "current": 0.0})
                    totals[currency]["invested"] += invested
                    totals[currency]["current"] += current

                    rows.append({
                        "Ticker": t,
                        "Currency": currency,
                        "Qty": qty,
                        "Buy Price": round(buy, 2),
                        "Live Price": round(live_price, 2),
                        "Invested": round(invested, 2),
                        "Current Value": round(current, 2),
                        "P&L": round(pnl, 2),
                        "P&L (%)": round(pnl_pct, 2),
                    })
                except Exception:
                    rows.append({"Ticker": t, "Currency": "ERR", "Qty": qty, "Buy Price": buy})

        for curr, vals in totals.items():
            sym = "₹" if curr == "INR" else "$"
            net_pnl = vals["current"] - vals["invested"]
            net_pct = (net_pnl / vals["invested"]) * 100 if vals["invested"] else 0.0
            m1, m2, m3 = st.columns(3)
            m1.metric(f"{curr} Invested", f"{sym}{vals['invested']:,.2f}")
            m2.metric(f"{curr} Current Value", f"{sym}{vals['current']:,.2f}")
            m3.metric(f"{curr} Net P&L", f"{sym}{net_pnl:,.2f}", f"{net_pct:+.2f}%")

        df_port = pd.DataFrame(rows)
        st.dataframe(df_port, use_container_width=True)

        col_ai, col_del = st.columns([2, 1])
        with col_ai:
            if st.button("🤖 Run AI Portfolio Risk Check", type="primary"):
                with st.spinner("Ultron is auditing your portfolio..."):
                    prompt = (
                        f"Address the user as {user_name}. Analyze this live stock portfolio:\n"
                        f"{df_port.to_string(index=False)}\n\n"
                        "Give a concise risk audit: concentration risk, winners vs laggards, "
                        "and 3 actionable suggestions."
                    )
                    reply_text, used_model = ask_ultron(prompt)
                    st.markdown(reply_text)
                    st.caption(f"Analyzed by {used_model}")

        with col_del:
            remove_idx = st.selectbox(
                "Remove a holding:",
                options=range(len(portfolio)),
                format_func=lambda i: f"{portfolio[i]['ticker']} ({portfolio[i]['qty']} @ {portfolio[i]['buy_price']})"
            )
            if st.button("🗑️ Remove Selected"):
                portfolio.pop(remove_idx)
                save_json(PORTFOLIO_FILE, portfolio)
                st.rerun()
