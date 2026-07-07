import time
from sx1262 import SX1262

# ---- LoRa-Konfiguration ------------------
LORA_FREQ  = 868.0   # MHz
LORA_BW    = 125.0   # kHz
LORA_SF    = 7       # Spreading Factor
LORA_CR    = 5       # Coding Rate 4/5
LORA_POWER = 14      # dBm 

# ---- LoRa (SX1262) initialisieren ----------------------------------
sx = SX1262(spi_bus=1, clk=10, mosi=11, miso=12,
            cs=3, irq=20, rst=15, gpio=2)
sx.begin(freq=LORA_FREQ, bw=LORA_BW, sf=LORA_SF, cr=LORA_CR,
         power=LORA_POWER, blocking=True)

print("# Empfaenger bereit - warte auf Pakete...")

# ---- Hauptschleife --------------------------------------------------
while True:
    msg, err = sx.recv()

    if len(msg) == 0:
        continue                      

    try:
        line = msg.decode().strip()   
    except Exception:
        continue                      

    parts = line.split(",")
    if len(parts) != 3:
        continue

    print(line)
