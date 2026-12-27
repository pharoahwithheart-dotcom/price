# Price Alerts

Pick from a searchable list of every pair (or type one), then set an alert on any Binance crypto pair (BTCUSDT, ETHUSDT, ...) or forex pair (EURUSD, GBPJPY, XAUUSD, ...) and get a push notification on your phone.
Three kinds: price goes above, price drops below, or price moves by X% within N minutes.

## Alarm-style alerts with Pushover (recommended)
ntfy plays a normal notification sound once. Pushover can sound like an alarm and keep repeating until you tap Acknowledge,
and it can get through silent mode.
1. Install the **Pushover** app (iPhone / Android; free trial, then a small one-time fee per platform) and sign up.
   Your **User Key** is shown on the Pushover home page.
2. At pushover.net/apps/build create an application (name it "Price Alerts"); you get an **API Token**.
3. In Railway add `PUSHOVER_USER` = your user key and `PUSHOVER_TOKEN` = the API token. Redeploy.
4. Optional: `PUSHOVER_SOUND` (default `siren`; others: `alien`, `persistent`, `echo`, `climb`, `updown`) and
   `PUSHOVER_PRIORITY` (`2` repeats every minute for 30 min until acknowledged, the default; `1` is a single loud alert).
5. On the phone allow Pushover notifications, and in its settings allow "Critical alerts" so priority-2 messages play
   in silent mode and Do Not Disturb.
If Pushover is set, ntfy is only used as a backup when Pushover fails.

## Phone setup with ntfy (free, normal notification sound)
1. Install the free **ntfy** app (iPhone App Store / Android Play Store).
2. Tap **+**, subscribe to a long random topic name of your choice, e.g. `pa-7h3k9x2m4q8v1z`. Anyone who knows the name can read your alerts, so make it unguessable.

## Deploy on Railway
1. Put this folder in a GitHub repo, then Railway > New Project > Deploy from repo.
2. Variables:
   - `NTFY_TOPIC` = the topic name from step 2
   - `APP_TOKEN`  = a password for the web page
   - `DATA_DIR`   = `/data` and add a **Volume** mounted at `/data` (otherwise alerts are lost when it redeploys)
3. Open the Railway URL on your phone, enter the password, tap **Send a test notification**. Add it to your home screen if you like.

## Run it locally
```
pip install -r requirements.txt
NTFY_TOPIC=your-topic APP_TOKEN=pass uvicorn app:app --port 8000
```

Crypto prices come from Binance's public endpoint (no API key), checked every 10 s.

## Forex and gold prices (OANDA, free)
1. Create a free **OANDA fxTrade Practice** account (no deposit) at oanda.com.
2. In the OANDA hub go to My Services / API (or "Manage API Access"), and generate a **personal access token**.
3. In Railway add `OANDA_TOKEN` = that token. (`OANDA_ENV` defaults to `practice`; the account id is found automatically.)
4. The web page's footer will say "Forex source: OANDA". Prices are OANDA's mid price and are checked every 10 s,
   only for pairs you have an alert on, in one request.

Without `OANDA_TOKEN` it falls back to Yahoo Finance's unofficial feed (less accurate, fetched every 30 s).
Forex markets close at the weekend, so those prices stand still then. Not for split-second trading.

## Candle signals ("money entering")
Choose **a candle forms that looks like money entering**, then a signal and a candle size (5m, 15m, 1h, 4h, 1d).
Checked once each time a candle CLOSES (never on a half-finished candle), and only for candles that close after you
create the alert.
- **Buying / selling surge**: a candle whose body is at least 1.5x the recent average, closing in the top (or bottom)
  quarter of its range, on at least 2x normal volume. For forex, which has no real volume, it needs a body of 2x
  the average instead.
- **Bullish / bearish engulfing**: a candle whose body completely covers the previous opposite candle's body.
- **Hammer / shooting star**: a long wick rejecting a recent drop (or rise), with a small body.
- **Any bullish / any bearish**: any of the above on that side.
Crypto candles come from Binance, forex from OANDA (or Yahoo if there's no token; Yahoo has no 4h candles).
These flag candles that LOOK like buyers or sellers stepping in. They do not predict price and give false signals,
so use them as a prompt to look at the chart, and try them on a practice account first.

**First 5m candle of each 15m window** (three choices, always 5-minute candles): looks only at the candle that opens each
15-minute period (:00, :15, :30, :45), once it closes. It must be green (or red). The wick on the CLOSING side (top for green, bottom for red) may be at most a third of
the body (none is fine) and the opening-side wick can be any length. If the opening-side wick (bottom for green, top for
red) is longer than the body, the closing-side wick may be up to half the body instead. It must also have a body at least 1.5x the recent average and, for crypto, volume at
least 2x normal (forex: body at least 2x, since it has no real volume). The wick limits are constants at the top of `candles.py`.

**First 10m candle of each 30m window** (also three choices): the same rule one level up. It checks the 10-minute candle
that opens each 30-minute period (:00 and :30). Exchanges don't offer 10-minute candles, so these are built by joining
two 5-minute candles.

## Watching every forex pair at once
In the pair box choose **ALLFOREX (every forex pair)**, then any candle signal with a 5m, 10m, 15m or 1h candle. Needs
`OANDA_TOKEN`. Each time the candle closes, every forex and metal pair OANDA lists is checked (one request per pair, sent
one after another, well inside OANDA's rate limit) and you get ONE notification listing all the pairs that matched. For
the "first candle of the window" signals the check only runs once per window (every 15 or 30 minutes). Pairs whose market is
closed are skipped. 4h and daily candles aren't offered for this because OANDA's don't start on clock boundaries.

## Custom candle (describe your own)
Choose **Custom candle** as the candle signal and a form appears. Describe **1, 2 or 3 candles in a row** ("How many candles in a
row?"); the alert fires when the LAST one closes and all of them matched, in that order. Fill in only what matters; every box you fill
in must be true of that candle, blank boxes are ignored, and at least one box overall must be filled in. A candle left blank means "any candle".
For each candle:
- **Colour** (green/red) and the **previous candle's colour**; whether the market **fell or rose over the last N candles**.
- **Size and shape**, each with a min and a max: body as % of the candle height; body vs the recent average body; whole candle
  height vs the average; where it closes inside its range (0 = low, 100 = high); upper wick, lower wick, opening-side wick and
  closing-side wick (as multiples of the body); volume vs average (crypto only).
- **Shape** (pick one): doji, marubozu, long body, spinning top, hammer shape, shooting-star shape.
- **Breakout**: closes above the highest high (or below the lowest low) of the last N candles. **Average**: closes above or below the
  simple average of the last N closes (N up to 20).
- More min/max measures: move % from open to close, body vs the previous candle's body, height vs the previous candle's height,
  volume vs the previous candle's volume (crypto only).
- **Against the candle just before it** (in a pattern, that is the previous candle of the pattern): closes above its high, closes
  below its low, makes a higher high, makes a lower low, closes above / below its close, body covers its body, sits inside it, gaps up / down, opens above / below its close, opens or closes inside its body.
For the whole pattern:
- **Where and when**: the "first candle of each N minutes" rule is checked on the pattern's FIRST candle (so 2 candles starting at
  :00 of a 15-minute window); the hours (UTC, may wrap past midnight) and weekdays are checked on the LAST candle.
Works on one pair, on `ALLFOREX` and on `ALLOLYMP`. A 2 or 3 candle pattern with a minutes rule on `ALLFOREX` checks every candle
close (not only the first of each window), because the alert fires on a later candle. Alerts made before this update keep working.

## Olymp Trade (unofficial; candles/prices, plus optional demo auto-trade)
Olymp Trade has no official data API. This uses its own small websocket client (`olymp.py`, needs the `websockets` package, already in requirements.txt)
that talks to the same websocket the Olymp Trade website uses. It is undocumented and can change without warning. **Read before you turn it on:**
- The app asks for candles and prices. The ONLY thing it can ever send besides that is a DEMO trade from the optional Auto-trade feature (below); it never closes or changes a trade, and `olymp.send_frame` refuses any trade whose group is not `demo`.
- But the access token is your browser **session**, which can do anything your login can do, including trade with real money.
  Use a **separate Olymp Trade account that only has demo money** for this, never your main account, and keep the token
  only in the server's environment variables.
- Getting the token: log in at olymptrade.com, press F12, open the Network tab, find the websocket
  connection and copy the `access_token` value from its Cookie header. It expires; when it does, alerts stop and the page's
  status line says so. Paste a new one into `OLYMP_ACCESS_TOKEN`.
- Only one message type is ever sent: the candle-history request (`e:10`). Candle sizes are in seconds; 5, 60 and 300 were
  confirmed to work. Olymp Trade answers 'System error' to other sizes, so 10m, 15m and 1h candles are built from its 5-minute candles
  and 4h and 1d are built from 5-minute candles fetched page by page (see 'Every Olymp Trade timeframe'). If it rejects a request, the status line now says which asset and size. Candles have no volume, so volume rules never apply to Olymp. If Olymp Trade changes its protocol the status line
  shows 'did not answer' and only `olymp.py` needs updating.
- Olymp Trade does not publish a list of assets and the websocket has no call (that we know of) to list them, so the app watches only the OTC
  assets YOU list in `OLYMP_PAIRS` (comma-separated, no defaults), named exactly as Olymp Trade names them. To find the names:
  log in at olymptrade.com, press F12, open the Network tab, open an OTC asset and read the asset name in the websocket
  messages. A name Olymp Trade does not know just shows an error in the status line; the others keep working.

Set `OLYMP_ACCESS_TOKEN` and `OLYMP_PAIRS` (your OTC assets), then in the pair box pick `OLYMP:EURUSD` (price, % move or any candle signal,
including the custom candle form) or `ALLOLYMP` (candle signals on every asset in `OLYMP_PAIRS`, one bundled notification per
candle close). Candle sizes 4h and 1d depend on what Olymp Trade serves; if one fails the status line shows why.
Olymp Trade prices are its own, so wick and body sizes can differ a little from OANDA or Binance.

## Data check: Olymp Trade vs OANDA
With both `OANDA_TOKEN` and `OLYMP_ACCESS_TOKEN` set, every 5 minutes (20 seconds after a 5-minute candle closes) the app saves
that candle from OANDA and from Olymp Trade for each REAL forex pair in your Olymp list (OTC assets have no OANDA twin, so with an OTC-only list this does nothing), plus which candle signals each feed would have fired on it: every built-in 5-minute signal and any custom candle
alerts you have active. The page's **Data check** card shows the last 24 hours:
- the average gap between the two feeds' open, high, low and close, in pips,
- how often the candle's colour differed and how often Olymp had no candle with the same start time (a timing difference),
- for each signal: fired on both, OANDA only, or Olymp only, and the agreement percentage.
Three days of results are kept. Forex is closed at weekends, so nothing is recorded then. If the agreement is high for the pairs
and rules you use, OANDA is a fine stand-in; if not, use the `OLYMP:` pair for that alert.

## Paper trading (pretend trades, no money)
Needs Olymp Trade turned on. Each time a candle alert fires on an Olymp Trade asset (a single `OLYMP:` asset or `ALLOLYMP`), the app
saves one pretend trade: up or down (hammer, engulfing, surge, "first candle" up/down signals have a fixed direction; custom and
"either direction" signals follow the signal candle's own colour), entered at that candle's close. A few minutes later it reads
Olymp Trade's 1-minute candles and records win, loss or draw (same price) for each expiry in `PAPER_EXPIRIES` (default `1,3,5` minutes).
`PAPER_PAYOUT` (default `0.85`) is the profit per 1 staked on a win; the page shows the win rate you need to break even
(about 54% at 85%) and a 95% range for your actual win rate. Nothing here ever places a real trade. The **Paper trading** card
shows the last 7 days; results are kept for 30 days. Trust nothing until you have hundreds of trades.

## Auto-trade on your Olymp Trade DEMO account
Off by default and demo only: every trade is sent with `group: "demo"` and `olymp.send_frame` refuses anything else.
1. In the **Auto-trade** card on the page, fill in **Demo account ID**, **Stake** and **Expiry (seconds)** (copy them from a demo trade
   you place by hand: `account_id`, `amount` and `duration` in the message; for your capture 2947197935, 1500 and 20), then tap
   **Save settings**. They are kept in the database. You can also set the starting values with the environment variables
   `OLYMP_DEMO_ACCOUNT_ID`, `OLYMP_TRADE_AMOUNT`, `OLYMP_TRADE_DURATION`, but what you save on the page wins. The same card
   has the caps (default 6 per hour, 30 per day) and "skip if late" (default 20 s): a signal first seen later than that after
   its candle closed is not traded, because a 20-second trade should start right at the close.
2. When adding a candle alert on `OLYMP:...` or `ALLOLYMP`, tick **Auto-trade**.
3. In the **Auto-trade** card, turn the switch ON. Up signals trade "up", down signals "down" (custom and "either direction"
   signals follow the candle's colour), one trade per alert, asset and candle, only if the signal is less than 90 seconds old.
Every attempt is listed in the card with its status (including the ones not sent, and why), plus the server's reply. The app
does NOT read trade results back yet: the card also shows the last raw messages from Olymp Trade so the result format can be added.
The access token is your login, so keep it on a demo-only Olymp account. Check Olymp Trade's terms: automated trading may not be allowed.

### Wait for a confirmation candle (optional, tick the second box on the alert)
The candle that fires your alert is only the SIGNAL. The very next candle must then confirm it, and only then is a trade placed
for the whole candle after that (entered the moment the confirmation candle closes, expiring when the trading candle closes,
for example about 5 minutes on a 5-minute chart). Take a green signal as the example (a red signal is the mirror image):
- **Case 1, trade the SAME direction as the signal:** the confirmation candle's ENDING wick is long: at least half of (its body + its
  STARTING wick), so anything longer, up to and beyond "longer than the body and starting wick together", counts. Starting and ending
  are by the candle's own colour: a green candle starts at the bottom and ends at the top, a red one the reverse. There is no
  small-body limit any more. `CONFIRM_END_VS_REST` in `candles.py` sets the share (0.5 = half; 1.0 = at least as long as both together).
- **Case 2, trade DOWN (opposite):** a small body in the middle of the candle (its centre within the middle 20% of the range),
  a wick on each side at least as long as the body, and the candle closes BELOW its open. After a red signal it must close
  ABOVE its open and the trade goes UP.
- **Case 3, trade the OPPOSITE direction to the signal (rejection candle, e.g. an inverted hammer after an up signal):** small body (at most 35% of the range) at the far end of the candle, a long wick on the SIGNAL's side (top after an up signal, bottom after a down signal) at least 2x the body, at most 1x the body on the other side, and it closes against the signal (red after an up signal, green after a down one). Example: big green signal candle, then a small red candle with a long top wick, then trade DOWN (against the signal) for the next candle; after a red signal it is the mirror, a small green candle with a long bottom wick, then trade UP.

Case 2 is checked first, then case 3, then case 1. Anything else: no trade, and the card shows the measurements so you can see which test the candle missed. The numbers are constants at the bottom of `candles.py`. Each confirmed trade is also
saved as a pretend trade named "<signal> + confirmation case 1/2/3", with the expiry set to the candle length, so the Paper trading
card shows the two cases separately. The trade's expiry is the number of seconds left until the trading candle closes, minus "Finish before candle close" (default 1 s), so
it ends just BEFORE the next candle starts. It is skipped if fewer than 10 s would be left. Olymp Trade's own page sent exactly 300 for a
5-minute trade; an expiry like 296 has not been seen, so if Olymp Trade rejects it, the card shows its reply (send it to me).

## Trade journal (which signals worked, and what price did instead)
The **Results** card on the page shows, by itself, a table per signal and per pair plus the full list of every pretend trade, newest first: the signal, direction and entry price, the result at each
expiry (WIN / LOSS, with the move in pips), and a plain-words line such as "called up; after 5 min price was down 2.0 pips; best it went your way
3.5 pips, worst against you 2.5 pips". It loads by itself and refreshes every 30 seconds; choose 24 hours, 7 days or 30 days. "+" in pips means price moved your way.
Trades made before this update have no "best/worst" figures. Results are for pretend trades only; real demo trades are not read back.

Each trade in the Results card is also **drawn**: up to 3 candles before entry (the signal candle is boxed, and for a custom pattern the pattern candles
are labelled), the confirmation candle when the trade waited for one, a dashed line at the entry price, and the 1-minute candles after entry with a tick or
cross at each expiry. The All / Wins / Losses buttons filter the list. The candles are saved when the signal fires, so trades made before this update show text only.

## Real demo results, loss stop, time of day, luck check, result notifications
- **Real demo trades vs pretend** (Results card): each demo trade the auto-trader sends is read back about a minute after it ends and marked win / loss /
  draw, next to the pretend win rate for the same period. This is an ESTIMATE from Olymp's 1-minute candles (it assumes the expiry number is in seconds,
  as the Auto-trade card says); your Olymp Trade demo history is the truth. Check one trade by hand to confirm they agree.
- **Loss stop** (Auto-trade card): switches auto-trade OFF after N losses in a row (counted from when you last switched it on) or N losses in 24 hours,
  and tells your phone. Defaults 4 and 8; 0 = never. Environment variables `OLYMP_MAX_LOSS_STREAK` and `OLYMP_MAX_DAY_LOSSES` set the starting values.
- **Luck check**: each signal's results are split into a first and a second half; only a setup above break-even in BOTH halves (20+ decided trades) is
  marked green.
- **Time of day (UTC)**: win rate per hour for any signal and expiry; grey bars have fewer than 10 trades.
- **Notify my phone when results come in** (tick box in the Results card, off by default): one quiet message per batch of results.

## Stake as a percentage of the balance
In the Auto-trade card, **Stake type** can be a fixed amount (the Stake box) or **% of balance** (0.1 to 25 percent). In percent mode enter your demo balance
once, in the SAME units as the Stake (if a stake of 1500 shows as 15.00 on screen, a balance of 10,000.00 is 1000000). The app keeps the balance up to date
from the estimated results of the trades it sends (a win adds the stake times `PAPER_PAYOUT`, default 0.85; a loss takes the stake off), so re-enter it now
and then to correct drift. Optional **min** and **max** stake limits apply. The page shows "Next stake: ..." so you can check the number before switching on.
The Olymp balance itself is not read, because its message format is not known; if you send a captured balance message it can be added.

## Seeing your real (traded) setups in the analysis
Trades sent before send times were recorded are recovered from the reply Olymp saved: when the trade opened, its real entry price and the payout. Their results are read
back from Olymp's 1-minute history (up to about 10 hours back, if Olymp serves that much; otherwise about an hour). Pretend trades saved before charts existed are drawn from
the same history. In the Results card, a setup that the bot really traded shows a **TRADED (demo)** badge with the stake and the (estimated) result, and the **Traded by
the bot** button lists only those. A pretend result that could not be read is retried once with more history.

## Deriv bot (page: /deriv)
Trades Rise/Fall on your Deriv account when the candle patterns you tick show on a closed candle. **Demo by default; real money only if you switch it on yourself.** Uses Deriv's current API (developers.deriv.com): candles come from the public websocket (no login), trades go through your own token.
1. At developers.deriv.com register an app of type **PAT**, then create a Personal Access Token with the **trade** scope. Note the **App ID** and your **account id** (shown in Deriv's account switcher: demo ids start with DOT/VRT, real ones with CR).
2. Open `https://your-app/deriv`, choose **Demo**, paste the three values and tap **Test and save**. It only saves if Deriv accepts them AND the account matches the chosen mode (a real account in demo mode, or a demo account in real mode, is refused).
3. Enter symbols as Deriv names them (`frxEURUSD`, `R_100`, `1HZ100V`; new ones are checked with Deriv when you save), pick the candle size, patterns, stake and contract length, and the safety limits. Then switch it **ON**.
- **Real money:** choose "Real money", type `TRADE REAL MONEY`, and use your real account id. Saving always switches the bot OFF, and switching ON in real mode asks for one more confirmation. A red banner shows whenever live mode is active. Real mode cannot be set with an environment variable, only on the page. Demo and real results, loss streaks and limits are counted separately, so a demo record never mixes with live. Start with a very small stake and a low "stop after losing" amount.
- Bullish patterns buy Rise, bearish ones Fall, one trade per symbol per candle, placed within seconds of the candle closing (later than "max late" it skips that signal).
- Results are Deriv's own profit/loss for each contract. A contract whose result was missed (restart, dropped connection) is read back later.
- Safety limits: hard maximum stake, trades per hour/day, trades open at once, **maximum money lost in 24 hours**, and it switches itself OFF after N losses in a row or in 24 hours (you get a notification). Everything, including skipped signals, is listed on the page.
- Optional environment variables instead of the page: `DERIV_PAT`, `DERIV_APP_ID`, `DERIV_ACCOUNT_ID` (values saved on the page win; these always start in demo mode).
- Deriv candles have no volume, so volume-based rules never apply. Minimum contract lengths depend on the symbol; Deriv's error message is shown in the trade list if a length is not allowed.
- Honest note: nothing here predicts price. Deriv's payout is below 100%, so you need a win rate above the break-even rate shown on the page just to stay level, and synthetic indices (R_100, 1HZ100V...) are random by design. Run on demo until hundreds of trades show a win rate clearly above break-even that also holds on fresh days.

## Adaptive direction
Each confirmation case (1, 2, 3) keeps score of its DEFAULT direction (case 1 same as the signal, cases 2 and 3 opposite) over the
last `ADAPT_WINDOW` (40) settled confirmed trades, whichever way the bot actually traded: the other direction's result is just the
reverse (win becomes loss, draw stays draw). When there are at least `ADAPT_MIN` (8) decided trades and the 95% range of the default's
win rate is entirely below 50%, that case trades the OTHER way; it goes back when the range is entirely above 50%. Cases adapt separately.
The **Adaptive direction** card on the page shows the score and has an on/off button; a phone message and the trade status say "adapted"
when it changed a direction. Older trades (before this feature) are scored by the rules they were made under: case 1 same, cases 2 and 3 opposite. Every trade stores the signal's direction, so the history is re-scored correctly whichever way a case's default points; when case 3's default was changed to opposite, its adaptive state was reset to the default once.

## Case 1 reports on the Adaptive direction card
- **Same trades, three direction rules:** every finished Case 1 trade is scored as if it had traded the signal's direction (how it used to),
  with the confirmation candle's colour, or against it.
- **What decides Case 1's direction?** For each saved Case 1 trade it records how the setup looked (signal direction, confirmation colour and
  size, ending wick, where it closed, size and position against the signal candle, time of day, asset, signal pattern) and whether price ROSE
  after entry. Each group's range is widened for the number of groups tested. A group is marked HELD only if that range excludes 50% AND both
  halves of the history lean the same way. In tests on random data this gave no false HELD flags; a strong real pattern needed several hundred
  trades to show. With fewer than 30 trades it says so and shows nothing.

## Deep analysis (what decides the direction)
Every pretend and confirmed trade now also saves the ~40 candles before its signal candle (filled in by the background loop from Olymp's
history; Olymp serves about 50 hours of 5-minute candles, so older trades only get the basic features). The **Find what decides the
direction** button on the Adaptive card, with a group selector (case 1, 2, 3, all confirmed trades, everything), looks at each trade in the
SIGNAL'S frame: did price continue the way the signal pointed, or reverse? It checks the trend over the last 5, 10 and 20 candles, where the
signal closed in the last 20 candles, 20-candle breakouts, volatility (expanding or contracting), the same-colour run, the candle before,
momentum, the close against the 20-candle average, plus the confirmation candle's colour, wicks, size and position and time of day, asset and
pattern. Ranges are widened for the number of groups tested; HELD needs that widened range to exclude 50% AND both halves of history to lean the
same way. Several HELD lines can be one underlying effect shown in different ways (trend, momentum and breakout move together).

## Playbook (learns which setups keep working, trades only by them, drops them when they stop)
Page card **Playbook**. **The alert (signal) candle FEEDS the adaptation but is never changed by it.** The playbook, the deep analysis and the adaptive direction learn from the alert candle's pattern, size and the move into it
as clues, together with the confirmation candle and the entry (time of day, asset, volatility). What the adaptation can CHANGE is only the verdict on the confirmation candle and the entry (trade
WITH or AGAINST the signal, or no trade): the alert's own rules (pattern, size, timeframe) are never altered by it. `SIGNAL_FEATURES` in `adapt.py` (empty) can list clues to stop learning from.
From your finished *confirmed* trades it mines rules: one characteristic
("trend into the signal over 10 candles = against it") or two together ("... AND confirmation case 1"), each with a direction (trade WITH or AGAINST the signal, whichever way the history leans).
A rule is **ACTIVE** only if it (1) matches `PLAYBOOK_MIN_N` (30) trades, (2) is significant on the OLDER 70% of the history after allowing for the
number of groups tested, (3) still wins on the NEWEST 30% (never used to pick it) and beats break-even overall, (4) wins in every third of the history
that has 5+ trades and in its latest matches. An active rule is **retired** when its latest 10+ matches win under 45% or its win rate falls under break-even; it
can return only by passing everything again. The window is the newest `PLAYBOOK_WINDOW` (600) trades, so old behaviour ages out and a new pattern that passes the
same tests is learned automatically (re-learned every 5 minutes when there are new finished trades; one quiet phone message per change).
- **Mode** (off / direction / only): *direction* = a matching rule decides the trade direction (otherwise the usual adaptive direction stands);
  *only* = trade only setups an active rule matches (no match, or rules that disagree = no real trade). Pretend trades are ALWAYS still recorded, so learning continues.
- **How strict**: strict (fewest false rules) / balanced (default, 10% false-discovery control) / relaxed (finds more, mostly luck).
- **Test it on my history**: replays your history in order; before each block of 10 trades it re-learns from the past only, then sees what the playbook would have done.
  Compare the three lines (all trades by default direction / playbook trades / default on those same trades) before switching the mode on.
- New trades now save their 40-candle history immediately; older ones only get it for about 50 hours back.
- Honest limits: in tests on random data it produced almost no false rules, and a real edge of 72% on a small slice of trades needed roughly 900-1500 trades to be
  found. With a few hundred trades expect "none yet": that is the system refusing luck, not a fault. After an edge dies it needs about 10 more matches to retire it.
  Nothing here predicts price; Olymp's payout is under 100%, so a rule must beat the break-even rate (about 54%) to matter.
- **Entry signals for trading by hand**: tick "Entry signals to my phone" in the Playbook card (on by default). Whenever an active rule matches a confirmed setup you get one
  high-priority message such as "ENTER EURUSD_OTC DOWN / PUT now ... expiry 06:23:07 UTC (end of this 5 min candle)", with the setup and the rule behind it. It works with auto-trade
  OFF and in any mode, so you can enter it yourself on any account. It needs an alert with Auto-trade ticked (that is what waits for the confirmation candle) and only fires within
  the usual lateness limit, so a late message means skip it. The playbook keeps learning from every confirmed setup, matched or not, so a second pattern can be found while the first is in use.
- **Heads-up before the entry moment**: the confirmation candle is only known when it closes, so the entry itself cannot be announced earlier. Instead you get (1) **GET READY** right after the
  signal candle closes, when an active rule could still match (only the conditions on the signal side must hold; the confirmation ones stay open), with the exact entry time (the close of the
  confirmation candle) and the possible direction; (2) a **30 seconds** reminder; (3) **ENTER** at the close if the confirmation qualifies. A GET READY that is not followed by ENTER means
  the confirmation candle did not qualify: do not trade. With 1-minute candles the lead time is under a minute; 5-minute and longer candles give several minutes.

## Probation, real payout and the forex playbook
- **Probation**: a newly learned rule is only tracked (status "on probation"); it is not used for trades, GET READY or ENTER messages. It goes **live** only if it wins more than break-even on its
  next `PLAYBOOK_PROBATION` (20) matching trades, trades it never saw when it was picked; otherwise it is dropped. Set the variable to 0 to turn probation off. Probation costs time (in tests a real
  edge took roughly 150-200 more trades to go live) but stops lucky rules from being traded. The replay test applies probation too.
- **Real payout**: the break-even rate now comes from the payouts Olymp actually gave on your recent demo trades (average of the last 60 replies; falls back to `PAPER_PAYOUT`), so
  an 80% payout needs about 56% wins instead of 54%. The Playbook card lists the payout per asset (low-payout assets are harder to profit on).
- **Forex playbook** (second card): every FOREX candle alert (a single pair or "all forex pairs") now also waits for its confirmation candle, saves a pretend trade (table `fx_trades`) and
  feeds a separate forex playbook with the same learn / probation / retire cycle, the replay test, and GET READY / 30-second / ENTER messages ("ENTER EURUSD BUY / UP now ... exit at HH:MM UTC").
  It only reads prices (OANDA if `OANDA_TOKEN` is set, else Yahoo) and never sends an order; you place the trade yourself. A forex "win" is that the trading candle closed on the traded side
  of its open; break-even is `PLAYBOOK_FX_BREAKEVEN` (52%) to allow for the spread, which in real forex trading (stops, spread, swaps) will differ from this simple score.
  Use 5-minute or longer candles so the GET READY message gives you time. The check can be switched off with the tick box in the Forex card.

## 3-part timeframes (signal, confirmation, entry) on any timeframe
Every candle alert is **3-part, on every timeframe; there is no tick box and no single-candle option** (the first-candle-of-a-window signals are the one exception: they have their own window). The time you pick is the TOTAL span. The span is divided into three equal candles: the 1st is the signal candle (the pattern is
looked for here), the 2nd is the confirmation candle (case 1 / 2 / 3), the 3rd is the entry candle (the trade covers all of it, so it ends exactly when the span ends).
Examples: 15 min = three 5-minute candles, 1 hour = three 20-minute candles, 3 hours = three 1-hour candles. Spans offered: 3m, 6m, 9m, 12m, 15m, 30m, 45m, 1h, 90m, 3h, 6h, 12h.
- **Where the signal may be**: "first third of each span" (default; the signal must be the span's first candle, so every span has exactly one signal slot and the three candles fill it
  exactly) or "any candle" (the three candles just follow each other, so a signal can start anywhere).
- Works for Olymp Trade assets (candles from 1 minute to 2 hours, so spans up to 6h), forex (OANDA or Yahoo) and crypto, including the "all pairs" alerts, the Olymp auto-trade, the pretend-trade journal,
  the Playbook and the forex playbook. Sizes no feed serves directly are built from smaller candles (2m/3m/4m from 1m; 10m/20m from 5m; Olymp 10m-2h from 5m).
- **One playbook for every timeframe.** The candle size is no longer a rule condition, so the rules learned on the 15-minute span (three 5-minute candles) apply automatically to 30 min, 1 hour and every other span, and every timeframe's finished trades teach the same playbook. Rules that had been learned for one candle size lost that condition once at start-up (identical ones were merged), and the next learning pass retires any that do not hold on the other timeframes. The Playbook card lists, per timeframe, how many finished trades it has and how the live rules did on them, so you can see whether the 15-minute rules really hold on the others before relying on them.
- Not verified against live Olymp: 2-, 3- and 4-minute candles need Olymp to serve ~22 times as many 1-minute candles as the span's candle size; if it serves fewer, the alert's "Last check" line says
  it needs 21+ candles. Yahoo-only forex (no OANDA token) supports 1m, 5m, 15m, 30m, 1h and daily candles only, so other spans need an OANDA token.
- Alerts you created before this change keep their old settings. To move one to the 3-part form, delete it and create it again.
- With auto-trade ticked, "Wait for a confirmation candle" is ticked for you, because the signal -> confirmation -> entry steps are the point. Untick it to trade right at the signal.

## The alarm rule (do not change)
A candle alert ALWAYS sends its notification, exactly as it has since the start of this project. What triggers it is only the alert's own rule on the candles
(`candles.py`, which imports nothing but `time`, so nothing that learns can reach it). Everything that learns (pretend trades, demo auto-trade, the playbook, the
adaptive direction, the deep analysis, the forex check) only FEEDS on a fired alert, and it runs AFTER the alarm is sent, isolated by `learn()` in `app.py`: if a
learning step fails, its half-written changes are undone, a note goes to the status line, and the alarm is unaffected. `python test_alarm_independence.py` checks this
(it makes every learning step crash and verifies the alarms still go out, single-pair and all-pairs). Run it after any change to `app.py` or the learning modules.

**3-part spans never gate the alarm.** A candle alert's timeframe is a span split into three candles (signal, confirmation, entry). Every closed candle of that
candle size that matches the alert's rule sends the alarm, whether it is the first, second or third candle of a span. Only the TRADE side (pretend trade, demo
auto-trade, forex check) needs the signal to be the span's first third, so only first-third signals feed them. Under an alert the page shows, for example,
"candle 12:10 judged: MATCH, alarm sent (not the first third of the 30m span, so no trade from it)". Before this fix a match on the 2nd or 3rd candle was
silently dropped, which is why longer spans looked as if they never triggered (a 30m span only had a chance every 30 min, a 3h span every 3 hours).

## Every Olymp Trade timeframe
Olymp Trade serves only 5-second, 1-minute and 5-minute candles ("System error" for anything else), so every other size is built on our side:
5s direct; 10s, 15s, 30s from 5-second candles; 1m direct; 2m-4m from 1-minute; 5m direct; 10m-2h from 5-minute; 4h and 1d from 5-minute candles fetched
page by page (up to 600 per request, paging back with `to`; old pages are kept in memory, so after the first call only the newest page is fetched).
Pick them as spans (the timeframe is the total; the candle is a third of it): 15s = 3 x 5s, 30s = 3 x 10s, 45s = 3 x 15s, 90s = 3 x 30s, ..., 12h = 3 x 4h, 3d = 3 x 1d.
- Seconds candles exist only for Olymp assets. While one is active the main loop wakes every 3 s (a 10 s loop would skip 5 s and 10 s candles) and Olymp
  candles are cached for only 2 s. They send the alarm but never open pretend or demo trades (trades expire in whole minutes).
- 4h and 1d are built on UTC boundaries, so they may not match the candle Olymp's own chart draws (its day may start at another hour). Weekly and monthly are not supported.
- NOT verified against the live service: that Olymp serves 5-second history, and that `to` pages back as assumed. If it does not, the alert's status line says
  "need 21+ candles" and nothing breaks. `python test_olymp_timeframes.py` tests the logic with a fake feed.
- Many seconds-candle matches can mean many notifications (Pushover has monthly limits); use a strict rule or "alert once".

## Replay (why is an alert quiet?)
Every single-pair candle alert has a **Replay** button. It reads the alert's candles now and judges each of the last 30 closed candles exactly as if it had just
closed, then says how many would have fired and when (UTC), or that the feed returned too few candles, or the exact feed error. If the replay shows matches that you
never got, the alarm path is broken (send the replay text); if it shows none, the rule is simply strict for those candles. Replay does not send notifications and does
not touch the alert. For all-pairs alerts make a single-pair copy to replay.
Olymp candles built from smaller ones (everything except 5s, 1m, 5m) now tolerate missing candles: a quiet period that has no candle no longer stops the bigger candle
from forming, as long as a later candle proves nothing else is coming (`aggregate(..., gaps=True)`); a bucket cut by the fetch window is still dropped.

## Comparing a candle's closing wick with its opening wick
Two boxes in each candle's "Size and shape" list compare the two wicks of the SAME candle directly (the opening side is the wick where the candle started: bottom if green,
top if red; the closing side is where it ended):
- **Closing wick vs opening wick** = closing wick / opening wick. 2 means the closing wick is twice as long; 0.5 means half as long. A candle with no opening wick at all counts as
  an extremely long closing wick (never a crash). To ask for a SHORTER closing wick than the opening wick, use a max, for example max 1.
- **Closing wick vs body + opening wick** = closing wick / (body + opening wick added together). 1 means at least as long as both together; 0.5 is the "half of that is also ok" version.
Both need a coloured candle (a doji has no opening or closing side) and combine with every other box. `python test_wick_ratios.py` tests them.

## The first-candle alert on EVERY timeframe
Your original alert candle ("the first candle of each window: a strong body in one direction with a short closing wick") used to exist only as `first5_*` (5m candles in
15m windows) and `first10_*` (10m candles in 30m windows), so it could not fire on any other timeframe. The new signals **first_up**, **first_down** and **first_any**
("First candle of each span (ANY timeframe)") apply the very same rules at any span: the window is the span of 3 candles of the alert's own size, and the candle must open on
a span boundary (a multiple of 3 candles). Examples: span 15m = 5m candles (same as first5), 30m = 10m candles (same as first10), 1h = 20m candles, 3h = 1h candles, 6h = 2h candles,
12h = 4h candles, 3d = 1d candles. The rules are the original ones: a body at least 2x the recent average (1.5x with volume on crypto, plus volume 2x), the closing-side wick at most a
third of the body (or half of it when the opening-side wick is longer than the body). Pick the signal in the usual list and the span in the timeframe box.
`python test_first_any_span.py` tests it on every candle size and end to end on Olymp assets.
## Forward-only check
The Playbook page now shows, under the rules, how the live rules did ONLY on trades made after each rule was learned (it never saw those trades), together and per rule, with a 95% range against break-even. Only when the whole range is above break-even is it evidence of an edge; the earlier "won X% of N" numbers are in-sample.

## How fast patterns fade vs how long a test takes
The Playbook page now compares (a) how long past rules lasted before being retired/dropped, (b) how many matches a rule gets per day, and (c) how many matches it takes to prove an edge of the size usually found (sized on half the in-sample excess, since in-sample rates are inflated). If a typical rule fades before it can collect that many matches, the page says so: a fixed 200-trade test can never finish in time, so only fast evidence (probation, forward check) should be trusted, with small stakes.

## How fast to judge (Playbook page)
Because patterns fade quickly, new rules are no longer judged by a fixed 20-match test. A sequential test (SPRT) looks after every match on probation: it promotes a rule as soon as the evidence for a real edge is strong, drops it as soon as the evidence for "no edge" is, and drops it if still undecided at the cap. Simulated on coin-flip rules at break-even: the old fixed test let ~50% through; Fast (default) ~9% at ~28 matches on average; Fastest ~13% at ~16 matches. Real 62% rules get through ~41% (Fast) / ~41% (Fastest) of the time, real 70% rules ~78% / ~70%: judging faster misses more real edges. Fast and Fastest also lower the matches a rule needs to be learned (30 -> 20 / 15). "Careful" restores the old behaviour.

## Every candle at any timeframe
The 3-part tick box is now visible in the alert form. Untick it to watch EVERY candle of the candle size you pick (any of 5s ... 1d): each candle that closes and matches the description (e.g. a Custom candle) fires the alert. Keep it ticked to use a 3-part span (signal, confirmation, entry). The "First 5m of 15m" / "First 10m of 30m" patterns are still locked to those sizes; use "First candle of each span (ANY timeframe)" or Custom candle for other timeframes.

## Optional 3-part split and repeat interval
The 3-part tick box is now truly optional and starts unticked: the server no longer forces a candle alert into 3 parts, so unticked means every candle of the size you picked (a 15m alert stays 15m candles). Tick it only if you want signal, confirmation and entry.
"Keep alerting" for price alerts (above, below, moves) now has an optional "wait this many minutes between repeats" box. Blank means alert on every price check; a number means that many minutes. Older repeating price alerts keep their 15 minute wait. Candle alerts still repeat on every matching candle.
The Custom candle form is a pure filter: every box you leave blank is ignored, nothing in it is mandatory. Leaving all of it blank is allowed (every closed candle passes). Fill only one side of the "from hour / to hour" pair and the other side stays open (0 or 23).

## Easy custom candle form
The Custom candle form is now written for non-experts. Tap a **Quick start** button (Green after a drop, Big green candle, Breakout up, Hammer after a drop, 2 greens in a row, ...) and the form fills itself in, or pick from five plain lists per candle: Colour, Candle type, Body size vs normal, Compared with the last candle, What came before. Leave anything on "any" to ignore it. The old technical boxes (exact numbers, breakout, average, tick list) are still there, folded under "More options (optional, for experts)". The hours, days and minutes rules are folded under "Only at certain times". A dashed box under the form always says in plain English when the alert will fire. Same data goes to the server as before, so old alerts keep working.

The "More options (for experts)" number boxes now each show their scale and example values (for example body vs average: 1 = normal, 1.5 = bigger than usual), plus a how-to line: start with one number and tune it with Replay.

## Everything filled in must be true
A custom candle alert fires only when EVERY box you filled in is met (all candles of a 2 or 3 candle sequence, colour, type, size, wick and number limits, hours, days). Nothing you fill in is ever skipped: the easy "Body size vs normal" pick and the exact numbers both have to hold (the stricter limit is used), and a volume box on a market with no volume (forex, Olymp) is refused when you save the alert, and would never fire.

## Live candle drawing on the custom form
Below the custom form a "What it looks like" box draws an example candle (or 2 to 3 numbered candles) that fits what is filled in, and updates as you type. The example is found by `candle_preview.py` (POST /api/preview), which tries many candidate candles against the same matcher that decides real alerts, so the picture cannot disagree with what fires. If nothing fits, the box says the settings contradict each other and the alert would never fire. `candle_preview.py` is separate from `candles.py` on purpose, because the alert detection must stay independent (test_alarm_independence.py). Volume, hours, days, minute rhythm, breakout and average conditions are applied but not drawn. Tested by test_preview.py.

## Drawing layout and consistency
The "What it looks like" drawing sits beside the custom form on wide screens, and stays pinned at the top while you scroll the form on a phone. Under it, the example candle's own measurements are printed (body % of height, body vs normal, where it closes, top and bottom wick), on the same scales as the number boxes. "Candle type" options measure the candle against its OWN height (mostly body = body 70%+, doji = body 10% or less, marubozu = body 90%+), not against other candles; use "Body size vs normal" for big or small compared with recent candles. test_preview.py measures each drawn candle with the plain definitions printed in the form and checks every MIN/MAX, candle type, "compared with the last candle" option and trend wording, so the form's words, the drawing and the real matcher cannot drift apart.

## The drawing is exact (and so is the alert)

- Every number typed in a box is drawn exactly: a **minimum** is drawn right at that minimum, a **maximum** right at that maximum, a **range** in the middle, and **min = max** is exactly that value. Colour is drawn as chosen. Candle types are drawn at their stated limit (long body = 70%, doji = 10%, marubozu = 90%, hammer/star wick = 2x the body).
- Anything you left blank is drawn plain (normal body, small wicks) and the readout says so. Under the picture, each typed box shows "you asked ... -> drawn ...". If two boxes make the exact target unreachable together, the readout says so and the value is still inside your limits.
- The drawing is solved against the real matcher (`candles.custom_match`), so a candle that is drawn is a candle that fires. Min and max are inclusive and compared to 6 decimals (`candles.TOL`) so an exact value is not lost to float noise.
- Tests: `test_preview.py` (`test_drawn_value_is_exactly_what_the_box_says`, `test_half_height_wick_is_half`) measure the drawn candle independently of the solver.

## The drawing builds itself as you type

The candle morphs smoothly when a value changes (body grows, wicks appear or disappear, candles are added or removed when you change the number of candles), and a single candle is labelled on the picture itself: body size vs normal, top wick and bottom wick as times the body (or "no top wick"/"no bottom wick"). Reduced-motion settings skip the animation.

**Nothing is invented.** A wick you did not set is not drawn (only a faint dashed "any length" hint, labelled "not set"); a wick that appears anyway is labelled "from your other numbers" (for example body 50% forces wicks). The body is drawn as a normal-sized one when no size is set, labelled "any size".

## One unit for the shape: % of the candle's own height

Body, top wick, bottom wick (and the opening/closing-side wicks) can all be set as **% of the candle's own height** (`body_pct`, `wup_pct`, `wlo_pct`, `wopen_pct`, `wclose_pct`). Body + top wick + bottom wick = 100, so 50% body + 30% top wick leaves 20% for the bottom wick. The older "times the body" wick boxes still work (as an alternative); the picture and the readout show everything in %. Comparisons with other candles (body vs recent average, vs previous candle, volume) stay "times", because they are measured against other candles.

**Search robustness.** The drawing is searched for with many starting points and walks back inside your limits when a start is outside them; a brute-force cross-check (random candles against the real matcher) found no case where the drawing said "can't fit" but a real candle fits. When a range is typed, the readout no longer claims "the other boxes stop it reaching" the middle of the range: any value inside the range is correct.

## Up to 5 candles in one entry

One custom entry can describe 1 to 5 candles in a row ("How many candles in a row?"). Each candle has its own full set of boxes, the drawing shows them numbered 1 to 5, and the alert fires only when ALL of them match, the last one being the candle that just closed. If any one candle does not match, nothing fires.

## Editing a saved alert

Every alert in the list has an **Edit** button. It loads the alert back into the form (symbol, signal, candle size, every candle of a custom pattern with all its boxes, times, note, repeat, auto-trade). Change what you want and press **Save changes** (or **Cancel edit** to leave it untouched). The alert keeps its place in the list (same id, not a new one), is switched on, and starts fresh: it looks at the newest candle again, as a new alert would. The server does it with `PUT /api/alerts/{id}`, which runs exactly the same checks as adding; a refused edit (for example a contradictory form) changes nothing. Tests: `test_edit_alert.py`.

## "Last candle GREEN and this closes above it" / "Last candle RED and this closes below it"

Two options under **Compared with the last candle** (also in the expert checkboxes). They include the colour of the previous candle: the alert fires only if the previous candle is green and this one closes above its highest point (or the previous one is red and this one closes below its lowest point). If the previous candle has the other colour, or no colour (a doji), nothing fires. For "above/below its body" instead of its highest/lowest point, use **Previous candle colour** together with **closes higher/lower than the last candle closed**. In the picture, a colour you did not set but the next candle needs is labelled as such.

## 4-hour and 1-day candles for "every pair"

ALLFOREX and ALLOLYMP now accept 4h and 1d (the custom form works on them like on any other size). OANDA's own 4h/daily candles open at the New York close, which would not match the checker's clock-boundary timing, so for ALLFOREX they are built from 1-hour candles on UTC boundaries (00:00, 04:00, 08:00 ... / 00:00). Olymp Trade assets already build 4h/1d on UTC boundaries. Test: `test_every_pair_4h_1d.py`. Note: a forex daily candle built this way is the UTC day, so it can differ from the daily candle on OANDA's own chart.

## Adding many Olymp Trade pairs at once

The app cannot ask Olymp Trade for its list of assets (the unofficial client has no such call), so "ALLOLYMP" watches exactly the pairs you listed. The **OTC pairs to watch** box now takes a whole list at once (commas, spaces or new lines). Each name is test-read from Olymp Trade; the ones that work are added, the ones that fail stay in the box with the reason. You can also set `OLYMP_PAIRS` (comma-separated) on the server. ALLOLYMP needs `OLYMP_ACCESS_TOKEN` and at least one listed pair.

The OTC box also has a **Fill in the 28 main forex pairs** button. It types the 28 names (`EURUSD_OTC` ...) into the box; pressing Add test-reads each one from Olymp Trade, adds the ones it knows and leaves the others in the box with the reason. Olymp Trade's other assets (crypto, indices, stocks) must be typed with the exact name Olymp Trade uses.

**Olymp names are tried both ways.** Typing `EURUSD_OTC` tries that name, then `EURUSD` (and the other way round); the pair is saved under the spelling Olymp Trade answers to ("Olymp Trade calls it EURUSD"). If neither works the message lists exactly what was tried and why each failed. Names may contain spaces (`Asia Composite Index` becomes `ASIA_COMPOSITE_INDEX`); in the paste box use commas or new lines between names. Test: `test_olymp_spelling.py`.

**Olymp Trade's internal id vs the name on screen.** Olymp Trade answers "System error" when it does not know a name. Its internal id is often different from what the screen shows (EURUSD is the same, but "Asia Composite Index" is usually `ASIA_X`). The add box now also tries the name without underscores and, for "... Composite Index" names, the short form (`ASIA_X`). If nothing matches, the message explains how to read the real id from the browser (F12, Network, WS, the `"pair":"..."` field of a candle request) - type exactly that.

Known ids (read from Olymp Trade's own chart requests) are listed in `OLYMP_KNOWN_IDS` in `app.py`: "Fresh Start 2027" is `NY2027_X`. Index-style assets use an `_X` id.


## Different candle sizes inside one custom alert
Each candle in a custom entry has a **Candle size** box (same as the alert, or 2x, 3x ... 60x the alert's candle size). Example: alert candle size
5 minutes, candle 1 = 10 minutes, candle 2 = 5 minutes. The alert is checked every time a candle of the alert's size closes.
* **Real chart candles only (clock-aligned).** Every candle must be a real candle of its size, opening on a multiple of its own length (a 10m candle opens at :00, :10, :20 ...), with no candle missing inside it. The alert is checked at every alert-size candle but fires only when the bigger candles have just closed. The last candle ends at the newest closed candle; each earlier candle ends where the next one starts.
* Every candle is judged against candles of its own size (body vs normal, previous-candle, trend, etc.).
* Works on single pairs only (not ALLFOREX/ALLOLYMP) and not together with the 3-part split or the minute-rhythm box. The history needed is
  `candles.base_needed(rule)` (max 300 alert candles); bigger fetches happen only for such alerts.
* Tests: `python3 -I test_mixed_sizes.py`.

### A lower time frame candle inside a candle
Inside any candle of a custom entry you can tick "describe the FIRST / LAST lower time frame candle inside this candle" and fill in a full candle form for it,
with its own size (it must be a lower time frame than the candle and fit a whole number of times, e.g. a 5m candle inside a 10m one). The alert's candle
size follows the smallest size used. Both the bigger candle's own settings and the inner candle's settings must hold. The inner candle is judged
against candles of its own size. The live drawing shows them: the candle and its inner candles are solved together and drawn end to end (the big candle opens where the first inner one opens, closes where the last one closes, and spans their highs and lows). Not drawn (with a note; the alert still requires them): inner candles of two different sizes, or more than 6 inside one candle, or a combination the end-to-end drawing can't produce (for example a red big candle made of two green inner ones, which needs a gap).
Tests: `python3 -I test_mixed_sizes.py`.

### Every pair: different candle sizes, and 30-second candles for ALLOLYMP
* ALLFOREX and ALLOLYMP now accept custom alerts with different candle sizes per candle (and lower time frame candles inside). The extra history is fetched
  per pair only for such alerts. If a pair has too little history the alert's status line says how many pairs were short.
* ALLOLYMP accepts 30-second candles (built by Olymp Trade code from 5-second candles). For candles shorter than a minute the scan's waiting allowances shrink
  so it finishes inside the candle; pairs it cannot reach in time are skipped (status line: "checked x/y pairs"). ALLFOREX stays 1 minute to 1 day.
* Still not combinable with every pair: the 3-part split and the "first candle of a window" box (with different sizes).
* Tests: `python3 -I test_every_pair_mixed.py`.


### Fix: the "overall" candle is a real chart candle
Earlier the overall 10-minute candle was built from whichever two 5-minute candles had just closed, even at :05 and :15 when no 10-minute candle had closed, so
it could be red while the chart's 10-minute candle was green. Now a bigger candle only counts when it is a real chart candle (see above).


### The alarm carries a picture
For custom candle alerts the notification now includes a PNG of the REAL candles that matched, drawn like the form's live preview (grey = the candles before,
the big candle, lower time frame candles inside it under a dashed bracket) with "asked -> got" for every number typed in the form. It is drawn by
`alert_image.py` (needs Pillow, listed in requirements.txt). Pushover gets it as an attachment, ntfy as the message's attachment. If the picture cannot be
drawn or uploaded the alarm goes out as plain text exactly as before. "Every pair" alarms attach the picture of the first pair that matched.
Tests: `python3 -I test_alert_picture.py`.

### Copy, paste and invert a description
* **Copy** (button on every saved alert) puts a code starting with `ALERT1:` on the clipboard: pair, signal, candle size, the whole description and the note
  (auto-trade is never copied). Under "Copy, paste or invert a description" in the form, paste it and press **Load into the form**: it fills the form as a NEW alert.
* **Load inverted** / **Invert what is in the form now** flip the description to its opposite: green <-> red, upper <-> lower wick, up <-> down trend,
  closes above <-> below the previous high/low, higher high <-> lower low, gap up <-> gap down, a high close position <-> a low one, hammer <-> shooting star,
  bullish <-> bearish engulfing. The candles stay in the same order with the same sizes. Inverting twice returns the original.
* `POST /api/invert` does the flipping (`candles.invert_rule`, `candles.invert_pattern`). Tests: `python3 -I test_invert_rule.py` (checks 3000 random descriptions
  against a mirrored market).

## Describe it in words (AI helper)
In the custom candle form, "Describe it in words" lets someone type what the candles look like and have the boxes filled in for them.
* **No setup (works for everyone):** press "Copy a message for any AI chat", paste it into Claude, ChatGPT or any AI chat, paste the answer back and press "Load the answer".
* **Built in (optional):** set the environment variable `ANTHROPIC_API_KEY` on the server (Railway, Variables) and the button "Fill the form from my words" fills the form directly. `DESCRIBE_MODEL` changes the model (default `claude-sonnet-5-5`). Without the key that button says so and points to the copy-and-paste way. Each use is a small paid API call on your key.
* The AI's answer is never trusted: it goes through the same checks as anything typed by hand, appears in the form and in the live drawing, and nothing is saved until "Add alert".
* Code: `describe_ai.py`; endpoints `GET /api/describe/info`, `POST /api/describe/prompt`, `/api/describe/import`, `/api/describe`. Test: `test_describe_ai.py`.

## 2 min 30 sec and 7 min 30 sec candles (halves of 5m and 15m) and the live chart (Olymp Trade)
Olymp Trade has no 2m30s chart (half of 5m). The app builds 150-second candles from Olymp's 5-second candles (`olymp.candles`, `_fives`), aligned so two of them make exactly one 5m candle.
* Pick "2 minutes 30 seconds (Olymp only)" as the alert's candle size, or as the size of any single candle in a row (it is in every size list). Works for `OLYMP:` pairs and `ALLOLYMP`. Other markets say it is Olymp only.
* "Live chart" card on the page: type an Olymp pair, pick "5m and 2m30s" (or 15m/7m30s, 10m/5m, 2m/1m, 1m/30s) and press Show. The big candle sits on top, its half below, on one time line; the dashed candle is still forming; it refreshes every ~4 s while the box is open. API: `GET /api/chart?symbol=OLYMP:EURUSD&big=5m`. Test: `test_half_timeframe.py`.

## One picture per matching pair (ALLFOREX / ALLOLYMP)
A phone notification holds one image, so when several pairs match on one candle the main alarm (loud, lists every pair, name in bold) carries the first pair's picture and every other matching pair follows as its own quiet notification with its own picture. Swipe from one notification to the next. The cap is `PAIR_PICTURES_MAX` pairs per alarm (default 10; the alarm text still lists all). Test: `test_pair_pictures.py`.

## Live drawing: "closes above / below" and faint candles
* A candle with a yes/no box (for example "closes above its top") counts as described, so it is drawn solid, and the read-out lists the box ("closes above its top: yes, drawn that way").
* The drawing clears the previous high (or low) by a visible gap instead of touching it. The alert itself keeps the exact rule. If that gap makes your boxes impossible together, it draws them touching instead. Test: `test_preview_margin.py`.

## Live drawing: speed and green alignment
- The drawing now stops searching as soon as every typed number is hit (about 0.5-2 s; it was 3-5 s). A request overtaken by a newer keystroke is dropped by the server instead of being computed, so the picture never lags behind the boxes.
- A green first candle is drawn climbing out of the grey candles (the grey market sits below it), the same way a red one falls out below them.
- The first lower candle of a candle is drawn and compared with the REAL last lower candle of the candle before it (the same one the alert uses).
- The live chart accepts lower case names (OLYMP:eurjpy) and tries the _OTC spelling too, like adding a pair.
- Live chart box: no OLYMP: prefix needed, and it suggests your Olymp pairs while you type.
- Odd sizes read as people say them in alarms and pictures: 450 s is 7m30s and 150 s is 2m30s (never 450s / 150s).
- Live chart is dark. Horizontal line tool: press Horizontal line, tap the chart to put a line (it crosses both panels at the same price), drag to move, x to remove, Clear lines removes all. Remembered per pair on that device.
- New box: Body vs previous candle's whole height (times) (body_prev_h_x). Compares the body with the previous candle's wicks-included height.
