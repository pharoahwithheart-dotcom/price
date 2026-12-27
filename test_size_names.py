"""Odd candle sizes read as people say them in alarms: 450 s -> 7m30s, 150 s -> 2m30s."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import candles as c, alert_image as ai
assert [c.size_label(x) for x in (30, 60, 90, 150, 300, 450, 600, 900, 3600, 86400)] == ["30s", "1m", "1m30s", "2m30s", "5m", "7m30s", "10m", "15m", "1h", "1d"]
assert c.tf_label("450s") == "7m30s" and c.tf_label("150s") == "2m30s" and c.tf_label("30s") == "30s" and c.tf_label("5m") == "5m"
assert ai._size(450) == "7m30s" and ai._size(150) == "2m30s" and ai._size(600) == "10m"
print("ok")
