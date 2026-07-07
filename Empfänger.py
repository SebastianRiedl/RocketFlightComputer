# main.py  (EMPFAENGER)
# --------------------------------------------------------------------
# Raspberry Pi Pico + Waveshare Pico-LoRa-SX1262 (868 MHz)
#
# Empfaengt die LoRa-Telemetrie vom Sender und gibt jede Zeile ueber USB
# aus. Der am Empfaenger-Pico angeschlossene PC liest die Zeilen dann
# (z. B. die Browser-Oberflaeche ueber die Web Serial API).
#
# Datenfluss:
#   Sender -> LoRa -> [dieser Pico] -> USB/Serial -> Browser
#
# Empfangenes Format pro Zeile:  pitch,roll,yaw,temp,press,alt
#
# WICHTIG: freq / bw / sf / cr MUESSEN exakt mit dem Sender uebereinstimmen!
#
# Benoetigte Bibliothek auf dem Pico:
#   sx1262.py, sx126x.py, _sx126x.py   (micropySX126X, ehong-tl)
# --------------------------------------------------------------------
import time
from sx1262 import SX1262

# ---- LoRa-Konfiguration (muss zum Sender passen!) ------------------
LORA_FREQ  = 868.0   # MHz
LORA_BW    = 125.0   # kHz
LORA_SF    = 7       # Spreading Factor
LORA_CR    = 5       # Coding Rate 4/5
LORA_POWER = 14      # dBm (beim Empfangen unwichtig)

# ---- LoRa (SX1262) initialisieren ----------------------------------
# Pinbelegung der Waveshare Pico-LoRa-SX1262 (fest durch die Platine)
sx = SX1262(spi_bus=1, clk=10, mosi=11, miso=12,
            cs=3, irq=20, rst=15, gpio=2)
sx.begin(freq=LORA_FREQ, bw=LORA_BW, sf=LORA_SF, cr=LORA_CR,
         power=LORA_POWER, blocking=True)

print("# Empfaenger bereit - warte auf Pakete...")

# ---- Hauptschleife --------------------------------------------------
while True:
    # recv() wartet blockierend, bis ein Paket ankommt.
    msg, err = sx.recv()

    if len(msg) == 0:
        continue                      # nichts empfangen -> weiter warten

    try:
        line = msg.decode().strip()   # Bytes -> Text
    except Exception:
        continue                      # kaputtes Paket ignorieren

    # Nur saubere Zeilen mit 6 Werten weitergeben
    parts = line.split(",")
    if len(parts) != 3:
        continue

    # Zeile ueber USB an den PC ausgeben (genau wie frueher das Kabel)
    print(line)
