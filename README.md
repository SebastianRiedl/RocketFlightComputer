# RocketFlightComputer 🛰️

Ein Rocket Flight Computer auf Basis des **Raspberry Pi Pico**: Ein Sender erfasst Lage- und Umweltdaten, **loggt sie lokal auf eine microSD-Karte** und überträgt eine kompakte Zusammenfassung per **LoRa (868 MHz)** an einen Empfänger. Der Empfänger gibt die Daten über USB aus, wo sie eine **Browser-Oberfläche** live anzeigen kann.

## 📑 Inhalt

- [Systemarchitektur](#-systemarchitektur)
- [Hardware](#-hardware)
- [Verkabelung](#-verkabelung)
- [Software & Bibliotheken](#-software--bibliotheken)
- [Installation](#-installation)
- [Konfiguration](#-konfiguration)
- [Datenformat](#-datenformat)
- [Betrieb](#-betrieb)
- [Browser-Oberfläche](#-browser-oberfläche)
- [Code im Detail](#-code-im-detail)
- [Rechtlicher Hinweis (EU868)](#-rechtlicher-hinweis-eu868)
- [Fehlerbehebung](#-fehlerbehebung)
- [Projektstruktur](#-projektstruktur)
- [Lizenz](#-lizenz)


## 🧭 Systemarchitektur

```mermaid
flowchart LR
    subgraph SENDER["📡 Sender-Pico"]
        MPU[MPU6050<br/>Gyro + Accel]
        BMP[BMP280<br/>Druck + Temp]
        SD[(microSD<br/>50 Hz CSV)]
        TX[SX1262<br/>LoRa TX]
        MPU -->|I2C| PICO1[Raspberry Pi Pico]
        BMP -->|I2C| PICO1
        PICO1 -->|SPI0| SD
        PICO1 -->|SPI1| TX
    end

    subgraph EMPF["📥 Empfänger-Pico"]
        RX[SX1262<br/>LoRa RX]
        PICO2[Raspberry Pi Pico]
        RX -->|SPI1| PICO2
    end

    subgraph PC["💻 Computer"]
        BROWSER[Browser<br/>Web Serial API]
    end

    TX -.->|868 MHz, alle 5 s| RX
    PICO2 -->|USB Serial| BROWSER
```

---

## 🔩 Hardware

| Anzahl | Bauteil | Hinweis |
|:------:|---------|---------|
| 2 | Raspberry Pi Pico (oder Pico W) | je 1× Sender, 1× Empfänger |
| 2 | Waveshare **Pico-LoRa-SX1262-868M** | Aufsteckplatine, 868 MHz (EU) |
| 1 | **MPU6050** | 6-Achsen-IMU (I2C) |
| 1 | **BMP280** | Druck/Temperatur (I2C) — oft als BME280-Variante |
| 1 | **microSD-Modul** (SPI, 3.3 V) | + microSD-Karte (FAT32) |
| 2 | LoRa-Antenne 868 MHz |

---

## 🔌 Verkabelung

Der Pico hat zwei getrennte SPI-Busse

- **I2C0** → Sensoren (MPU6050 + BMP280)
- **SPI1** → LoRa (fest durch die Aufsteckplatine vorgegeben)
- **SPI0** → microSD-Karte

```
                ┌──────────────────────────────┐
   MPU6050 ─────┤ GP0 (SDA)   I2C0              │
   BMP280  ─────┤ GP1 (SCL)                     │
                │                               │
                │ GP2  BUSY ┐                   │
                │ GP3  CS   │                   │
                │ GP10 SCK  │  SPI1             │
   SX1262   ────┤ GP11 MOSI ├─ (Aufsteck-      │
  (LoRa)        │ GP12 MISO │   platine)        │
                │ GP15 RST  │                   │
                │ GP20 DIO1 ┘                   │
                │                               │
                │ GP16 MISO ┐                   │
   microSD  ────┤ GP17 CS   │  SPI0             │
                │ GP18 SCK  │                   │
                │ GP19 MOSI ┘                   │
                │                               │
                │     Raspberry Pi Pico (TX)    │
                └──────────────────────────────┘
```

### Sender — Sensoren (I2C0)

| Sensor-Pin | Pico | Adresse |
|------------|------|---------|
| VCC | 3V3 | – |
| GND | GND | – |
| SDA | GP0 | MPU6050 = `0x68`, BMP280 = `0x76` |
| SCL | GP1 | (beide am selben Bus) |

### Sender — LoRa SX1262 (SPI1, Aufsteckplatine)

| LoRa | Pico |
|------|------|
| SCK  | GP10 |
| MOSI | GP11 |
| MISO | GP12 |
| CS / NSS | GP3 |
| DIO1 | GP20 |
| RESET | GP15 |
| BUSY | GP2 |

### Sender — microSD (SPI0)

| SD-Modul | Pico |
|----------|------|
| VCC | 3V3 |
| GND | GND |
| SCK / CLK | GP18 |
| MOSI / DI | GP19 |
| MISO / DO | GP16 |
| CS | GP17 |

---

## 📚 Software & Bibliotheken

Programmiert in **MicroPython**. Folgende Bibliotheken müssen auf die Picos kopiert werden:

| Bibliothek | Quelle | Dateien | Sender | Empfänger |
|------------|--------|---------|:------:|:---------:|
| SX126X-Treiber | [`ehong-tl/micropySX126X`](https://github.com/ehong-tl/micropySX126X) | `sx1262.py`, `sx126x.py`, `_sx126x.py` | ✅ | ✅ |
| SD-Treiber | [`micropython-lib`](https://github.com/micropython/micropython-lib) | `sdcard.py` | ✅ | – |

---

## ⚙️ Installation

1. **MicroPython-Firmware** auf beide Picos flashen ([offizielle Firmware](https://micropython.org/download/RPI_PICO/)).
2. [Thonny IDE](https://thonny.org/) installieren und mit dem Pico verbinden.
3. Auf den **Sender-Pico** kopieren:
   - `sx1262.py`, `sx126x.py`, `_sx126x.py`, `sdcard.py`
   - `SENDER_main.py` → umbenennen in **`main.py`**
4. Auf den **Empfänger-Pico** kopieren:
   - `sx1262.py`, `sx126x.py`, `_sx126x.py`
   - `EMPFAENGER_main.py` → umbenennen in **`main.py`**
5. microSD-Karte (FAT32 formatiert) in das SD-Modul stecken.
6. Antennen an beide LoRa-Module anschließen.

---

## 🛠 Konfiguration

Oben in beiden Dateien einstellbar. **Die LoRa-Werte müssen auf beiden Seiten identisch sein!**

```python
LORA_FREQ       = 868.0   # MHz  – EU868 (Deutschland)
LORA_BW         = 125.0   # kHz  – Bandbreite
LORA_SF         = 7       # Spreading Factor (7 = schnell, 12 = weit)
LORA_CR         = 5       # Coding Rate 4/5
LORA_POWER      = 14      # dBm  – EU-Limit i.d.R. 14
LORA_INTERVAL_S = 5       # Sendeintervall in Sekunden (nur Sender)
SEA_LEVEL_HPA   = 1013.25 # Referenzdruck für Höhe (nur Sender)
```

---

## 🧾 Datenformat

Eine Zeile (CSV), sowohl auf der SD-Karte als auch per LoRa:

```
pitch,roll,yaw,temp_c,press_hpa,alt_m
```

| Feld | Einheit | Beschreibung |
|------|---------|--------------|
| `pitch` | ° | Nicken |
| `roll` | ° | Rollen |
| `yaw` | ° | Gieren  |
| `temp_c` | °C | Temperatur |
| `press_hpa` | hPa | Luftdruck |
| `alt_m` | m | geschätzte Höhe |

> Auf der SD-Karte werden alle Werte mit voller Genauigkeit (50 Hz) geloggt; das LoRa-Paket ist gerundet, um Sendezeit zu sparen.

---

## ▶️ Betrieb

1. **Sender** einschalten und beim Start **kurz still halten** → der Gyro-Bias wird kalibriert.
2. Auf der SD-Karte wird automatisch eine neue Datei `log_0.csv`, `log_1.csv`, … angelegt (nichts wird überschrieben).
3. **Empfänger** per USB an den Computer anschließen. Im Seriellen Monitor (z. B. in Thonny) sollte alle 5 s eine Zeile erscheinen.
4. **Test:** Beide Picos zunächst nah beieinander betreiben. Erscheinen Zeilen beim Empfänger _und_ wächst die CSV-Datei → alles läuft.

---

## 🌐 Browser-Oberfläche

Der Empfänger-Pico gibt die Daten über USB aus. Ein Browser kann sie via **Web Serial API** direkt lesen – ohne Server.

- Funktioniert in **Chrome** oder **Edge** (Desktop). Firefox/Safari werden nicht unterstützt.
- Die HTML-Datei lokal öffnen, **Connect** klicken, den Empfänger-Pico auswählen.
- Datenrate: alle 5 s eine Aktualisierung (entsprechend dem LoRa-Intervall).

---

## 🧩 Code im Detail

Dieser Abschnitt erklärt, wie die einzelnen Dateien aufgebaut sind und was die wichtigsten Code-Stellen tun.

---

### 📡 `SENDER_main.py`

Aufbau in vier Teilen: **Konfiguration → Hilfsfunktionen → Setup → Hauptschleife.**

#### Imports

```python
try:
    import struct
except ImportError:
    import ustruct as struct
```

`struct` wird zum Entpacken der BMP280-Kalibrierdaten gebraucht. Manche MicroPython-Builds nennen das Modul `ustruct` – der `try/except` fängt beides ab.

#### Sensor-Hilfsfunktionen (MPU6050)

**`read_raw()`** liest in einem Rutsch 14 Bytes ab Register `0x3B`. Die kleine innere Funktion wandelt je zwei Bytes in eine vorzeichenbehaftete Zahl um:

```python
def s16(hi, lo):
    v = (d[hi] << 8) | d[lo]
    return v - 65536 if v > 32767 else v
```

Das ist die Zweierkomplement-Umrechnung (Werte über 32767 sind eigentlich negativ). Danach werden die Rohwerte durch ihre Skalierungsfaktoren geteilt, um echte Einheiten (g bzw. °/s) zu erhalten.

**`init_mpu()`** weckt den Sensor (`PWR_MGMT_1 = 0x00`), setzt Abtastrate, einen Tiefpassfilter gegen Rauschen und die Messbereiche (±2 g, ±250 °/s).

**`calibrate_gyro()`** mittelt 200 Messungen im Stillstand. Ein ruhender Gyro sollte 0 anzeigen, hat aber einen kleinen festen Versatz (Bias). Dieser Mittelwert wird später abgezogen – deshalb beim Start **kurz still halten**.

#### Sensor-Hilfsfunktionen (BMP280)

**`bmp_read_cal()`** liest 24 Kalibrierbytes und entpackt sie in einem Schritt:

```python
struct.unpack("<HhhHhhhhhhhh", cal)
```

`<` = Little-Endian, `H` = vorzeichenlos (16 Bit), `h` = vorzeichenbehaftet. Das Muster entspricht exakt der Datenblatt-Reihenfolge (`dig_T1` … `dig_P9`).

**`read_bmp()`** baut zuerst die **20-Bit-Rohwerte** zusammen (`MSB << 12 | LSB << 4 | XLSB >> 4`) und rechnet sie dann mit den offiziellen Bosch-Formeln um. Wichtig: **Temperatur zuerst**, weil dabei der Zwischenwert `t_fine` entsteht, den die Druckberechnung ebenfalls braucht. Am Ende wird aus dem Druck per barometrischer Formel die Höhe geschätzt.

#### SD-Karte

**`init_sd()`** öffnet einen **eigenen SPI-Bus 0** (unabhängig vom LoRa-Bus) und hängt die Karte unter `/sd` ein.

**`next_logfile()`** sucht den nächsten freien Dateinamen, damit beim Neustart nichts überschrieben wird:

```python
try:
    os.stat(name)   # Datei existiert -> weiterzählen
    n += 1
except OSError:
    return name     # frei
```

#### LoRa

**`init_lora()`** erzeugt das SX1262-Objekt mit den festen Pins der Aufsteckplatine und ruft `begin(...)` mit den Funkparametern auf (868 MHz, SF 7 usw.).

#### Setup-Reihenfolge

```python
init_mpu(); bias = calibrate_gyro(); init_bmp(); bmp_cal = bmp_read_cal(); sx = init_lora()
```

Die SD-Karte wird in einem `try/except` initialisiert: Schlägt sie fehl, läuft das Programm trotzdem weiter (`sd_ok = False`) und funkt nur – es bleibt nichts stehen.

#### Hauptschleife

1. **Echte Zeit messen.** `dt` ist die tatsächlich vergangene Zeit seit dem letzten Durchlauf – wichtig, weil der Gyro über die Zeit integriert wird.
2. **Lesen + Bias abziehen.**
3. **Winkel aus Beschleunigung** mit `atan2` (absolut, aber verrauscht).
4. **Komplementärfilter** verschmilzt beides:
   ```python
   pitch = ALPHA * (pitch + gy * dt) + (1.0 - ALPHA) * acc_pitch
   ```
   98 % schneller Gyro-Anteil, 2 % stabiler Beschleunigungs-Anteil. Yaw läuft nur über den Gyro und driftet daher langsam.
5. **SD-Schreiben (50 Hz)** in einem `try/except`; einmal pro Sekunde `flush()`, um die Daten wirklich zu sichern.
6. **LoRa-Senden** nur alle `LORA_INTERVAL_S` Sekunden, mit gerundeter, kurzer Nutzlast. `payload.encode()` macht aus dem Text Bytes – das erwartet `send()`.
7. **Takt halten** über `time.sleep(...)`, damit ~50 Hz herauskommen.

---

### 📥 `EMPFAENGER_main.py`

Deutlich kürzer – nur Empfangen und Weitergeben.

#### Initialisierung

Gleiches SX1262-Objekt und `begin(...)` wie beim Sender. **Die Funkparameter müssen identisch sein**, sonst „hören“ sich die Module nicht.

#### Empfangsschleife

```python
msg, err = sx.recv()
if len(msg) == 0:
    continue
```

`recv()` blockiert, bis ein Paket ankommt – das Programm wartet einfach an dieser Stelle. Danach:

```python
line = msg.decode().strip()        # Bytes -> Text
parts = line.split(",")
if len(parts) != 6:
    continue                       # nur saubere 6-Werte-Zeilen
print(line)                        # über USB an den PC
```

Die `decode()`-Umwandlung steht in einem `try/except`, damit ein gestörtes Paket das Programm nicht abstürzen lässt. Die Prüfung auf genau 6 Felder sorgt dafür, dass im Browser kein Müll ankommt.

---

### 🌐 `web/imu_attitude.html`

Die Browser-Oberfläche nutzt die **Web Serial API** und benötigt keinen Server. Grober Ablauf:

1. **Verbinden** (nur per Button möglich, Sicherheitsvorgabe des Browsers):
   ```js
   port = await navigator.serial.requestPort();
   await port.open({ baudRate: 115200 });
   ```
2. **Datenstrom lesen.** Serielle Daten kommen nicht zeilenweise an, sondern in beliebigen Stücken. Deshalb wird in einem Puffer gesammelt und erst bei jedem `\n` eine vollständige Zeile herausgeschnitten.
3. **Zerlegen & anzeigen.** Die Zeile wird an den Kommas getrennt, in Zahlen umgewandelt und auf die Anzeige (z. B. künstlicher Horizont, Kompass) übertragen.

> Hinweis: Diese Datei erwartet aktuell noch das **3-Werte-Format**. Für die LoRa-Kette muss sie auf **6 Werte** angepasst werden (Pitch, Roll, Yaw + Temperatur, Druck, Höhe).

---

## 🩺 Fehlerbehebung

| Problem | Mögliche Ursache / Lösung |
|---------|---------------------------|
| `MPU6050 nicht gefunden` | Verkabelung GP0/GP1 prüfen; Adresse `0x68` (AD0 = LOW) |
| `BMP280 nicht gefunden` | Adresse prüfen: SDO → GND = `0x76`; CSB → 3V3 (I2C-Modus) |
| `Unerwartete Chip-ID` | Modul ist evtl. ein BME280 (`0x60`) – wird unterstützt, sonst Verkabelung prüfen |
| SD-Warnung beim Start | Karte gesteckt? FAT32? Verkabelung SPI0 (GP16–19) prüfen |
| Empfänger zeigt nichts | LoRa-Einstellungen auf beiden Seiten **identisch**? Antennen dran? |
| Sehr geringe Reichweite | Antenne korrekt angeschlossen; `LORA_POWER` und Antennenposition prüfen |
| Browser findet keinen Port | Chrome/Edge nutzen; kein anderes Programm darf den Port belegen |

---

## 🗂 Projektstruktur

```
.
├── SENDER_main.py        # Sender: Sensoren + SD-Logging + LoRa TX  → als main.py auf Pico 1
├── EMPFAENGER_main.py    # Empfänger: LoRa RX → USB                 → als main.py auf Pico 2
├── lib/
│   ├── sx1262.py         # SX126X-Treiber (micropySX126X)
│   ├── sx126x.py
│   ├── _sx126x.py
│   └── sdcard.py         # SD-Treiber (micropython-lib)
├── web/
│   └── imu_attitude.html # Browser-Oberfläche (Web Serial API)
└── README.md
```

---

## 📄 Lizenz

MIT License – frei zur Verwendung und Anpassung. Die verwendeten Bibliotheken stehen unter ihren jeweiligen eigenen Lizenzen.
