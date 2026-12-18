# Pro Ticker watch list scoring

Each day's Pro Ticker "Daily Watch List" picks, scored the same way:
buy at the price at the alert time (ET), sell at the 4 PM ET close.
Prices from Yahoo 1-minute bars (premarket included). Nov 30 rows keep
only the % result. Repeat picks with no alert time are bought at the 9:30 open.
The 4 PM close is Yahoo's official close (JEM's last 1-minute bar was 3:41). Goal: 20+ trading days before judging the service.

Running tally:
- Nov 30: 3 win / 3 loss, avg +6%
- Dec 1: 1 win / 3 loss, avg +38% (all from JEM; the other three averaged -29%)
- Dec 2: 7 win / 1 loss, avg +46%, median +34%. JEM and RETO were repeats
  from Tuesday and Monday (scored from the 9:30 open, since they were
  already above their trigger). With a 10% stop only TWG and VGAS survive,
  and the day nets about +1% per pick.
- Dec 3: 5 win / 2 loss, avg +39%, median +21%. FGL and RETO were repeats
  (scored from the 9:30 open). RETO opened at $29.75, ran to $84.79 by 11:04,
  then collapsed to a $10.37 close (-65%). INV (+212%) carries the day; without
  it the other six average +8%. With a 10% stop only QXL, INV and AUID survive,
  and the day nets about +38% per pick (almost all INV).
- Dec 4: 0 win / 6 loss, avg -23%, median -24%. Every pick hit a 10% stop.
  Several spiked first and then faded: GOVX ran from $11.96 to $21.49 after the
  alert, then closed $8.31; EVRL and EHGO each got about +22% before falling.
- Dec 7: 1 win / 3 loss, avg -31%, median -15%. SXTC (a repeat from last
  week, bought at the 9:30 open at $4.74) collapsed from $2.74 to $0.62 in one
  minute at 2:15 PM and closed $0.22 (-95%). WFF ran from $1.46 to $2.84 by
  11:11, then closed $1.16. POAS peaked +27% before closing -9%. CHGA (late
  2:47 PM alert) was the only winner, +2%. With a 10% stop three of the four
  were stopped out, and the day nets about -7% per pick.
- Dec 8: 1 win / 5 loss, avg -4%, median -9%. STAK ran from $3.11 to $4.76
  two minutes after the alert, then slid all day to a $1.43 close (-54%). MYND
  hit $3.32 right after its alert and closed $2.18 (-21%). CRE peaked one minute
  after the alert and closed -14%. AUID (repeat, bought at the 9:30 open at
  $0.41, well above its $0.25 trigger) ran to $0.65 then closed -3%. FAMI was
  the only winner, +73%. With a 10% stop three were stopped out, and the day
  nets about +6% per pick (all FAMI).
- Dec 9: 3 win / 2 loss, avg +91%, median +11%. FAMI (Tuesday repeat, bought
  at the 9:30 open at $0.38) ran all day to a $2.25 close (+496%); without it the
  other four average -11%. CODX jumped to $3.25 in the alert minute, peaked $3.63
  two minutes later, then fell to a $1.36 close (-58%). MOBX (+11%) and DTSS
  (+13%) won at the close but both dipped 10% first. With a 10% stop four of the
  five were stopped out, and the day nets about +91% per pick (all FAMI).
  Closes are Yahoo's official 4 PM closes (FAMI's 1-minute bars stop at 3:51).
- Dec 10: 5 win / 1 loss, avg +50%, median +28%. CNEY (7:17 premarket alert,
  bought $0.68) climbed all day to $2.50 at 3:30 and closed $2.17 (+220%).
  YSXT (11:03 alert, $2.53) ran to $4.60 by 1:35 and closed $3.34 (+32%).
  TOPP (repeat from 9 trading days ago, bought at the 9:30 open at $0.66)
  closed $0.92 (+39%). ICCM spiked to $1.86 four minutes after its 9:24 alert,
  then sank to a $1.06 close (-34%). With a 10% stop four of the six were
  stopped out (only CNEY and YSXT survive), and the day nets about +35% per pick.
- Dec 11: 1 win / 3 loss, avg -25%, median -16%. TRNR (7:13 premarket alert,
  bought $0.77) peaked $0.86 four minutes later, then slid to a $0.21 close (-73%).
  YSXT (Thursday repeat, bought at the 9:30 open at $4.32) dipped 10% by 9:46, then
  ran to $14.94 at 12:47 (+246%) and collapsed to a $2.96 close (-31%). GNLN peaked
  $1.74 at 9:35 and closed $1.15 (-1%). OLOX (Thursday repeat, open $0.267) closed
  $0.285 (+7%), the only winner. With a 10% stop three of the four were stopped out,
  and the day nets about -6% per pick. Market: SPY +0.3%, IWM (small caps) -0.3%.
- Dec 15: 2 win / 2 loss, avg -10%, median -7%. CGTL (10:21 alert, bought $3.81)
  peaked $4.47 two minutes later, then fell to a $1.97 close (-48%). AUUD (7:20
  premarket alert, bought $2.85) peaked $3.63 at 7:28 and closed $1.92 (-33%).
  BZAI (+23%) and PPCB (+18%; ran to $6.26 at 12:50, more than double the entry,
  then gave most of it back) won at the close, but both dipped 10% first.
  Every pick hit a 10% stop, so the day nets -10% per pick with a stop.
  Market: SPY -1.3%, IWM (small caps) -1.7%.
- Dec 16: 4 win / 1 loss, avg +6%, median +9%. SKIL (9:53 alert, bought $2.88)
  dipped to $2.48 within an hour, then ran to $4.03 and closed $3.65 (+27%).
  CSAI (+11%), OLB (+9%; peaked $0.33, up 63%, at 9:41) and LIDR (+1%; peaked
  $1.45 at 8:19) won. HCAI (6:53 premarket alert, bought $4.32) peaked $4.59
  three minutes later and closed $3.64 (-16%). With a 10% stop HCAI and SKIL
  were stopped out, and the day nets about 0% per pick.
  Market: SPY +1.1%, IWM (small caps) +0.8%.
- Dec 17: 1 win / 3 loss, avg +48%, median -14%. WIMI (7:16 premarket alert,
  bought $0.614) never traded below the entry, ran to $3.50 at 2:36 PM and
  closed $2.29 (+273%). OPTT (10:06 alert, bought $0.552) peaked $0.64 at 10:17
  and closed $0.257 (-54%). IMCC (8:00 alert, bought $0.66) peaked $0.81 five
  minutes later and closed $0.54 (-18%). LVWR (7:07 alert, bought $0.298) closed
  $0.27 (-10%). With a 10% stop the three losers were stopped out and WIMI kept,
  so the day nets about +61% per pick. Market: SPY +3.3%, IWM (small caps) +2.5%.
- Dec 18: 3 win / 2 loss, avg -1%, median +4%. BGLC (11:12 alert, bought $0.94)
  never fell 10%, peaked $1.45 at 12:28 and closed $1.14 (+21%). BDRX (12:35
  alert, bought $1.98) ran to $3.06 at 12:55 and closed $2.27 (+15%). JUNS (8:42
  alert, bought $3.09) dipped to $2.63 at 9:37, peaked $4.59 and closed $3.20 (+4%).
  OMSW (8:17 alert, bought $0.87) peaked $1.56 at 8:59 and closed $0.58 (-33%).
  TKLF (7:10 premarket alert, bought $2.45) peaked $3.08 at 7:20 and closed
  $2.20 (-10%). With a 10% stop TKLF, OMSW and JUNS were stopped out, so the day
  nets about +1% per pick. Market: SPY +1.1%, IWM (small caps) +0.7%.
- Total (14 days, 74 picks): 37 win / 37 loss, avg about +19% per pick, median 0%.
  A few huge winners (FAMI +496%, WIMI +273%, JEM +236%, CNEY +220%, INV +212%)
  carry the average.
  With a 10% stop (68 picks with stop data): avg about +15% per pick, median -10%.
