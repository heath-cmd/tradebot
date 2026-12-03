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
- Total (4 days, 25 picks): 16 win / 9 loss, avg about +33% per pick, median +18%
