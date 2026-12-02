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
- Total (3 days, 18 picks): 11 win / 7 loss, avg about +31% per pick, median +16.5%
