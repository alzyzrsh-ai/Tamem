import streamlit as st
import numpy as np
import requests
from io import BytesIO
from PIL import Image
import plotly.graph_objects as go

st.set_page_config(page_title="خريطة فضائية وحرارية", layout="wide")
st.title("الصورة الفضائية والطبقة الحرارية حسب الإحداثيات")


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

    # تحديد حد أقصى للبلاطات لتجنب البطء أو انتهاء المهلة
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

    # حدود الفسيفساء الجغرافية الفعلية
    top_lat, left_lon = num2deg(x_start, y_start, zoom)
    bottom_lat, right_lon = num2deg(x_end + 1, y_end + 1, zoom)

    # قص الصورة على حدود الإحداثيات المطلوبة بدقة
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


# مدخلات المستخدم في الشريط الجانبي
with st.sidebar:
    st.header("إدخال الإحداثيات والإعدادات")
    lat = st.number_input("خط العرض (Latitude)", value=15.1738, format="%.6f")
    lon = st.number_input("خط الطول (Longitude)", value=44.0873, format="%.6f")
    delta = st.slider("نطاق التغطية (درجات)", min_value=0.003, max_value=0.025, value=0.010, step=0.002)
    zoom = st.slider("مستوى وضوح الصورة الفضائية (Zoom)", min_value=13, max_value=17, value=15, step=1)
    provider = st.selectbox("مصدر الصورة الفضائية", ["Esri", "Google"])
    opacity = st.slider("شفافية الطبقة الحرارية", min_value=0.0, max_value=0.9, value=0.50, step=0.05)
    flow_angle = st.slider("اتجاه التدفق المتوقع (درجة)", min_value=0, max_value=360, value=135, step=5)

lon_min, lon_max = lon - delta, lon + delta
lat_min, lat_max = lat - delta, lat + delta

sat_img, tiles_ok = fetch_satellite_mosaic(lat, lon, delta, zoom=zoom, provider=provider)

if tiles_ok == 0:
    st.warning("تعذر جلب بلاطات القمر الصناعي حالياً؛ يتم عرض خلفية بديلة لضمان استمرار عمل التطبيق.")

# شبكة بيانات حرارية تجريبية (يمكن استبدالها لاحقاً ببيانات حقيقية من ملف/مسح)
nx, ny = 140, 140
x_vals = np.linspace(lon_min, lon_max, nx)
y_vals = np.linspace(lat_min, lat_max, ny)
xx, yy = np.meshgrid(x_vals, y_vals)

nx_norm = (xx - lon) / max(delta, 1e-9)
ny_norm = (yy - lat) / max(delta, 1e-9)

thermal_grid = (
    34.0
    - 6.0 * np.exp(-((nx_norm + 0.30) ** 2 + (ny_norm - 0.20) ** 2) / 0.14)
    - 2.2 * np.exp(-((nx_norm - 0.25) ** 2 + (ny_norm + 0.35) ** 2) / 0.22)
)

fig = go.Figure()

# الطبقة الحرارية الشفافة فوق الصورة الفضائية
fig.add_trace(
    go.Heatmap(
        x=x_vals,
        y=y_vals,
        z=thermal_grid,
        colorscale="RdYlBu_r",
        opacity=opacity,
        colorbar=dict(title="المؤشر"),
        hovertemplate="خط الطول: %{x:.5f}<br>خط العرض: %{y:.5f}<br>القيمة: %{z:.2f}<extra></extra>",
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

fig.add_trace(
    go.Scatter(
        x=[x_end],
        y=[y_end],
        mode="text",
        text=["اتجاه التدفق"],
        textposition="bottom right",
        textfont=dict(color="#00E5FF", size=12, family="Arial"),
        showlegend=False,
    )
)

# إضافة الصورة الفضائية كخلفية مطابقة للإحداثيات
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
    xaxis=dict(
        title="خط الطول (Longitude)",
        range=[lon_min, lon_max],
        showgrid=False,
    ),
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

st.markdown(
    """
    <div style="display: flex; align-items: center; justify-content: space-between; width: 100%; padding: 8px 12px; background-color: #1e1e1e; color: white; border-radius: 6px; font-size: 14px;">
        <span><b>بارد (رطوبة عالية)</b></span>
        <div style="flex-grow: 1; height: 14px; margin: 0 15px; background: linear-gradient(to right, #313695, #74add1, #ffffbf, #f46d43, #a50026); border-radius: 4px;"></div>
        <span><b>حار (جفاف)</b></span>
    </div>
    """,
    unsafe_allow_html=True,
)
