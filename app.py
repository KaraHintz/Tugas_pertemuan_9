"""
SC-DATA: Smart Campus Data & AI Assistant
Modul 9 - Event Monitor Dashboard
Sistem Basis Data Modern dan Arsitektur Data SIAP AI
"""

import streamlit as st
import pandas as pd
import sqlite3
import os
import datetime
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import warnings
warnings.filterwarnings("ignore")

# ─────────────────────────────────────────────
# KONFIGURASI & KONSTANTA
# ─────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
CSV_PATH = os.path.join(DATA_DIR, "kehadiran_event.csv")
DB_PATH  = os.path.join(BASE_DIR, "sc_data.db")

STATUS_COLORS = {
    "hadir" : "#22c55e",
    "izin"  : "#f59e0b",
    "sakit" : "#3b82f6",
    "alfa"  : "#ef4444",
}

# ─────────────────────────────────────────────
# DATABASE SETUP (SQLite sebagai pengganti DuckDB)
# ─────────────────────────────────────────────
def get_connection():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    return conn

def init_db():
    """Inisialisasi tabel kehadiran_event dan event_log."""
    conn = get_connection()
    cur  = conn.cursor()

    # Tabel utama kehadiran
    cur.execute("""
        CREATE TABLE IF NOT EXISTS kehadiran_event (
            event_id     TEXT PRIMARY KEY,
            nim          TEXT NOT NULL,
            kode_mk      TEXT NOT NULL,
            waktu_event  TEXT NOT NULL,
            status_hadir TEXT NOT NULL,
            loaded_at    TEXT
        )
    """)

    # Tabel event_log: catat setiap aksi Load
    cur.execute("""
        CREATE TABLE IF NOT EXISTS event_log (
            log_id       INTEGER PRIMARY KEY AUTOINCREMENT,
            aksi         TEXT NOT NULL,
            jumlah_event INTEGER,
            keterangan   TEXT,
            timestamp    TEXT
        )
    """)

    conn.commit()
    conn.close()

def load_events_to_db(df: pd.DataFrame) -> int:
    """Muat DataFrame ke DB; kembalikan jumlah baris baru."""
    conn   = get_connection()
    cur    = conn.cursor()
    count  = 0
    now    = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    for _, row in df.iterrows():
        try:
            cur.execute("""
                INSERT OR IGNORE INTO kehadiran_event
                    (event_id, nim, kode_mk, waktu_event, status_hadir, loaded_at)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                str(row["event_id"]),
                str(row["nim"]),
                str(row["kode_mk"]),
                str(row["waktu_event"]),
                str(row["status_hadir"]),
                now,
            ))
            if cur.rowcount > 0:
                count += 1
        except Exception as e:
            st.warning(f"Baris {row['event_id']} gagal: {e}")

    conn.commit()

    # Tulis event_log
    cur.execute("""
        INSERT INTO event_log (aksi, jumlah_event, keterangan, timestamp)
        VALUES (?, ?, ?, ?)
    """, ("LOAD_EVENT", count, f"Batch load dari CSV: {count} event baru",
          datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    conn.commit()
    conn.close()
    return count

def fetch_all_events() -> pd.DataFrame:
    conn = get_connection()
    df   = pd.read_sql_query(
        "SELECT * FROM kehadiran_event ORDER BY waktu_event DESC",
        conn
    )
    conn.close()
    return df

def fetch_latest_events(n=10) -> pd.DataFrame:
    conn = get_connection()
    df   = pd.read_sql_query(
        f"SELECT * FROM kehadiran_event ORDER BY waktu_event DESC LIMIT {n}",
        conn
    )
    conn.close()
    return df

def fetch_rekap() -> pd.DataFrame:
    conn = get_connection()
    df   = pd.read_sql_query("""
        SELECT
            status_hadir,
            COUNT(*) AS jumlah
        FROM kehadiran_event
        GROUP BY status_hadir
        ORDER BY jumlah DESC
    """, conn)
    conn.close()
    return df

def fetch_rekap_per_mk() -> pd.DataFrame:
    conn = get_connection()
    df   = pd.read_sql_query("""
        SELECT
            kode_mk,
            status_hadir,
            COUNT(*) AS jumlah
        FROM kehadiran_event
        GROUP BY kode_mk, status_hadir
        ORDER BY kode_mk, status_hadir
    """, conn)
    conn.close()
    return df

def fetch_event_log() -> pd.DataFrame:
    conn = get_connection()
    df   = pd.read_sql_query(
        "SELECT * FROM event_log ORDER BY timestamp DESC LIMIT 20",
        conn
    )
    conn.close()
    return df

def count_total_db() -> int:
    conn = get_connection()
    cur  = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM kehadiran_event")
    n    = cur.fetchone()[0]
    conn.close()
    return n

# ─────────────────────────────────────────────
# VISUALISASI
# ─────────────────────────────────────────────
def plot_status_bar(rekap_df: pd.DataFrame):
    """Bar chart rekap status kehadiran."""
    if rekap_df.empty:
        return None
    fig, ax = plt.subplots(figsize=(7, 3.5))
    fig.patch.set_facecolor("#0f172a")
    ax.set_facecolor("#1e293b")

    statuses = rekap_df["status_hadir"].tolist()
    jumlah   = rekap_df["jumlah"].tolist()
    colors   = [STATUS_COLORS.get(s, "#94a3b8") for s in statuses]

    bars = ax.bar(statuses, jumlah, color=colors, width=0.55, zorder=3)
    ax.bar_label(bars, padding=4, color="#f8fafc", fontsize=11, fontweight="bold")

    ax.set_title("Rekap Status Kehadiran", color="#f8fafc", fontsize=13, fontweight="bold", pad=12)
    ax.set_xlabel("Status", color="#94a3b8", fontsize=10)
    ax.set_ylabel("Jumlah Event", color="#94a3b8", fontsize=10)
    ax.tick_params(colors="#cbd5e1")
    for spine in ax.spines.values():
        spine.set_edgecolor("#334155")
    ax.yaxis.grid(True, color="#334155", linestyle="--", alpha=0.6, zorder=0)
    ax.set_axisbelow(True)
    plt.tight_layout()
    return fig

def plot_mk_stacked(per_mk_df: pd.DataFrame):
    """Stacked bar chart kehadiran per mata kuliah."""
    if per_mk_df.empty:
        return None

    pivot = per_mk_df.pivot_table(
        index="kode_mk", columns="status_hadir",
        values="jumlah", aggfunc="sum", fill_value=0
    )

    status_order = ["hadir", "izin", "sakit", "alfa"]
    for s in status_order:
        if s not in pivot.columns:
            pivot[s] = 0
    pivot = pivot[status_order]

    fig, ax = plt.subplots(figsize=(9, 4))
    fig.patch.set_facecolor("#0f172a")
    ax.set_facecolor("#1e293b")

    bottom = [0] * len(pivot)
    for s in status_order:
        vals = pivot[s].tolist()
        ax.bar(
            pivot.index.tolist(), vals,
            bottom=bottom,
            color=STATUS_COLORS[s],
            label=s.capitalize(),
            width=0.55, zorder=3
        )
        bottom = [b + v for b, v in zip(bottom, vals)]

    ax.set_title("Kehadiran per Mata Kuliah", color="#f8fafc", fontsize=13, fontweight="bold", pad=12)
    ax.set_xlabel("Kode MK", color="#94a3b8", fontsize=10)
    ax.set_ylabel("Jumlah Event", color="#94a3b8", fontsize=10)
    ax.tick_params(colors="#cbd5e1")
    for spine in ax.spines.values():
        spine.set_edgecolor("#334155")
    ax.yaxis.grid(True, color="#334155", linestyle="--", alpha=0.6, zorder=0)
    ax.set_axisbelow(True)

    patches = [mpatches.Patch(color=STATUS_COLORS[s], label=s.capitalize()) for s in status_order]
    ax.legend(handles=patches, facecolor="#1e293b", edgecolor="#475569",
              labelcolor="#f8fafc", fontsize=9, loc="upper right")
    plt.tight_layout()
    return fig

def plot_pie_status(rekap_df: pd.DataFrame):
    """Pie chart proporsi status."""
    if rekap_df.empty:
        return None
    fig, ax = plt.subplots(figsize=(4.5, 4.5))
    fig.patch.set_facecolor("#0f172a")
    ax.set_facecolor("#0f172a")

    labels = rekap_df["status_hadir"].tolist()
    sizes  = rekap_df["jumlah"].tolist()
    colors = [STATUS_COLORS.get(s, "#94a3b8") for s in labels]
    explode = [0.04] * len(labels)

    wedges, texts, autotexts = ax.pie(
        sizes, labels=labels, colors=colors,
        autopct="%1.1f%%", startangle=140,
        explode=explode,
        textprops={"color": "#f8fafc", "fontsize": 10},
        wedgeprops={"linewidth": 1.5, "edgecolor": "#0f172a"},
        pctdistance=0.78,
    )
    for at in autotexts:
        at.set_fontsize(9)
        at.set_fontweight("bold")
        at.set_color("#0f172a")

    ax.set_title("Proporsi Status", color="#f8fafc", fontsize=12, fontweight="bold", pad=8)
    plt.tight_layout()
    return fig

# ─────────────────────────────────────────────
# STREAMLIT UI
# ─────────────────────────────────────────────
def main():
    st.set_page_config(
        page_title="SC-DATA | Event Monitor",
        page_icon="🎓",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    # ── Custom CSS ────────────────────────────
    st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');

    html, body, [class*="css"] { font-family: 'Inter', sans-serif; }

    .stApp { background-color: #0f172a; color: #e2e8f0; }

    .metric-card {
        background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
        border: 1px solid #334155;
        border-radius: 12px;
        padding: 1.2rem 1.5rem;
        text-align: center;
        transition: border-color .2s;
    }
    .metric-card:hover { border-color: #38bdf8; }
    .metric-label { font-size: 0.75rem; color: #94a3b8; text-transform: uppercase; letter-spacing: .08em; margin-bottom: .4rem; }
    .metric-value { font-size: 2.2rem; font-weight: 700; color: #38bdf8; font-family: 'JetBrains Mono', monospace; }
    .metric-sub   { font-size: 0.72rem; color: #64748b; margin-top: .3rem; }

    .status-hadir  { color: #22c55e; font-weight: 600; }
    .status-izin   { color: #f59e0b; font-weight: 600; }
    .status-sakit  { color: #3b82f6; font-weight: 600; }
    .status-alfa   { color: #ef4444; font-weight: 600; }

    .section-header {
        font-size: 1rem; font-weight: 600; color: #38bdf8;
        border-left: 3px solid #38bdf8; padding-left: .6rem;
        margin: 1.2rem 0 .7rem 0;
    }
    .timestamp-badge {
        background: #1e293b; border: 1px solid #334155; border-radius: 8px;
        padding: .4rem .8rem; font-family: 'JetBrains Mono', monospace;
        font-size: .78rem; color: #94a3b8; display: inline-block;
    }
    .stButton > button {
        background: linear-gradient(135deg, #0ea5e9, #38bdf8);
        color: #0f172a; font-weight: 700; border: none; border-radius: 8px;
        padding: .55rem 1.6rem; font-size: .9rem; transition: all .2s;
        width: 100%;
    }
    .stButton > button:hover { transform: translateY(-1px); box-shadow: 0 4px 20px #0ea5e950; }
    div[data-testid="stDataFrame"] { border-radius: 8px; overflow: hidden; }
    </style>
    """, unsafe_allow_html=True)

    # ── Init DB ───────────────────────────────
    init_db()

    # ── Sidebar ───────────────────────────────
    with st.sidebar:
        st.markdown("## 🎓 SC-DATA")
        st.markdown("**Smart Campus Data & AI Assistant**")
        st.markdown("---")
        st.markdown("### 📋 Modul 9")
        st.markdown("**Event Monitor Dashboard**")
        st.markdown("""
        **Konsep:**
        - 🔄 **Batch**: CSV diproses sekali penuh
        - 🌊 **Streaming**: Event real-time (Kafka)
        - ⏱️ **Near Real-Time**: Simulasi refresh berkala

        > Dashboard ini mensimulasikan **near real-time**: user memicu load data baru secara manual, seolah terjadi refresh otomatis tiap interval waktu.
        """)
        st.markdown("---")
        st.markdown("**Navigasi:**")
        menu = st.radio("", [
            "📊 Dashboard Utama",
            "📋 Event Log",
            "ℹ️ Penjelasan Konsep",
        ], label_visibility="collapsed")
        st.markdown("---")
        total_db = count_total_db()
        st.markdown(f"**Total event di DB:** `{total_db}`")
        now_str  = datetime.datetime.now().strftime("%H:%M:%S")
        st.markdown(f"<div class='timestamp-badge'>🕐 {now_str}</div>", unsafe_allow_html=True)

    # ── HEADER ────────────────────────────────
    st.markdown("""
    <h1 style='color:#f8fafc;margin-bottom:0;font-size:2rem;'>
        🎓 <span style='color:#38bdf8;'>SC-DATA</span> — Event Monitor Dashboard
    </h1>
    <p style='color:#64748b;margin-top:.3rem;font-size:.9rem;'>
        Modul 9 · Sistem Basis Data Modern dan Arsitektur Data SIAP AI
    </p>
    """, unsafe_allow_html=True)
    st.markdown("---")

    # ─────────────────────────────────────────
    if menu == "📊 Dashboard Utama":
        _render_dashboard()
    elif menu == "📋 Event Log":
        _render_event_log()
    elif menu == "ℹ️ Penjelasan Konsep":
        _render_konsep()

# ─────────────────────────────────────────────
def _render_dashboard():
    # ── Tombol Load Event Baru ────────────────
    col_btn, col_info = st.columns([1, 3])
    with col_btn:
        load_clicked = st.button("🔄 Load Event Baru")
    with col_info:
        total_db = count_total_db()
        st.markdown(
            f"<div style='padding:.6rem 0;color:#94a3b8;font-size:.9rem;'>"
            f"Event tersimpan di DB: <b style='color:#38bdf8;'>{total_db}</b> &nbsp;|&nbsp; "
            f"Update terakhir: <b style='color:#f8fafc;'>"
            f"{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</b></div>",
            unsafe_allow_html=True
        )

    if load_clicked:
        if not os.path.exists(CSV_PATH):
            st.error(f"File CSV tidak ditemukan: `{CSV_PATH}`")
        else:
            try:
                df_csv = pd.read_csv(CSV_PATH)
                # Validasi kolom wajib
                required = {"event_id", "nim", "kode_mk", "waktu_event", "status_hadir"}
                missing  = required - set(df_csv.columns)
                if missing:
                    st.error(f"Kolom wajib tidak ditemukan: {missing}")
                else:
                    new_count = load_events_to_db(df_csv)
                    if new_count > 0:
                        st.success(f"✅ {new_count} event baru berhasil dimuat ke database!")
                    else:
                        st.info("ℹ️ Semua event sudah ada di database (tidak ada data baru).")
                    st.rerun()
            except Exception as e:
                st.error(f"Gagal membaca CSV: {e}")

    # ── Ambil Data ────────────────────────────
    df_all    = fetch_all_events()
    df_latest = fetch_latest_events(10)
    df_rekap  = fetch_rekap()
    df_mk     = fetch_rekap_per_mk()

    if df_all.empty:
        st.warning("⚠️ Belum ada event di database. Klik **Load Event Baru** untuk memuat data.")
        return

    # ── Metrik Utama ──────────────────────────
    total   = len(df_all)
    hadir_n = int(df_rekap.loc[df_rekap.status_hadir=="hadir","jumlah"].sum()) if "hadir" in df_rekap.status_hadir.values else 0
    izin_n  = int(df_rekap.loc[df_rekap.status_hadir=="izin","jumlah"].sum())  if "izin"  in df_rekap.status_hadir.values else 0
    sakit_n = int(df_rekap.loc[df_rekap.status_hadir=="sakit","jumlah"].sum()) if "sakit" in df_rekap.status_hadir.values else 0
    alfa_n  = int(df_rekap.loc[df_rekap.status_hadir=="alfa","jumlah"].sum())  if "alfa"  in df_rekap.status_hadir.values else 0
    pct     = f"{round(hadir_n/total*100,1)}%" if total else "0%"

    st.markdown("<div class='section-header'>📈 Ringkasan Kehadiran</div>", unsafe_allow_html=True)
    c1, c2, c3, c4, c5 = st.columns(5)
    for col, label, val, sub in [
        (c1, "Total Event",  total,   "seluruh data"),
        (c2, "Hadir",        hadir_n, f"{pct} dari total"),
        (c3, "Izin",         izin_n,  "terkonfirmasi"),
        (c4, "Sakit",        sakit_n, "keterangan sakit"),
        (c5, "Alfa",         alfa_n,  "tanpa keterangan"),
    ]:
        with col:
            st.markdown(f"""
            <div class='metric-card'>
                <div class='metric-label'>{label}</div>
                <div class='metric-value'>{val}</div>
                <div class='metric-sub'>{sub}</div>
            </div>
            """, unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    # ── Grafik ────────────────────────────────
    st.markdown("<div class='section-header'>📊 Grafik Kehadiran</div>", unsafe_allow_html=True)
    gcol1, gcol2, gcol3 = st.columns([2.5, 3.5, 2])

    with gcol1:
        fig_bar = plot_status_bar(df_rekap)
        if fig_bar:
            st.pyplot(fig_bar, use_container_width=True)
            plt.close(fig_bar)

    with gcol2:
        fig_mk = plot_mk_stacked(df_mk)
        if fig_mk:
            st.pyplot(fig_mk, use_container_width=True)
            plt.close(fig_mk)

    with gcol3:
        fig_pie = plot_pie_status(df_rekap)
        if fig_pie:
            st.pyplot(fig_pie, use_container_width=True)
            plt.close(fig_pie)

    # ── Rekap Tabel ───────────────────────────
    st.markdown("<div class='section-header'>📋 Rekap per Status</div>", unsafe_allow_html=True)
    rc1, rc2 = st.columns([1, 2])
    with rc1:
        df_rekap_display = df_rekap.copy()
        df_rekap_display.columns = ["Status Hadir", "Jumlah"]
        df_rekap_display["Persentase"] = (df_rekap_display["Jumlah"] / total * 100).round(1).astype(str) + "%"
        st.dataframe(df_rekap_display, use_container_width=True, hide_index=True)

    with rc2:
        df_mk_pivot = df_mk.pivot_table(
            index="kode_mk", columns="status_hadir",
            values="jumlah", aggfunc="sum", fill_value=0
        )
        df_mk_pivot.columns.name = None
        df_mk_pivot.index.name   = "Kode MK"
        df_mk_pivot = df_mk_pivot.reset_index()
        st.dataframe(df_mk_pivot, use_container_width=True, hide_index=True)

    # ── 10 Event Terbaru ──────────────────────
    st.markdown("<div class='section-header'>🕐 10 Event Terbaru</div>", unsafe_allow_html=True)

    def style_status(val):
        colors = {"hadir":"#22c55e","izin":"#f59e0b","sakit":"#3b82f6","alfa":"#ef4444"}
        c = colors.get(val.lower(), "#94a3b8")
        return f"color: {c}; font-weight: 600"

    display_cols = ["event_id", "nim", "kode_mk", "waktu_event", "status_hadir"]
    df_show = df_latest[display_cols].rename(columns={
        "event_id":"Event ID","nim":"NIM","kode_mk":"Kode MK",
        "waktu_event":"Waktu Event","status_hadir":"Status"
    })
    styled = df_show.style.applymap(style_status, subset=["Status"])
    st.dataframe(styled, use_container_width=True, hide_index=True)

    # ── Timestamp Update ──────────────────────
    st.markdown(
        f"<p style='color:#475569;font-size:.8rem;text-align:right;'>"
        f"⏱️ Timestamp update terakhir: "
        f"<code style='color:#38bdf8;'>{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</code></p>",
        unsafe_allow_html=True
    )

def _render_event_log():
    st.markdown("<div class='section-header'>📋 Event Log (Riwayat Aktivitas)</div>", unsafe_allow_html=True)
    st.markdown("""
    Tabel di bawah mencatat setiap aksi **Load Event** yang dilakukan, 
    termasuk jumlah event yang berhasil dimuat dan timestamp-nya.
    """)
    df_log = fetch_event_log()
    if df_log.empty:
        st.info("Belum ada aktivitas tercatat. Klik 'Load Event Baru' di Dashboard Utama.")
    else:
        df_log.columns = ["ID Log","Aksi","Jumlah Event","Keterangan","Timestamp"]
        st.dataframe(df_log, use_container_width=True, hide_index=True)

    st.markdown("---")
    st.markdown("### 🗄️ Query SQL — Contoh DuckDB / SQLite")
    st.code("""
-- Rekap status kehadiran
SELECT status_hadir, COUNT(*) AS jumlah
FROM kehadiran_event
GROUP BY status_hadir
ORDER BY jumlah DESC;

-- Kehadiran per mata kuliah
SELECT kode_mk, status_hadir, COUNT(*) AS jumlah
FROM kehadiran_event
GROUP BY kode_mk, status_hadir
ORDER BY kode_mk;

-- 10 event terbaru
SELECT * FROM kehadiran_event
ORDER BY waktu_event DESC
LIMIT 10;

-- Persentase kehadiran
SELECT
    status_hadir,
    COUNT(*) AS jumlah,
    ROUND(COUNT(*) * 100.0 / (SELECT COUNT(*) FROM kehadiran_event), 1) AS persen
FROM kehadiran_event
GROUP BY status_hadir;
    """, language="sql")

def _render_konsep():
    st.markdown("## 📚 Penjelasan Konsep: Batch vs Streaming vs Near Real-Time")
    st.markdown("---")

    col1, col2, col3 = st.columns(3)

    with col1:
        st.markdown("### 🗂️ Batch Processing")
        st.markdown("""
**Definisi:**  
Data dikumpulkan dalam periode tertentu, lalu diproses sekaligus dalam satu sesi besar.

**Karakteristik:**
- ⏰ Dijalankan terjadwal (misal: tiap malam)
- 📦 Volume data besar
- 🐢 Latensi tinggi (jam–hari)
- 💰 Biaya komputasi lebih efisien

**Contoh di SC-DATA:**
- Export kehadiran mingguan ke Excel
- Rekap nilai semester
- Laporan bulanan absensi

**Tools:**  
Apache Spark, Hadoop MapReduce, cron job Python
        """)

    with col2:
        st.markdown("### 🌊 Streaming (Real-Time)")
        st.markdown("""
**Definisi:**  
Data diproses **segera** saat event terjadi, tanpa delay signifikan.

**Karakteristik:**
- ⚡ Latensi sangat rendah (ms–detik)
- 🔄 Proses data terus-menerus
- 🛠️ Infrastruktur lebih kompleks
- 💸 Biaya lebih tinggi

**Contoh di SC-DATA:**
- Tap kartu masuk langsung tercatat
- Notifikasi real-time ke dosen
- Alert jika kehadiran < 75%

**Tools:**  
Apache Kafka, Apache Flink, AWS Kinesis
        """)

    with col3:
        st.markdown("### ⏱️ Near Real-Time (Simulasi)")
        st.markdown("""
**Definisi:**  
Data diproses dengan **sedikit delay** (detik–menit), bukan seketika, tapi lebih cepat dari batch.

**Karakteristik:**
- 🕐 Latensi rendah (1–60 detik)
- 🔁 Refresh berkala
- ⚖️ Keseimbangan biaya vs kecepatan
- ✅ Lebih mudah diimplementasi

**Contoh di SC-DATA:**
- Dashboard ini! Refresh manual / tiap X detik
- Rekap kehadiran tiap 5 menit
- Update status setelah batch kecil

**Tools:**  
CSV polling, SQLite, Streamlit st.rerun()
        """)

    st.markdown("---")
    st.markdown("## 🔄 Alur Event Masuk — SC-DATA Modul 9")
    st.code("""
[Mahasiswa Tap/Scan] 
      ↓
[Event ditulis ke kehadiran_event.csv]
      ↓
[Tombol "Load Event Baru" diklik]  ← Simulasi near real-time trigger
      ↓
[Validasi Kolom & Format Data]
      ↓
[INSERT ke SQLite / DuckDB]  ← INSERT OR IGNORE (deduplication)
      ↓
[Catat ke event_log]
      ↓
[Dashboard diperbarui: Tabel + Grafik + Metrik]
      ↓
[Timestamp update terakhir diperbarui]
    """, language="text")

    st.markdown("---")
    st.markdown("## 📋 Pseudocode Streamlit + DuckDB/SQLite")
    st.code("""
# PSEUDOCODE: SC-DATA Modul 9 — Event Monitor Dashboard

# 1. INISIALISASI
init_db()  # Buat tabel kehadiran_event & event_log jika belum ada

# 2. UI UTAMA
display_header("Event Monitor Dashboard")
display_sidebar(total_events, last_update)

# 3. TOMBOL LOAD
if button_clicked("Load Event Baru"):
    df = read_csv("kehadiran_event.csv")
    validate_columns(df, required=["event_id","nim","kode_mk","waktu_event","status_hadir"])
    
    n_new = load_to_db(df)
    # → INSERT OR IGNORE untuk deduplication
    # → Catat ke event_log: (aksi, jumlah, timestamp)
    
    show_success(f"{n_new} event baru dimuat")
    st.rerun()  # Refresh dashboard

# 4. TAMPILKAN METRIK
total, hadir, izin, sakit, alfa = query_rekap(db)
display_metric_cards(total, hadir, izin, sakit, alfa)

# 5. GRAFIK
rekap_df  = query("SELECT status_hadir, COUNT(*) FROM kehadiran_event GROUP BY 1")
per_mk_df = query("SELECT kode_mk, status_hadir, COUNT(*) ... GROUP BY 1,2")
plot_bar_chart(rekap_df)
plot_stacked_bar(per_mk_df)
plot_pie_chart(rekap_df)

# 6. TABEL 10 EVENT TERBARU
df_latest = query("SELECT * FROM kehadiran_event ORDER BY waktu_event DESC LIMIT 10")
display_table(df_latest, color_coded_status=True)

# 7. EVENT LOG
df_log = query("SELECT * FROM event_log ORDER BY timestamp DESC LIMIT 20")
display_table(df_log)
    """, language="python")

    st.markdown("---")
    st.markdown("## ✅ Checklist Validasi Dosen")
    checklist = [
        ("Minimal 30 event tersedia di CSV", True),
        ("Event dapat dimuat bertahap (tanpa duplikasi)", True),
        ("Grafik status hadir/izin/sakit/alfa tampil", True),
        ("event_log terisi setiap kali Load diklik", True),
        ("Mahasiswa dapat menjelaskan simulasi near real-time", True),
        ("Tabel 10 event terbaru tampil dengan warna status", True),
        ("Metrik total, hadir, izin, sakit, alfa tampil", True),
        ("Timestamp update terakhir tampil", True),
    ]
    for item, done in checklist:
        icon = "✅" if done else "⬜"
        st.markdown(f"{icon} {item}")


if __name__ == "__main__":
    main()
