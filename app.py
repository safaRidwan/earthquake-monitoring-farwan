"""Dashboard USGS Kelompok Farwan. Jalankan dengan streamlit run app.py."""
from datetime import timedelta
from math import ceil, floor
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from sqlalchemy import create_engine, text, URL

st.set_page_config(page_title="Farwan • Monitor Gempa", page_icon="🌐", layout="wide")
st.markdown("<style>" + Path(__file__).with_name("style.css").read_text(encoding="utf8") +
            "</style>", unsafe_allow_html=True)

MAG = ["Minor", "Light", "Moderate", "Strong"]
DEP = ["Shallow", "Intermediate", "Deep"]
NA = "Tidak tercatat"
TEAL = "#00877C"
FACT = """SELECT id, event_time, region, place, magnitude, magnitude_category,
          depth_km, depth_category, latitude, longitude, magnitude_type,
          tsunami, alert, event_type, significance
          FROM public.earthquakes_clean ORDER BY event_time DESC NULLS LAST, id"""
AUDIT = """SELECT run_id, run_timestamp, status, window_start_utc, window_end_utc,
           raw_count, clean_count, rejected_count, execution_duration_sec
           FROM public.pipeline_audit_log ORDER BY run_id DESC"""


@st.cache_resource
def engine():
    cfg = st.secrets
    url = URL.create("postgresql+psycopg2", username=cfg["SUPABASE_USER"],
                     password=cfg["SUPABASE_PASSWORD"], host=cfg["SUPABASE_HOST"],
                     port=int(cfg["SUPABASE_PORT"]), database=cfg["SUPABASE_DB"],
                     query={"sslmode": "require"})
    return create_engine(url, pool_size=2, max_overflow=1, pool_pre_ping=True,
                         pool_recycle=300, connect_args={"connect_timeout": 10})


@st.cache_data(ttl=300, max_entries=1, show_spinner="Membaca katalog Supabase…")
def snapshot():
    # One consistent, read-only snapshot. PostgreSQL bypasses the REST row limit.
    with engine().connect().execution_options(isolation_level="REPEATABLE READ") as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        events = pd.read_sql(text(FACT), conn)
        audit = pd.read_sql(text(AUDIT), conn)
    return events, audit, pd.Timestamp.now(tz="UTC")


def number(n):
    return f"{n:,}".replace(",", ".")


def reset():
    for key in list(st.session_state):
        if key.startswith("filter_"):
            del st.session_state[key]


def filters(data):
    dates = data.event_time.dt.date
    lo, hi = dates.min(), dates.max()
    mask = data.event_time.notna()
    with st.sidebar:
        st.markdown("### Filter katalog")
        st.button("Atur ulang", on_click=reset, width="stretch")
        selected = st.date_input("Tanggal kejadian · UTC", (lo, hi), min_value=lo,
                                 max_value=hi, format="DD/MM/YYYY", key="filter_dates")
        if len(selected) != 2:
            st.info("Pilih juga tanggal akhir.")
            return data.iloc[:0]
        start, end = selected
        mask &= (data.event_time >= pd.Timestamp(start, tz="UTC")) & (
            data.event_time < pd.Timestamp(end + timedelta(days=1), tz="UTC"))

        def choose(label, col, order=None):
            values = sorted(data[col].unique())
            options = [v for v in order if v in values] if order else []
            options.extend(v for v in values if v not in options)
            chosen = st.multiselect(label, options, placeholder="Semua",
                                    key="filter_" + col)
            return data[col].isin(chosen) if chosen else True

        mask &= choose("Negara / wilayah", "region")
        for col, label, category, order in [
            ("magnitude", "Magnitudo", "magnitude_category", MAG),
            ("depth_km", "Kedalaman (km)", "depth_category", DEP),
        ]:
            series = data[col].dropna()
            if len(series):
                low, high = float(floor(series.min())), float(ceil(series.max()))
                if high > low:
                    bounds = st.slider(label, low, high, (low, high),
                                       step=0.01 if col == "magnitude" else 0.1,
                                       key="filter_range_" + col)
                    if bounds != (low, high):
                        mask &= data[col].between(*bounds)
                else:
                    st.caption(f"{label} · {low:g}")
            mask &= choose("Kategori " + label.split()[0].lower(), category, order)
        st.markdown("#### Risiko dan jenis")
        mask &= choose("Penanda tsunami", "flag")
        mask &= choose("Level alert", "alert")
        mask &= choose("Tipe kejadian", "event_type")
        st.caption("Rentang penuh mencakup nilai kedalaman kosong. Penanda tsunami USGS tidak memastikan tsunami terjadi.")
    return data.loc[mask]


def chart(fig, height=290, left=12):
    fig.update_layout(height=height, margin=dict(l=left, r=24, t=12, b=18),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(family="Arial", color="#38546A"), showlegend=False,
                      separators=",.", hoverlabel=dict(bgcolor="#10354C", font_color="white"))
    fig.update_xaxes(title=None, automargin=True, showgrid=False)
    fig.update_yaxes(title=None, automargin=True, gridcolor="#E3EDF1", zeroline=False)
    st.plotly_chart(fig, theme=None, width="stretch", config={"displaylogo": False})


def distribution(data, col, title, order, palette):
    with st.container(border=True):
        st.subheader(title)
        counts = data[col].value_counts()
        counts = counts.reindex(order + [v for v in counts.index if v not in order], fill_value=0)
        fig = go.Figure(go.Bar(x=counts.index, y=counts.values, marker_color=palette,
                               text=counts.values, textposition="outside", cliponaxis=False,
                               hovertemplate="%{x} · %{y:,} kejadian<extra></extra>"))
        fig.update_yaxes(range=[0, max(counts.max(), 1)*1.22])
        chart(fig, 245)


def analysis(data):
    with st.container(border=True):
        st.subheader("Frekuensi kejadian")
        period = st.radio("Interval UTC", ["Harian", "Mingguan", "Per jam UTC"],
                          horizontal=True, label_visibility="collapsed")
        if period == "Per jam UTC":
            counts = data.event_time.dt.hour.value_counts().reindex(range(24), fill_value=0)
            st.caption("Akumulasi seluruh hari berdasarkan jam UTC, dari 00 hingga 23.")
        else:
            counts = data.set_index("event_time").resample("D" if period == "Harian" else "W-MON",
                                                           label="left", closed="left").size()
        fig = go.Figure(go.Scatter(x=counts.index, y=counts, mode="lines+markers",
                                   marker_size=5, line=dict(color=TEAL, width=2.5),
                                   fill="tozeroy", fillcolor="rgba(0,135,124,.11)",
                                   hovertemplate="%{x}<br>%{y:,} kejadian<extra></extra>"))
        fig.update_yaxes(rangemode="tozero")
        chart(fig, 265)
    a, b = st.columns(2)
    with a:
        distribution(data, "magnitude_category", "Magnitudo", MAG,
                     ["#568BB3", "#009788", "#E79B34", "#D25748", "#93A4AE"])
        st.caption("Minor < 3 · Light 3–<4 · Moderate 4–<5 · Strong ≥ 5")
    with b:
        distribution(data, "depth_category", "Kedalaman", DEP,
                     ["#26AA9E", "#327BAD", "#364270", "#93A4AE"])
        st.caption("Shallow < 70 km · Intermediate 70–300 km · Deep > 300 km")
    with st.container(border=True):
        st.subheader("10 wilayah dengan kejadian terbanyak")
        st.caption("Peringkat berdasarkan jumlah catatan, bukan tingkat kerusakan.")
        top = data.region.value_counts().head(10).sort_values()
        chart(go.Figure(go.Bar(y=top.index, x=top.values, orientation="h", marker_color=TEAL,
                              text=top.values, textposition="auto",
                              hovertemplate="%{y} · %{x:,}<extra></extra>")), 350)


def map_view(data):
    points = data[data.latitude.between(-90, 90) & data.longitude.between(-180, 180)].copy()
    if points.empty:
        st.info("Tidak ada koordinat yang valid.")
        return
    st.caption(f"{number(len(points))} episentrum · Ukuran titik mengikuti magnitudo. Gunakan zoom dan arahkan kursor untuk detail.")
    points["ukuran"] = (1 + points.magnitude)**2
    points["UTC"] = points.event_time.dt.strftime("%d/%m/%Y %H:%M:%S")
    fig = px.scatter_map(points, lat="latitude", lon="longitude", size="ukuran",
                         size_max=19, color="magnitude_category", hover_name="place",
                         category_orders={"magnitude_category": MAG},
                         color_discrete_map=dict(zip(MAG, ["#3579A5", "#009889", "#E89D21", "#DB4034"])),
                         hover_data={"UTC": True, "magnitude": True, "depth_km": True,
                                     "flag": True, "ukuran": False, "latitude": False, "longitude": False},
                         labels={"magnitude_category":"Kategori", "depth_km":"Kedalaman (km)",
                                 "flag":"Penanda tsunami", "magnitude":"Magnitudo"},
                         map_style="carto-positron", zoom=1, opacity=.7)
    fig.update_layout(height=550, margin=dict(l=0,r=0,t=0,b=0),
                      legend=dict(orientation="h", y=-.05))
    st.plotly_chart(fig, width="stretch", theme=None, config={"displaylogo":False})


def explore(data):
    term = st.text_input("Cari ID, lokasi, atau wilayah", key="filter_search").strip()
    if term:
        data = data.loc[pd.concat([data[c].str.contains(term, case=False, regex=False, na=False)
                                   for c in ("id","place","region")], axis=1).any(axis=1)]
    st.caption(f"{number(len(data))} baris · Pencarian hanya berlaku pada tabel dan berkas CSV.")
    if data.empty:
        st.info("Tidak ditemukan catatan yang cocok.")
        return
    view = data.drop(columns="flag").copy()
    view["event_time"] = view.event_time.dt.strftime("%Y-%m-%d %H:%M:%S.%f UTC")
    st.dataframe(view, hide_index=True, width="stretch", height=440)
    st.download_button("Unduh CSV hasil pencarian", view.to_csv(index=False).encode("utf-8-sig"),
                       "gempa_usgs.csv", "text/csv")


def history(audit):
    st.subheader("Riwayat pipeline")
    st.caption("Semua eksekusi · Waktu UTC · Batas akhir eksklusif · Durasi dalam detik")
    if audit.empty:
        st.info("Belum ada audit.")
        return
    log = audit.copy()
    for col in ("run_timestamp", "window_start_utc", "window_end_utc"):
        log[col] = pd.to_datetime(log[col], utc=True).dt.strftime("%Y-%m-%d %H:%M:%S")
    log["status"] = log.status.fillna(NA)
    st.dataframe(log, width="stretch", hide_index=True)
    st.caption("Status kosong pada catatan lama berarti status belum direkam.")


def main():
    try:
        data, audit, fetched = snapshot()
    except Exception:
        st.error("Gagal membaca Supabase. Periksa lima Streamlit Secrets SUPABASE_HOST, PORT, DB, USER dan PASSWORD dengan awalan SUPABASE_, akses SELECT serta migrasi skema terbaru.")
        if st.button("Coba kembali"):
            engine.clear()
            st.rerun()
        return
    st.markdown('<div class="mast"><small>FARWAN &nbsp; / &nbsp; KATALOG USGS</small>'
                '<h1>Monitor gempa global</h1><span>Observasi seismik · Waktu UTC</span></div>',
                unsafe_allow_html=True)
    st.sidebar.caption("FARWAN   /   IPSD")
    if st.sidebar.button("Muat ulang data", width="stretch"):
        snapshot.clear()
        reset()
        st.rerun()
    st.sidebar.caption(f"Dibaca {fetched:%d/%m/%Y %H:%M} UTC · Cache 5 menit")
    data["event_time"] = pd.to_datetime(data.event_time, utc=True, errors="coerce")
    if not data.event_time.notna().any():
        st.info("Belum ada kejadian dengan waktu valid.")
        history(audit)
        return
    for col in ["depth_km","latitude","longitude","magnitude"]:
        data[col] = pd.to_numeric(data[col], errors="coerce")
    for col in ["region","place","alert","event_type","magnitude_category","depth_category"]:
        data[col] = data[col].astype("string").str.strip().replace("", NA).fillna(NA)
    data["flag"] = data.tsunami.map({1:"Ya", 0:"Tidak"}).fillna(NA)
    subset = filters(data)
    st.caption(f"Katalog {data.event_time.min():%d/%m/%Y} – {data.event_time.max():%d/%m/%Y %H:%M} UTC    •    Sumber USGS melalui Supabase")
    metrics = [("Hasil filter", number(len(subset))), ("Total database", number(len(data))),
               ("Magnitudo tertinggi", f"{subset.magnitude.max():.2f}" if len(subset) else "—"),
               ("Penanda tsunami", number((subset.flag == "Ya").sum()))]
    for col, (label, value) in zip(st.columns(4), metrics):
        col.metric(label, value)
    page = st.radio("Tampilan", ["Analisis", "Peta episentrum", "Jelajah data", "Riwayat pipeline"],
                    horizontal=True, label_visibility="collapsed", key="navigation")
    if page == "Riwayat pipeline":
        history(audit)
    elif subset.empty:
        st.info("Tidak ada kejadian untuk pilihan ini. Perluas rentang atau atur ulang filter.")
    else:
        {"Analisis": analysis, "Peta episentrum": map_view, "Jelajah data": explore}[page](subset)


if __name__ == "__main__":
    main()
