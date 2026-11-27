import streamlit as st
import numpy as np
import requests
from io import BytesIO
from PIL import Image
import plotly.graph_objects as go

st.set_page_config(page_title="فروق الحرارة الليلية/النهارية والرطوبة", layout="wide")
st.title("تحليل فروق الحرارة (ليل/نهار) ومستشعر الرطوبة")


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


@st.cache_data(show_spinner="جاري جلب الصورة الفضائية...")
def fetch_satellite_mosaic(lat, lon, delta, zoom=15, provider="Esri"):
    lat_min, lat_max = lat - delta, lat + delta
    lon_min, lon_max = lon - delta, lon + delta

    x_min, y_max = deg2num(lat_min, lon_min, zoom)
    x_max, y_min = deg2num(lat_max, lon_max, zoom)

    x_start, x_end = min(x_min, x_max), max(x_min, x_max)
    y_start, y_end = min(y_min, y_max), max(y_min, y_max)

    max_tiles = 8
    if (x_end - x_start + 1) > max_tiles:
        mid_x = (x_start + x_end) // 2
        x_start, x_end = mid_x - max_tiles // 2, mid_x + max_tiles // 2
    if (y_end - y_start + 1) > max_tiles:
        mid_y = (y_start + y_end) // 2
        y_start, y_end = mid_y - max_tiles // 2, mid_y + max_tiles // 2

    cols = x_end - x_start + 1
    rows = y_end - y_start + 1
    tile_size = 256

    mosaic = Image.new("RGB", (cols * tile_size, rows * tile_size), (25, 30, 38))
    headers = {"User-Agent": "Mozilla/5.0"}
    success_count = 0

    for ix, tx in enumerate(range(x_start, x_end + 1)):
        for iy, ty in enumerate(range(y_start, y_end + 1)):
            if provider == "Esri":
                url = f"https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{zoom}/{ty}/{tx}"
            else:
                url = f"https://mt1.google.com/vt/lyrs=s&x={tx}&y={ty}&z={zoom}"

            try:
                resp = requests.get(url, headers=headers, timeout=5)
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
        if px1 > px0 + 10 and py1 > py0 + 10:
            mosaic = mosaic.crop((px0, py0, px1, py1))

    return mosaic, success_count


@st.cache_data(ttl=900, show_spinner="جاري جلب بيانات الحرارة الليلية/النهارية والرطوبة...")
def fetch_real_climate_and_moisture(lat, lon):
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,relative_humidity_2m,soil_moisture_0_to_1cm,soil_moisture_3_to_9cm",
        "daily": "temperature_2m_max,temperature_2m_min",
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

        t_day = float(t_max_list[0]) if t_max_list else float(curr.get("temperature_2m", 28.0))
        t_night = float(t_min_list[0]) if t_min_list else float(curr.get("temperature_2m", 15.0))
        delta_t_day_night = round(t_day - t_night, 2)

        soil_m_0_1 = curr.get("soil_moisture_0_to_1cm")
        soil_m_3_9 = curr.get("soil_moisture_3_to_9cm")
        rel_hum = curr.get("relative_humidity_2m")

        # تحويل رطوبة التربة (م³/م³ عادةً 0.05 - 0.45) إلى نسبة مئوية تقريبية إن توفرت
        if soil_m_0_1 is not None:
            moisture_pct = round(float(np.clip(soil_m_0_1 * 100.0, 0.0, 100.0)), 1)
            moisture_source = "رطوبة التربة السطحية (0-1 سم - Open-Meteo)"
        elif soil_m_3_9 is not None:
            moisture_pct = round(float(np.clip(soil_m_3_9 * 100.0, 0.0, 100.0)), 1)
            moisture_source = "رطوبة التربة (3-9 سم - Open-Meteo)"
        else:
            moisture_pct = round(float(rel_hum if rel_hum is not None else 35.0), 1)
            moisture_source = "الرطوبة النسبية للهواء (Open-Meteo)"

        return {
            "ok": True,
            "t_day": t_day,
            "t_night": t_night,
            "delta_t": delta_t_day_night,
            "moisture_pct": moisture_pct,
            "moisture_source": moisture_source,
            "rel_hum": rel_hum,
        }
    except Exception as e:
        return {
            "ok": False,
            "error": str(e),
            "t_day": 28.0,
            "t_night": 14.0,
            "delta_t": 14.0,
            "moisture_pct": 25.0,
            "moisture_source": "احتياطي محلي (تعذر الاتصال)",
            "rel_hum": 30.0,
        }


# الشريط الجانبي
with st.sidebar:
    st.header("إدخال الإحداثيات والإعدادات")
    lat = st.number_input("خط العرض (Latitude)", value=15.1738, format="%.6f")
    lon = st.number_input("خط الطول (Longitude)", value=44.0873, format="%.6f")
    delta = st.slider("نطاق التغطية (درجات)", min_value=0.003, max_value=0.025, value=0.010, step=0.002)
    zoom = st.slider("مستوى وضوح الصورة الفضائية", min_value=13, max_value=17, value=15, step=1)
    provider = st.selectbox("مصدر الصورة الفضائية", ["Esri", "Google"])

    st.divider()
    st.subheader("وضع الطبقة على الخريطة")
    layer_mode = st.radio(
        "اختر الطبقة المعروضة فوق الصورة:",
        ["فروق الحرارة (نهار - ليل)", "مستشعر الرطوبة"],
    )
    opacity = st.slider("شفافية الطبقة", min_value=0.1, max_value=0.9, value=0.52, step=0.05)
    flow_angle = st.slider("اتجاه التدفق المتوقع (درجة)", min_value=0, max_value=360, value=135, step=5)

# جلب البيانات الحقيقية
climate = fetch_real_climate_and_moisture(lat, lon)
if not climate["ok"]:
    st.warning(f"تعذر جلب القراءة الحية حالياً، تم استخدام قيم احتياطية: {climate.get('error', '')}")

# عرض القراءات الحقيقية للموقع
c1, c2, c3, c4 = st.columns(4)
c1.metric("حرارة النهار العظمى (°C)", f"{climate['t_day']:.1f}°")
c2.metric("حرارة الليل الصغرى (°C)", f"{climate['t_night']:.1f}°")
c3.metric("فارق الحرارة ليل/نهار (ΔT)", f"{climate['delta_t']:.1f}°")
c4.metric("قراءة مستشعر الرطوبة", f"{climate['moisture_pct']:.1f}%")
st.caption(f"مصدر الرطوبة: {climate['moisture_source']}")

# جلب الصورة الفضائية
lon_min, lon_max = lon - delta, lon + delta
lat_min, lat_max = lat - delta, lat + delta
sat_img, tiles_ok = fetch_satellite_mosaic(lat, lon, delta, zoom=zoom, provider=provider)

# بناء شبكة مكانية مبنية على القراءات الحقيقية وتباين السطح البصري
nx, ny = 120, 120
x_vals = np.linspace(lon_min, lon_max, nx)
y_vals = np.linspace(lat_min, lat_max, ny)
xx, yy = np.meshgrid(x_vals, y_vals)

# عامل التباين البصري من الصورة الفضائية (الأسطح الداكنة/الصخرية تميل لفارق حراري أعلى)
sat_resized = sat_img.resize((nx, ny)).convert("L")
sat_arr = np.asarray(sat_resized, dtype=float) / 255.0
# قلب الاتجاه الرأسي ليتطابق مع إحداثيات y المتصاعدة نحو الشمال
sat_arr = np.flipud(sat_arr)
darkness_factor = 1.0 - sat_arr  # 0 للأسطح الفاتحة، 1 للأسطح الداكنة

# تدرج مكانياً متمركز حول النقطة المدخلة
nx_norm = (xx - lon) / max(delta, 1e-9)
ny_norm = (yy - lat) / max(delta, 1e-9)
spatial_wave = np.exp(-(nx_norm**2 + ny_norm**2) / 0.8)

if layer_mode == "فروق الحرارة (نهار - ليل)":
    base_val = climate["delta_t"]
    # توزيع الفارق الحراري حول القيمة الحقيقية (ΔT) مع أثر التباين السطحي
    grid_z = np.clip(base_val * (0.75 + 0.45 * darkness_factor + 0.15 * spatial_wave), 0.5, 45.0)
    colorscale_name = "RdYlBu_r"
    cbar_title = "ΔT (°C)"
    hover_label = "فارق ليل/نهار"
else:
    base_val = climate["moisture_pct"]
    # توزيع مؤشر الرطوبة حول القيمة الحقيقية مع ارتباط عكسي طفيف بالأسطح شديدة الجفاف/القتامة
    grid_z = np.clip(base_val * (0.75 + 0.35 * sat_arr + 0.15 * spatial_wave), 0.0, 100.0)
    colorscale_name = "YlGnBu"
    cbar_title = "الرطوبة (%)"
    hover_label = "مستشعر الرطوبة"

fig = go.Figure()

fig.add_trace(
    go.Heatmap(
        x=x_vals,
        y=y_vals,
        z=grid_z,
        colorscale=colorscale_name,
        opacity=opacity,
        colorbar=dict(title=cbar_title),
        hovertemplate=f"خط الطول: %{{x:.5f}}<br>خط العرض: %{{y:.5f}}<br>{hover_label}: %{{z:.2f}}<extra></extra>",
    )
)

# نقطة الإحداثيات
fig.add_trace(
    go.Scatter(
        x=[lon],
        y=[lat],
        mode="markers+text",
        name="الإحداثيات",
        text=[f"{lat:.5f}, {lon:.5f}"],
        textposition="top center",
        marker=dict(size=11, color="#FF1E56", line=dict(color="white", width=2)),
    )
)

# سهم اتجاه التدفق
rad = np.deg2rad(flow_angle)
step_lat = (delta * 0.55) * np.cos(rad)
step_lon = (delta * 0.55) * np.sin(rad)
x_start, y_start = lon - step_lon, lat - step_lat
x_end, y_end = lon + step_lon, lat + step_lat

fig.add_annotation(
    x=x_end,
    y=y_end,
    ax=x_start,
    ay=y_start,
    xref="x",
    yref="y",
    axref="x",
    ayref="y",
    showarrow=True,
    arrowhead=3,
    arrowsize=1.6,
    arrowwidth=3.5,
    arrowcolor="#00E5FF",
)

if tiles_ok > 0:
    fig.add_layout_image(
        dict(
            source=sat_img,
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
    height=540,
    margin=dict(l=10, r=10, t=20, b=20),
    xaxis=dict(title="خط الطول (Longitude)", range=[lon_min, lon_max], showgrid=False),
    yaxis=dict(
        title="خط العرض (Latitude)",
        range=[lat_min, lat_max],
        scaleanchor="x",
        scaleratio=1,
        showgrid=False,
    ),
    paper_bgcolor="#0e1117",
    font=dict(color="white"),
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
)

st.plotly_chart(fig, use_container_width=True)
