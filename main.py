# main.py  (SENDER OHNE BMP280)  -  MPU6050 + microSD + LoRa SX1262
# --------------------------------------------------------------------
# Testversion ohne BMP280. Sendet/loggt nur:  pitch,roll,yaw
#
# Busaufteilung:
#   I2C0  -> MPU6050    : SDA=GP0, SCL=GP1   (100 kHz = stabil)
#   SPI1  -> LoRa SX1262: GP2,3,10,11,12,15,20 (Aufsteckplatine)
#   SPI0  -> microSD    : SCK=GP18, MOSI=GP19, MISO=GP16, CS=GP17
#
# Benoetigte Bibliotheken auf dem Pico:
#   sx1262.py, sx126x.py, _sx126x.py   (micropySX126X)
#   sdcard.py                          (micropython-lib)
# --------------------------------------------------------------------
from machine import Pin, I2C, SPI
import os
import time
import math

import sdcard
from sx1262 import SX1262

# ---- Konfiguration --------------------------------------------------
I2C_ID   = 0
SDA_PIN  = 0
SCL_PIN  = 1
ADDR     = 0x68          # MPU6050
ALPHA    = 0.98
SEND_HZ  = 50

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

# ---- I2C / MPU6050 --------------------------------------------------
i2c = I2C(I2C_ID, sda=Pin(SDA_PIN), scl=Pin(SCL_PIN), freq=100000)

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

# ---- microSD --------------------------------------------------------
def init_sd():
    spi = SPI(0, baudrate=1_000_000,
              sck=Pin(SD_SCK), mosi=Pin(SD_MOSI), miso=Pin(SD_MISO))
    sd = sdcard.SDCard(spi, Pin(SD_CS))
    os.mount(sd, "/sd")

def next_logfile():
    n = 0
    while True:
        name = "/sd/log_{}.csv".format(n)
        try:
            os.stat(name)
            n += 1
        except OSError:
            return name

# ---- LoRa (SX1262) --------------------------------------------------
def init_lora():
    sx = SX1262(spi_bus=1, clk=10, mosi=11, miso=12,
                cs=3, irq=20, rst=15, gpio=2)
    sx.begin(freq=LORA_FREQ, bw=LORA_BW, sf=LORA_SF, cr=LORA_CR,
             power=LORA_POWER, blocking=True)
    return sx

# ---- Setup ----------------------------------------------------------
init_mpu()
bias_x, bias_y, bias_z = calibrate_gyro()
sx = init_lora()

sd_ok = False
logf = None
try:
    init_sd()
    logf = open(next_logfile(), "w")
    logf.write("pitch,roll,yaw\n")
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

    # zur Kontrolle auch lokal ueber USB
    print("{:.2f},{:.2f},{:.2f}".format(pitch, roll, yaw))

    # SD: volle Aufloesung (50 Hz)
    if sd_ok:
        try:
            logf.write("{:.2f},{:.2f},{:.2f}\n".format(pitch, roll, yaw))
        except OSError:
            sd_ok = False
    if sd_ok and time.ticks_diff(time.ticks_ms(), last_flush) >= 1000:
        last_flush = time.ticks_ms()
        try:
            logf.flush()
        except OSError:
            sd_ok = False

    # LoRa: alle LORA_INTERVAL_S ein Paket
    if time.ticks_diff(time.ticks_ms(), last_tx) >= LORA_INTERVAL_S * 1000:
        last_tx = time.ticks_ms()
        payload = "{:.1f},{:.1f},{:.0f}".format(pitch, roll, yaw)
        sx.send(payload.encode())

    sleep = (1.0 / SEND_HZ) - (time.ticks_diff(time.ticks_us(), now) / 1_000_000.0)
    if sleep > 0:
        time.sleep(sleep)