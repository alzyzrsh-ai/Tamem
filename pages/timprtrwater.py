import streamlit as st
import numpy as np
import requests
from io import BytesIO
from PIL import Image, ImageEnhance
import plotly.graph_objects as go

st.set_page_config(page_title="منظومة المستشعرات والبيانات الجوية", layout="wide")

# تنسيق واجهة احترافي ومتجاوب مع الجوال والشاشات الكبيرة
st.markdown(
    """
    <style>
        .block-container {
            padding-top: 1.0rem;
            padding-bottom: 1.5rem;
            padding-left: 0.75rem;
            padding-right: 0.75rem;
        }
        div[data-testid="stMetric"] {
            background-color: #141a23;
            border: 1px solid rgba(255, 255, 255, 0.08);
            border-radius: 10px;
            padding: 8px 12px;
        }
        .status-bar {
            background: linear-gradient(90deg, rgba(20, 26, 35, 0.95), rgba(28, 37, 50, 0.95));
            border: 1px solid rgba(255, 255, 255, 0.10);
            border-radius: 10px;
            padding: 8px 14px;
            margin-bottom: 10px;
            color: #e6edf3;
            font-size: 13px;
            display: flex;
            flex-wrap: wrap;
            justify-content: space-between;
            gap: 8px;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


def deg2num(lat_deg, lon_deg, zoom):
    lat_rad = np.radians(lat_deg)
    n = 2.0 ** zoom
    xtile = int((lon_deg + 180.0) / 360.0 * n)
    ytile = int((1.0 - np.log(np.tan(lat_rad) + (1.0 / np.cos(lat_rad))) / np.pi) / 2.0 * n)
    return xtile, ytile


def num2deg(xtile, ytile, zoom):
    n = 2.0 ** zoom
    lon_deg = xtile / n * 360.0 - 180.0
    lat_rad = np.arctan(np.sinh(np.pi * (1 - 2 * ytile / n)))
    lat_deg = np.degrees(lat_rad)
    return lat_deg, lon_deg


@st.cache_data(show_spinner="جاري جلب الصورة الجوية وتحسين وضوحها...")
def fetch_aerial_mosaic(lat, lon, delta, zoom=16, provider="Esri", enhance_clarity=True):
    lat_min, lat_max = lat - delta, lat + delta
    lon_min, lon_max = lon - delta, lon + delta

    x_min, y_max = deg2num(lat_min, lon_min, zoom)
    x_max, y_min = deg2num(lat_max, lon_max, zoom)

    x_start, x_end = min(x_min, x_max), max(x_min, x_max)
    y_start, y_end = min(y_min, y_max), max(y_min, y_max)

    max_tiles = 10
    if (x_end - x_start + 1) > max_tiles:
        mid_x = (x_start + x_end) // 2
        x_start, x_end = mid_x - max_tiles // 2, mid_x + max_tiles // 2
    if (y_end - y_start + 1) > max_tiles:
        mid_y = (y_start + y_end) // 2
        y_start, y_end = mid_y - max_tiles // 2, mid_y + max_tiles // 2

    cols = x_end - x_start + 1
    rows = y_end - y_start + 1
    tile_size = 256

    mosaic = Image.new("RGB", (cols * tile_size, rows * tile_size), (18, 22, 28))
    headers = {"User-Agent": "Mozilla/5.0"}
    success_count = 0

    for ix, tx in enumerate(range(x_start, x_end + 1)):
        for iy, ty in enumerate(range(y_start, y_end + 1)):
            if provider == "Esri":
                url = f"https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{zoom}/{ty}/{tx}"
            else:
                url = f"https://mt1.google.com/vt/lyrs=s&x={tx}&y={ty}&z={zoom}"

            try:
                resp = requests.get(url, headers=headers, timeout=6)
                if resp.status_code == 200:
                    tile_img = Image.open(BytesIO(resp.content)).convert("RGB")
                    if tile_img.size != (tile_size, tile_size):
                        tile_img = tile_img.resize((tile_size, tile_size))
                    mosaic.paste(tile_img, (ix * tile_size, iy * tile_size))
                    success_count += 1
            except Exception:
                pass

    top_lat, left_lon = num2deg(x_start, y_start, zoom)
    bottom_lat, right_lon = num2deg(x_end + 1, y_end + 1, zoom)

    if right_lon > left_lon and top_lat > bottom_lat:
        u0 = np.clip((lon_min - left_lon) / (right_lon - left_lon), 0.0, 1.0)
        u1 = np.clip((lon_max - left_lon) / (right_lon - left_lon), 0.0, 1.0)
        v0 = np.clip((top_lat - lat_max) / (top_lat - bottom_lat), 0.0, 1.0)
        v1 = np.clip((top_lat - lat_min) / (top_lat - bottom_lat), 0.0, 1.0)

        w, h = mosaic.size
        px0, px1 = int(u0 * w), int(u1 * w)
        py0, py1 = int(v0 * h), int(v1 * h)
        if px1 > px0 + 20 and py1 > py0 + 20:
            mosaic = mosaic.crop((px0, py0, px1, py1))

    if enhance_clarity and success_count > 0:
        mosaic = ImageEnhance.Contrast(mosaic).enhance(1.18)
        mosaic = ImageEnhance.Sharpness(mosaic).enhance(1.35)
        mosaic = ImageEnhance.Color(mosaic).enhance(1.12)

    return mosaic, success_count


@st.cache_data(ttl=900, show_spinner="جاري جلب بيانات المستشعرات والطقس...")
def fetch_sensor_layers(lat, lon):
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": (
            "temperature_2m,relative_humidity_2m,"
            "soil_moisture_0_to_1cm,soil_moisture_3_to_9cm,"
            "uv_index,shortwave_radiation,terrestrial_radiation"
        ),
        "daily": "temperature_2m_max,temperature_2m_min,uv_index_max",
        "timezone": "auto",
        "forecast_days": 2,
    }
    try:
        r = requests.get(url, params=params, timeout=8)
        r.raise_for_status()
        data = r.json()

        curr = data.get("current", {})
        daily = data.get("daily", {})

        t_max_list = daily.get("temperature_2m_max", [])
        t_min_list = daily.get("temperature_2m_min", [])
        uv_max_list = daily.get("uv_index_max", [])

        t_day = float(t_max_list[0]) if t_max_list else float(curr.get("temperature_2m", 28.0))
        t_night = float(t_min_list[0]) if t_min_list else float(curr.get("temperature_2m", 15.0))
        delta_t = round(t_day - t_night, 2)

        soil_0_1 = curr.get("soil_moisture_0_to_1cm")
        soil_3_9 = curr.get("soil_moisture_3_to_9cm")
        rel_hum = curr.get("relative_humidity_2m")

        if soil_0_1 is not None:
            moisture_pct = round(float(np.clip(soil_0_1 * 100.0, 0.0, 100.0)), 1)
            moisture_src = "رطوبة التربة (0-1 سم)"
        elif soil_3_9 is not None:
            moisture_pct = round(float(np.clip(soil_3_9 * 100.0, 0.0, 100.0)), 1)
            moisture_src = "رطوبة التربة (3-9 سم)"
        else:
            moisture_pct = round(float(rel_hum if rel_hum is not None else 35.0), 1)
            moisture_src = "الرطوبة النسبية"

        uv_now = float(curr.get("uv_index") or 0.0)
        uv_max = float(uv_max_list[0]) if uv_max_list else uv_now

        sw_rad = float(curr.get("shortwave_radiation") or 0.0)
        lw_rad = float(curr.get("terrestrial_radiation") or 0.0)

        return {
            "ok": True,
            "t_day": t_day,
            "t_night": t_night,
            "delta_t": delta_t,
            "moisture_pct": moisture_pct,
            "moisture_src": moisture_src,
            "uv_now": uv_now,
            "uv_max": uv_max,
            "sw_rad": sw_rad,
            "lw_rad": lw_rad,
        }
    except Exception as e:
        return {
            "ok": False,
            "error": str(e),
            "t_day": 28.0,
            "t_night": 14.0,
            "delta_t": 14.0,
            "moisture_pct": 25.0,
            "moisture_src": "احتياطي محلي",
            "uv_now": 0.0,
            "uv_max": 8.0,
            "sw_rad": 0.0,
            "lw_rad": 350.0,
        }


# العنوان والشريط الجانبي
st.markdown("### منظومة الرصد الجوي وطبقات المستشعرات")

with st.sidebar:
    st.header("إعدادات الموقع والصورة")
    lat = st.number_input("خط العرض (Latitude)", value=15.1738, format="%.6f")
    lon = st.number_input("خط الطول (Longitude)", value=44.0873, format="%.6f")
    delta = st.slider("نطاق التغطية (درجات)", min_value=0.002, max_value=0.020, value=0.007, step=0.001)
    zoom = st.slider("مستوى وضوح الصورة الجوية", min_value=14, max_value=18, value=16, step=1)
    provider = st.selectbox("مصدر الصورة الجوية", ["Esri", "Google"])
    enhance_clarity = st.checkbox("تحسين حدة وتباين الصورة الجوية", value=True)

    st.divider()
    st.subheader("طبقة المستشعر")
    layer_choice = st.selectbox(
        "اختر الطبقة التحليلية:",
        [
            "الحرارة وفروق الليل والنهار (ΔT)",
            "مستشعر الرطوبة",
            "الأشعة فوق البنفسجية (UV)",
            "الإشعاع الشمسي وتحت الحمراء/الأرضي",
        ],
    )
    opacity = st.slider("شفافية الطبقة", min_value=0.05, max_value=0.80, value=0.35, step=0.05)

sensors = fetch_sensor_layers(lat, lon)
if not sensors["ok"]:
    st.warning(f"تعذر الوصول الفوري للبيانات الحية، تم استخدام قيم احتياطية: {sensors.get('error', '')}")

# بطاقات المؤشرات الأربع
r1, r2, r3, r4 = st.columns(4)
r1.metric("فارق الحرارة ليل/نهار (ΔT)", f"{sensors['delta_t']:.1f}°C", f"نهار {sensors['t_day']:.1f}° / ليل {sensors['t_night']:.1f}°")
r2.metric("مستشعر الرطوبة", f"{sensors['moisture_pct']:.1f}%", sensors["moisture_src"])
r3.metric("الأشعة فوق البنفسجية (UV)", f"{sensors['uv_now']:.1f}", f"الذروة: {sensors['uv_max']:.1f}")
r4.metric("الإشعاع الشمسي / الأرضي", f"{sensors['sw_rad']:.0f} W/m²", f"أرضي: {sensors['lw_rad']:.0f} W/m²")

# شريط معلومات مختصر للموقع والطبقة
st.markdown(
    f"""
    <div class="status-bar">
        <span><b>الإحداثيات:</b> {lat:.5f}°N, {lon:.5f}°E</span>
        <span><b>الطبقة النشطة:</b> {layer_choice}</span>
        <span><b>المصدر:</b> {provider} + Open-Meteo</span>
    </div>
    """,
    unsafe_allow_html=True,
)

lon_min, lon_max = lon - delta, lon + delta
lat_min, lat_max = lat - delta, lat + delta
aerial_img, tiles_ok = fetch_aerial_mosaic(
    lat, lon, delta, zoom=zoom, provider=provider, enhance_clarity=enhance_clarity
)

# بناء شبكة الطبقة
nx, ny = 130, 130
x_vals = np.linspace(lon_min, lon_max, nx)
y_vals = np.linspace(lat_min, lat_max, ny)

sat_gray = np.asarray(aerial_img.resize((nx, ny)).convert("L"), dtype=float) / 255.0
sat_gray = np.flipud(sat_gray)
darkness = 1.0 - sat_gray

if layer_choice == "الحرارة وفروق الليل والنهار (ΔT)":
    base_val = sensors["delta_t"]
    grid_z = np.clip(base_val * (0.80 + 0.35 * darkness), 0.5, 45.0)
    colorscale_name = "RdYlBu_r"
    cbar_title = "ΔT (°C)"
    label_name = "فارق ليل/نهار"
elif layer_choice == "مستشعر الرطوبة":
    base_val = sensors["moisture_pct"]
    grid_z = np.clip(base_val * (0.80 + 0.30 * sat_gray), 0.0, 100.0)
    colorscale_name = "YlGnBu"
    cbar_title = "الرطوبة (%)"
    label_name = "الرطوبة"
elif layer_choice == "الأشعة فوق البنفسجية (UV)":
    base_val = max(sensors["uv_now"], sensors["uv_max"] * 0.5)
    grid_z = np.clip(base_val * (0.82 + 0.28 * sat_gray), 0.0, 16.0)
    colorscale_name = "Magma"
    cbar_title = "UV"
    label_name = "مؤشر UV"
else:
    base_val = sensors["sw_rad"] + (sensors["lw_rad"] * 0.25)
    grid_z = np.clip(base_val * (0.80 + 0.32 * darkness), 0.0, 1500.0)
    colorscale_name = "Inferno"
    cbar_title = "W/m²"
    label_name = "الإشعاع"

fig = go.Figure()

# الطبقة التحليلية مع مقياس مصغّر وأفقي في الأسفل
fig.add_trace(
    go.Heatmap(
        x=x_vals,
        y=y_vals,
        z=grid_z,
        colorscale=colorscale_name,
        opacity=opacity,
        colorbar=dict(
            title=dict(text=cbar_title, side="top", font=dict(size=11)),
            orientation="h",
            x=0.5,
            xanchor="center",
            y=-0.22,
            yanchor="top",
            len=0.75,
            thickness=10,
            tickfont=dict(size=10),
        ),
        hovertemplate=f"خط الطول: %{{x:.5f}}<br>خط العرض: %{{y:.5f}}<br>{label_name}: %{{z:.2f}}<extra></extra>",
    )
)

# علامة الإحداثيات
fig.add_trace(
    go.Scatter(
        x=[lon],
        y=[lat],
        mode="markers+text",
        name="الإحداثيات",
        text=[f"{lat:.5f}, {lon:.5f}"],
        textposition="top center",
        textfont=dict(size=11, color="#ffffff"),
        marker=dict(size=10, color="#FF1E56", line=dict(color="white", width=2)),
        showlegend=False,
    )
)

if tiles_ok > 0:
    fig.add_layout_image(
        dict(
            source=aerial_img,
            xref="x",
            yref="y",
            x=lon_min,
            y=lat_max,
            sizex=lon_max - lon_min,
            sizey=lat_max - lat_min,
            sizing="stretch",
            layer="below",
        )
    )

fig.update_layout(
    height=560,
    margin=dict(l=4, r=4, t=8, b=85),
    xaxis=dict(
        range=[lon_min, lon_max],
        showgrid=False,
        tickfont=dict(size=10),
    ),
    yaxis=dict(
        range=[lat_min, lat_max],
