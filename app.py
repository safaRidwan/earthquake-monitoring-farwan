from pathlib import Path
from urllib.parse import quote
from datetime import date, datetime, time, timedelta, timezone
import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError
from streamlit.errors import StreamlitSecretNotFoundError

st.set_page_config(page_title="Gempa USGS", layout="wide")
st.html(Path(__file__).with_name("style.css"))

END_DATE_UTC = date(2027, 1, 1)
MAGNITUDE_CATEGORIES = ["Minor", "Light", "Moderate", "Strong"]


def icon_image(path, color, *, waveform=False):
    box = "0 0 460 140" if waveform else "0 0 24 24"
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}" preserveAspectRatio="none"
        fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <path d="{path}"/></svg>"""
    return f"data:image/svg+xml,{quote(svg)}"


def overview(period=""):
    wave = icon_image(
        "M0 70H37l4 -3 4 6 5 -3H82l5 -8 4 14 6 -6H120 L127 55 133 87 140 36 146 106 153 64 160 74 167 70H192 "
        "L198 59 204 82 210 46 217 96 224 9 232 132 240 27 247 108 254 53 260 86 266 62 272 74 "
        "278 70H296l6 -12 6 23 7 -16 5 5H342l6 -6 6 10 6 -4H390l4 -3 4 6 5 -3H460",
        "#5de4c7", waveform=True,
    )
    st.html(f"""
        <div class="overview">
            <div class="source">USGS &nbsp; / &nbsp; MONITOR GEMPA</div>
            <h1>Aktivitas seismik global</h1>
            <div class="period">{period}</div>
            <img class="waveform" src="{wave}" alt="">
        </div>
    """)


def summary(label, value, icon, accent, tint):
    st.html(f"""
        <div class="summary" style="--tint:{tint}">
            <img src="{icon_image(icon, accent)}" alt="">
            <div>{label}<strong>{value}</strong></div>
        </div>
    """)


header = st.empty()
with header:
    overview()


@st.cache_resource
def database():
    secrets = st.secrets
    keys = ("SUPABASE_HOST", "SUPABASE_PORT", "SUPABASE_DB", "SUPABASE_USER", "SUPABASE_PASSWORD")
    if any(not secrets.get(key) for key in keys) or secrets["SUPABASE_PASSWORD"] == "GANTI_PASSWORD_DATABASE":
        raise ValueError("Secrets belum lengkap")
    url = URL.create(drivername="postgresql+psycopg2",
        host=secrets["SUPABASE_HOST"], port=int(secrets["SUPABASE_PORT"]),
        database=secrets["SUPABASE_DB"], username=secrets["SUPABASE_USER"],
        password=secrets["SUPABASE_PASSWORD"], query={"sslmode": "require"})
    return create_engine(url, pool_pre_ping=True, pool_size=3, max_overflow=2,
                         connect_args={"connect_timeout": 10}, hide_parameters=True)


def read_data(loader, *args):
    try:
        return loader(*args)
    except (StreamlitSecretNotFoundError, KeyError, ValueError, TypeError):
        st.error("Periksa lima nilai SUPABASE di Streamlit Secrets, termasuk port dan password database.")
    except SQLAlchemyError:
        st.error("Data belum dapat dibaca. Periksa Session Pooler, koneksi, tabel, dan izin SELECT.")
    st.stop()


@st.cache_data(ttl=300)
def date_bounds():
    with database().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        first, last = conn.execute(text("""
            SELECT MIN(event_time), MAX(event_time) FROM public.earthquakes_clean
            WHERE event_time < :stop
        """), {"stop": datetime.combine(END_DATE_UTC + timedelta(days=1), time.min, timezone.utc)}).one()
    if first is None:
        return None, None
    return first.astimezone(timezone.utc).date(), last.astimezone(timezone.utc).date()

@st.cache_data(ttl=300, max_entries=32)
def load_data(first, last, min_mag, location, categories):
    params = {
        "min_mag": min_mag,
        "start": datetime.combine(first, time.min, timezone.utc),
        "stop": datetime.combine(last + timedelta(days=1), time.min, timezone.utc),
    }
    filters = """FROM public.earthquakes_clean
                 WHERE event_time >= :start AND event_time < :stop
                   AND magnitude >= :min_mag"""
    if categories:
        filters += " AND magnitude_category = ANY(:categories)"
        params["categories"] = categories
    if location:
        filters += " AND strpos(lower(place), lower(:location)) > 0"
        params["location"] = location
    with database().connect().execution_options(isolation_level="REPEATABLE READ") as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        summaries = []
        for key in ("magnitude_category", "depth_category"):
            query = text(f"""
                SELECT {key}, COUNT(*) AS total_events,
                       AVG(magnitude) AS average_magnitude,
                       MAX(magnitude) AS maximum_magnitude,
                       AVG(depth_km) AS average_depth_km
                {filters} GROUP BY {key}
            """)
            summaries.append(pd.read_sql(query, conn, params=params))
        events = pd.read_sql(text(f"""
            SELECT event_time AT TIME ZONE 'UTC' AS event_time_utc, place, magnitude, magnitude_category,
                   depth_km, latitude, longitude, event_type
            {filters} ORDER BY event_time DESC, id LIMIT 1000
        """), conn, params=params)
        audit = pd.read_sql(text("SELECT * FROM public.pipeline_audit_log ORDER BY run_id DESC LIMIT 10"), conn)
    return audit, *summaries, events

earliest, latest = read_data(date_bounds)
if earliest is None:
    st.info("Belum ada kejadian dengan waktu yang valid.")
    st.stop()
filter_icon = icon_image("M3 7h4m4 0h10M3 17h10m4 0h4M7 4v6m10 4v6", "#007d73")
st.sidebar.html(f"""
    <div class="filter-heading">
        <img src="{filter_icon}" alt="">
        Filter data
    </div>
""")
selected = st.sidebar.date_input(
    "Rentang tanggal (UTC)", value=(earliest, END_DATE_UTC),
    min_value=earliest, max_value=END_DATE_UTC, format="DD/MM/YYYY",
    help="Tanggal awal dan akhir ikut dihitung. Pilih tanggal yang sama dua kali untuk satu hari."
)
if latest < END_DATE_UTC:
    st.sidebar.caption(f"Kejadian terakhir di database: {latest:%d/%m/%Y} UTC")
min_mag = st.sidebar.slider(
    "Magnitudo minimum", min_value=0.0, max_value=10.0, value=0.0, step=0.1,
    help="Tampilkan kejadian dengan magnitudo sama dengan atau di atas nilai ini."
)
categories = st.sidebar.multiselect(
    "Kategori magnitudo", MAGNITUDE_CATEGORIES, placeholder="Semua kategori",
    help="Pilih satu atau beberapa kategori. Kosongkan untuk menampilkan semua kategori."
)
location = st.sidebar.text_input(
    "Cari lokasi", placeholder="Contoh: Indonesia",
    help="Cari sebagian nama lokasi tanpa membedakan huruf besar dan kecil."
).strip()
if len(selected) != 2:
    st.info("Lengkapi tanggal awal dan akhir di sidebar.")
    st.stop()
first, last = selected
audit, magnitudes, depths, events = read_data(load_data, first, last, min_mag, location, categories)
with header:
    overview(f"{first:%d/%m/%Y} – {last:%d/%m/%Y} &nbsp; UTC")
if events.empty:
    st.info("Tidak ada kejadian yang cocok. Coba ubah rentang tanggal, magnitudo minimum, kategori, atau lokasi.")
    st.stop()
total = magnitudes["total_events"].sum()
average = (magnitudes["average_magnitude"] * magnitudes["total_events"]).sum() / total
maximum = magnitudes["maximum_magnitude"].max()
cards = st.columns(3)
with cards[0]:
    summary("Jumlah kejadian", f"{total:,}", "M2 12h5l3-9 4 18 3-9h5", "#007d73", "#def7f1")
with cards[1]:
    summary("Rata-rata magnitudo", f"{average:.2f}", "M5 20V10M12 20V4M19 20v-7", "#346aca", "#e7efff")
with cards[2]:
    summary("Magnitudo tertinggi", f"{maximum:.2f}", "M2 18l7-8 4 4 8-9M14 5h7v7", "#bf631d", "#fff0dd")

magnitudes = magnitudes.dropna(subset=["magnitude_category"])
depths = depths.dropna(subset=["depth_category"])

charts = st.columns(2)
for column, frame, key, title, order in [
    (0, magnitudes, "magnitude_category", "Magnitudo", MAGNITUDE_CATEGORIES),
    (1, depths, "depth_category", "Kedalaman", ["Shallow", "Intermediate", "Deep"])
]:
    with charts[column].container(key=key):
        st.subheader(title)
        if frame.empty:
            st.info("Kategori belum tersedia.")
            continue
        chart = px.bar(frame, x=key, y="total_events", text="total_events",
                       category_orders={key: order}, color_discrete_sequence=[["#099889", "#477bd6"][column]],
                       labels={key: title, "total_events": "Jumlah kejadian"})
        chart.update_layout(
            height=270, margin=dict(l=36, r=4, t=12, b=32), bargap=0.4, barcornerradius=6,
            paper_bgcolor="white", plot_bgcolor="white", font_color="#52697c",
            xaxis_title=None, yaxis_title=None, showlegend=False,
            xaxis_automargin=True, yaxis_automargin=True,
        )
        chart.update_yaxes(gridcolor="#e9eff4", zeroline=False, range=[0, frame["total_events"].max() * 1.2])
        chart.update_traces(textposition="outside", texttemplate="%{y:,}", cliponaxis=False)
        st.plotly_chart(chart, width="stretch", theme=None)
        with st.expander("Lihat rincian"):
            st.dataframe(frame.round(2), hide_index=True, width="stretch")

with st.container(key="events"):
    st.subheader("Lokasi kejadian")
    st.caption("Maksimal 1.000 kejadian terbaru dalam rentang terpilih.")
    st.map(events, latitude="latitude", longitude="longitude")
    st.dataframe(events, hide_index=True, width="stretch")

with st.expander("Riwayat 10 proses terakhir (semua periode)"):
    st.dataframe(audit, hide_index=True, width="stretch")
