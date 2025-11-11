from flask import Flask, render_template, jsonify
import paho.mqtt.client as mqtt
import mysql.connector
import json
from datetime import datetime
import threading

app = Flask(__name__)

# --- KONFIGURASI DATABASE ---
def get_db_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",          # ubah jika MySQL kamu pakai user lain
        password="",          # isi password jika ada
        database="iot_db"     # pastikan nama database sesuai
    )

# --- CALLBACK MQTT ---
def on_connect(client, userdata, flags, rc):
    if rc == 0:
        print("✅ Connected to MQTT Broker!")
        client.subscribe("uas/roji_taufik/status")  # topik sesuai dari ESP32
    else:
        print("❌ MQTT Connection failed, code:", rc)

def on_message(client, userdata, msg):
    print(f"📩 Pesan diterima di {msg.topic}: {msg.payload.decode()}")
    try:
        data = json.loads(msg.payload.decode())

        suhu = data.get("suhu")
        humidity = data.get("humidity")
        lux = data.get("lux")

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        if suhu is not None and humidity is not None and lux is not None:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO data_sensor (suhu, humidity, lux, timestamp) VALUES (%s, %s, %s, %s)",
                (suhu, humidity, lux, timestamp)
            )
            conn.commit()
            conn.close()
            print(f"✅ Data disimpan: suhu={suhu}, humidity={humidity}, lux={lux}")
        else:
            print("⚠️ Data tidak lengkap:", data)
    except Exception as e:
        print("❌ Error parsing/saving data:", e)

# --- SETUP MQTT ---
mqtt_client = mqtt.Client()
mqtt_client.on_connect = on_connect
mqtt_client.on_message = on_message
mqtt_client.connect("broker.hivemq.com", 1883, 60)

# Jalankan MQTT di thread terpisah agar Flask tetap responsif
threading.Thread(target=mqtt_client.loop_forever, daemon=True).start()

# --- ROUTE WEB ---
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/data')
def get_data():
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM data_sensor ORDER BY id DESC LIMIT 20")
        rows = cursor.fetchall()

        # Pastikan tipe data JSON sesuai kebutuhan front-end (angka -> float, waktu -> string)
        normalized = []
        for r in rows:
            try:
                normalized.append({
                    "id": int(r.get("id")) if r.get("id") is not None else None,
                    "suhu": float(r.get("suhu")) if r.get("suhu") is not None else None,
                    "humidity": float(r.get("humidity")) if r.get("humidity") is not None else None,
                    "lux": float(r.get("lux")) if r.get("lux") is not None else None,
                    "timestamp": (
                        r.get("timestamp").strftime("%Y-%m-%d %H:%M:%S")
                        if isinstance(r.get("timestamp"), datetime)
                        else (str(r.get("timestamp")) if r.get("timestamp") is not None else None)
                    ),
                })
            except Exception as inner_e:
                # Jika ada baris bermasalah, tetap lanjutkan baris lain
                print("⚠️ Gagal normalisasi baris:", r, "error:", inner_e)

        cursor.close()
        conn.close()

        print("📤 Data dikirim ke web (normalized):", normalized)  # <--- debug penting
        return jsonify(normalized)
    except Exception as e:
        print("❌ Error saat mengambil data:", e)
        return jsonify({"error": str(e)})

@app.route('/data_summary')
def get_data_summary():
    """Mengembalikan ringkasan data dalam format yang diminta front-end lama.

    Format JSON yang dikembalikan:
    {
        "suhumax": <float|null>,
        "suhumin": <float|null>,
        "suhurata": <float|null>,
        "nilai_suhu_max_humid_max": [
            {"idx": <int>, "suhu": <float>, "humid": <float>, "kecerahan": <float>, "timestamp": "YYYY-MM-DD HH:MM:SS"}, ...
        ],
        "month_year_max": [ {"month_year": "M-YYYY"}, ... ]
    }
    """
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # Ambil statistik suhu
        cursor.execute("SELECT MAX(suhu) AS suhumax, MIN(suhu) AS suhumin, AVG(suhu) AS suhurata FROM data_sensor")
        stats = cursor.fetchone() or {}
        suhumax = stats.get('suhumax')
        suhumin = stats.get('suhumin')
        suhurata = stats.get('suhurata')

        if suhumax is None:  # tabel kosong
            return jsonify({
                "suhumax": None,
                "suhumin": None,
                "suhurata": None,
                "nilai_suhu_max_humid_max": [],
                "month_year_max": []
            })

        # Baris-baris dengan suhu maksimum
        # Gunakan subquery agar perbandingan dilakukan sepenuhnya di MySQL
        # (menghindari mismatch tipe/precision saat kirim parameter dari Python)
        cursor.execute(
            """
            SELECT id, suhu, humidity, lux, timestamp
            FROM data_sensor
            WHERE suhu = (SELECT MAX(suhu) FROM data_sensor)
            ORDER BY id
            """
        )
        max_rows = cursor.fetchall() or []

        nilai_list = []
        month_year_set = []
        seen_month_year = set()
        for r in max_rows:
            ts_val = r.get('timestamp')
            if isinstance(ts_val, datetime):
                ts_str = ts_val.strftime("%Y-%m-%d %H:%M:%S")
                month_year = f"{ts_val.month}-{ts_val.year}"
            else:
                ts_str = str(ts_val)
                # coba parse jika string
                try:
                    parsed = datetime.strptime(str(ts_val), "%Y-%m-%d %H:%M:%S")
                    month_year = f"{parsed.month}-{parsed.year}"
                except Exception:
                    month_year = None

            nilai_list.append({
                "idx": int(r.get('id')) if r.get('id') is not None else None,
                "suhu_max": float(suhumax) if suhumax is not None else None,
                "suhu_min": float(suhumin) if suhumin is not None else None,
                "suhu_rata": round(float(suhurata), 2) if suhurata is not None else None,
                "timestamp": ts_str
            })

            if month_year and month_year not in seen_month_year:
                seen_month_year.add(month_year)
                month_year_set.append({"month_year": month_year})

        cursor.close()
        conn.close()

        # Rapikan rata-rata (2 desimal)
        suhurata_out = float(suhurata) if suhurata is not None else None
        if suhurata_out is not None:
            suhurata_out = round(suhurata_out, 2)

        return jsonify({
            "suhumax": float(suhumax) if suhumax is not None else None,
            "suhumin": float(suhumin) if suhumin is not None else None,
            "suhurata": suhurata_out,
            "nilai_suhu_max_humid_max": nilai_list,
            "month_year_max": month_year_set
        })
    except Exception as e:
        print("❌ Error summary:", e)
        return jsonify({"error": str(e)})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
