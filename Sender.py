# main.py  (LoRa-Sender + microSD-Logger, Waveshare Pico-LoRa-SX1262)
# --------------------------------------------------------------------
# Raspberry Pi Pico + MPU6050 + BMP280 + SX1262 (LoRa) + microSD
#
# - 50 Hz: Lage + BMP280 -> auf microSD-Karte schreiben (volle Aufloesung)
# - alle LORA_INTERVAL_S: kompaktes Paket per LoRa zum Empfaenger
#
# Busaufteilung (damit sich nichts in die Quere kommt):
#   I2C0  -> Sensoren   : SDA=GP0, SCL=GP1
#   SPI1  -> LoRa SX1262: (fest durch die Aufsteckplatine) GP2,3,10,11,12,15,20
#   SPI0  -> microSD    : SCK=GP18, MOSI=GP19, MISO=GP16, CS=GP17
#
# microSD-Modul verkabeln (SPI0):
#   VCC -> 3V3,  GND -> GND,  CLK/SCK -> GP18,
#   MOSI/DI -> GP19,  MISO/DO -> GP16,  CS -> GP17
#
# Benoetigte Bibliotheken auf dem Pico:
#   sx1262.py, sx126x.py, _sx126x.py   (micropySX126X, ehong-tl)
#   sdcard.py                          (micropython-lib SD-Treiber)
# --------------------------------------------------------------------
from machine import Pin, I2C, SPI
import os
import time
import math
try:
    import struct
except ImportError:
    import ustruct as struct

import sdcard
from sx1262 import SX1262

# ---- Konfiguration --------------------------------------------------
I2C_ID   = 0
SDA_PIN  = 0
SCL_PIN  = 1
ADDR     = 0x68          # MPU6050
BMP_ADDR = 0x76          # BMP280
ALPHA    = 0.98
SEND_HZ  = 50
SEA_LEVEL_HPA = 1013.25

# ---- LoRa-Konfiguration (EU868) -------------------------------------
LORA_FREQ       = 868.0
LORA_BW         = 125.0
LORA_SF         = 7
LORA_CR         = 5
LORA_POWER      = 14
LORA_INTERVAL_S = 5

# ---- microSD-Pins (SPI0) -------------------------------------------
SD_SCK   = 18
SD_MOSI  = 19
SD_MISO  = 16
SD_CS    = 17

# ---- MPU6050 Register ----------------------------------------------
PWR_MGMT_1   = 0x6B
SMPLRT_DIV   = 0x19
CONFIG       = 0x1A
GYRO_CONFIG  = 0x1B
ACCEL_CONFIG = 0x1C
ACCEL_XOUT_H = 0x3B
ACC_SCALE  = 16384.0
GYRO_SCALE = 131.0

# ---- BMP280 Register -----------------------------------------------
BMP_ID        = 0xD0
BMP_CTRL_MEAS = 0xF4
BMP_CONFIG    = 0xF5
BMP_DATA      = 0xF7
BMP_CALIB     = 0x88

# ---- I2C / Sensoren -------------------------------------------------
i2c = I2C(I2C_ID, sda=Pin(SDA_PIN), scl=Pin(SCL_PIN), freq=400000)

def w(reg, val):
    i2c.writeto_mem(ADDR, reg, bytes([val]))

def read_raw():
    d = i2c.readfrom_mem(ADDR, ACCEL_XOUT_H, 14)
    def s16(hi, lo):
        v = (d[hi] << 8) | d[lo]
        return v - 65536 if v > 32767 else v
    ax = s16(0, 1) / ACC_SCALE
    ay = s16(2, 3) / ACC_SCALE
    az = s16(4, 5) / ACC_SCALE
    gx = s16(8, 9)  / GYRO_SCALE
    gy = s16(10, 11) / GYRO_SCALE
    gz = s16(12, 13) / GYRO_SCALE
    return ax, ay, az, gx, gy, gz

def init_mpu():
    if ADDR not in i2c.scan():
        raise RuntimeError("MPU6050 nicht gefunden")
    w(PWR_MGMT_1, 0x00); time.sleep_ms(100)
    w(SMPLRT_DIV, 0x07); w(CONFIG, 0x03)
    w(GYRO_CONFIG, 0x00); w(ACCEL_CONFIG, 0x00)

def calibrate_gyro(n=200):
    bx = by = bz = 0.0
    for _ in range(n):
        _, _, _, gx, gy, gz = read_raw()
        bx += gx; by += gy; bz += gz
        time.sleep_ms(5)
    return bx / n, by / n, bz / n

def bmp_read_cal():
    cal = i2c.readfrom_mem(BMP_ADDR, BMP_CALIB, 24)
    return struct.unpack("<HhhHhhhhhhhh", cal)

def init_bmp():
    if BMP_ADDR not in i2c.scan():
        raise RuntimeError("BMP280 nicht gefunden")
    chip = i2c.readfrom_mem(BMP_ADDR, BMP_ID, 1)[0]
    if chip not in (0x58, 0x60):
        raise RuntimeError("Unerwartete Chip-ID: 0x{:02X}".format(chip))
    i2c.writeto_mem(BMP_ADDR, BMP_CTRL_MEAS, bytes([0x2F]))
    i2c.writeto_mem(BMP_ADDR, BMP_CONFIG, bytes([0x10]))
    time.sleep_ms(50)

def read_bmp(cal):
    T1, T2, T3, P1, P2, P3, P4, P5, P6, P7, P8, P9 = cal
    d = i2c.readfrom_mem(BMP_ADDR, BMP_DATA, 6)
    p_raw = (d[0] << 12) | (d[1] << 4) | (d[2] >> 4)
    t_raw = (d[3] << 12) | (d[4] << 4) | (d[5] >> 4)
    v1 = (t_raw / 16384.0 - T1 / 1024.0) * T2
    v2 = ((t_raw / 131072.0 - T1 / 8192.0) ** 2) * T3
    t_fine = v1 + v2
    temp_c = t_fine / 5120.0
    v1 = t_fine / 2.0 - 64000.0
    v2 = v1 * v1 * P6 / 32768.0
    v2 = v2 + v1 * P5 * 2.0
    v2 = v2 / 4.0 + P4 * 65536.0
    v1 = (P3 * v1 * v1 / 524288.0 + P2 * v1) / 524288.0
    v1 = (1.0 + v1 / 32768.0) * P1
    if v1 == 0.0:
        return temp_c, 0.0, 0.0
    p = 1048576.0 - p_raw
    p = (p - v2 / 4096.0) * 6250.0 / v1
    v1 = P9 * p * p / 2147483648.0
    v2 = p * P8 / 32768.0
    p = p + (v1 + v2 + P7) / 16.0
    press_hpa = p / 100.0
    alt_m = 44330.0 * (1.0 - (press_hpa / SEA_LEVEL_HPA) ** 0.1903)
    return temp_c, press_hpa, alt_m

# ---- microSD initialisieren ----------------------------------------
def init_sd():
    # eigener SPI-Bus 0 (unabhaengig vom LoRa-SPI-Bus 1)
    spi = SPI(0, baudrate=1_000_000,
              sck=Pin(SD_SCK), mosi=Pin(SD_MOSI), miso=Pin(SD_MISO))
    sd = sdcard.SDCard(spi, Pin(SD_CS))
    os.mount(sd, "/sd")

def next_logfile():
    # naechsten freien Dateinamen finden -> nichts ueberschreiben
    n = 0
    while True:
        name = "/sd/log_{}.csv".format(n)
        try:
            os.stat(name)      # existiert schon -> weiterzaehlen
            n += 1
        except OSError:
            return name        # frei

# ---- LoRa (SX1262) initialisieren ----------------------------------
def init_lora():
    sx = SX1262(spi_bus=1, clk=10, mosi=11, miso=12,
                cs=3, irq=20, rst=15, gpio=2)
    sx.begin(freq=LORA_FREQ, bw=LORA_BW, sf=LORA_SF, cr=LORA_CR,
             power=LORA_POWER, blocking=True)
    return sx

# ---- Setup ----------------------------------------------------------
init_mpu()
bias_x, bias_y, bias_z = calibrate_gyro()
# init_bmp()
bmp_cal = bmp_read_cal()
sx = init_lora()

# SD-Karte vorbereiten (faellt sie aus, laeuft LoRa trotzdem weiter)
sd_ok = False
logf = None
try:
    init_sd()
    logf = open(next_logfile(), "w")
    logf.write("pitch,roll,yaw,temp_c,press_hpa,alt_m\n")  # CSV-Kopfzeile
    sd_ok = True
except Exception as e:
    print("# WARNUNG: SD-Karte nicht verfuegbar:", e)

pitch = 0.0
roll  = 0.0
yaw   = 0.0
dt = 1.0 / SEND_HZ
last = time.ticks_us()
last_tx = time.ticks_ms()
last_flush = time.ticks_ms()

# ---- Hauptschleife --------------------------------------------------
while True:
    now = time.ticks_us()
    dt = time.ticks_diff(now, last) / 1_000_000.0
    last = now
    if dt <= 0:
        dt = 1.0 / SEND_HZ

    ax, ay, az, gx, gy, gz = read_raw()
    gx -= bias_x; gy -= bias_y; gz -= bias_z

    acc_pitch = math.degrees(math.atan2(-ax, math.sqrt(ay * ay + az * az)))
    acc_roll  = math.degrees(math.atan2(ay, az))
    pitch = ALPHA * (pitch + gy * dt) + (1.0 - ALPHA) * acc_pitch
    roll  = ALPHA * (roll  + gx * dt) + (1.0 - ALPHA) * acc_roll
    yaw  += gz * dt

    temp_c, press_hpa, alt_m = read_bmp(bmp_cal)

    # --- volle Aufloesung (50 Hz) auf die SD-Karte schreiben ---
    if sd_ok:
        try:
            logf.write("{:.2f},{:.2f},{:.2f},{:.2f},{:.1f},{:.1f}\n".format(
                pitch, roll, yaw, temp_c, press_hpa, alt_m))
        except OSError:
            sd_ok = False      # Karte gezogen / Fehler -> nicht crashen

    # Daten regelmaessig wirklich auf die Karte schreiben (sichern)
    if sd_ok and time.ticks_diff(time.ticks_ms(), last_flush) >= 1000:
        last_flush = time.ticks_ms()
        try:
            logf.flush()
        except OSError:
            sd_ok = False

    # --- LoRa: nur alle LORA_INTERVAL_S ein kompaktes Paket ---
    if time.ticks_diff(time.ticks_ms(), last_tx) >= LORA_INTERVAL_S * 1000:
        last_tx = time.ticks_ms()
        payload = "{:.1f},{:.1f},{:.0f},{:.1f},{:.1f},{:.0f}".format(
            pitch, roll, yaw, temp_c, press_hpa, alt_m)
        sx.send(payload.encode())

    sleep = (1.0 / SEND_HZ) - (time.ticks_diff(time.ticks_us(), now) / 1_000_000.0)
    if sleep > 0:
        time.sleep(sleep)
