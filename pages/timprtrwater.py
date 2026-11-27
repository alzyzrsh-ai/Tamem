import streamlit as st
import numpy as np
import matplotlib as mpl
import folium
from folium.raster_layers import ImageOverlay
from streamlit_folium import st_folium

st.set_page_config(page_title="تحليل الخرائط الحرارية والرطوبة", layout="wide")
st.title("الخريطة الحرارية ومؤشر الرطوبة السطحية")

def make_thermal_overlay(grid_2d, colormap_name="RdYlBu_r", opacity=0.65):
    vmin, vmax = np.nanmin(grid_2d), np.nanmax(grid_2d)
    norm = np.clip((grid_2d - vmin) / (vmax - vmin + 1e-9), 0, 1)
    cmap = mpl.colormaps[colormap_name]
    rgba = cmap(norm)
    rgba[..., 3] = np.where(np.isnan(grid_2d), 0, opacity)
    return (rgba * 255).astype(np.uint8)

# مدخلات المستخدم في الشريط الجانبي
with st.sidebar:
    st.header("إعدادات الموقع والعرض")
    lat = st.number_input("خط العرض (Latitude)", value=15.1738, format="%.6f")
    lon = st.number_input("خط الطول (Longitude)", value=44.0873, format="%.6f")
    delta = st.slider("نطاق التغطية (درجات)", min_value=0.005, max_value=0.05, value=0.015, step=0.005)
    opacity = st.slider("شفافية الطبقة الحرارية", min_value=0.1, max_value=1.0, value=0.65, step=0.05)
    flow_angle = st.slider("اتجاه التدفق الجوفي المتوقع (درجة)", min_value=0, max_value=360, value=135, step=5)

# توليد شبكة بيانات تجريبية (تُستبدل لاحقاً ببيانات الراستر الفعلية LST / NDWI)
y, x = np.mgrid[-1:1:150j, -1:1:150j]
sample_lst = 34.0 - 6.5 * np.exp(-((x + 0.3)**2 + (y - 0.2)**2) / 0.14)

bounds = [[lat - delta, lon - delta], [lat + delta, lon + delta]]
overlay_img = make_thermal_overlay(sample_lst, colormap_name="RdYlBu_r", opacity=opacity)

# إنشاء الخريطة الفضائية
m = folium.Map(location=[lat, lon], zoom_start=14, tiles="Esri.WorldImagery")

# إضافة الطبقة الحرارية
ImageOverlay(
    image=overlay_img,
    bounds=bounds,
    interactive=True,
    cross_origin=False
).add_to(m)

# إضافة علامة الموقع
folium.Marker(
    [lat, lon],
    popup=f"الإحداثيات: {lat:.6f}, {lon:.6f}",
    icon=folium.Icon(color="red", icon="info-sign")
).add_to(m)

# رسم خط وسهم يوضح اتجاه التدفق المتوقع
rad = np.deg2rad(flow_angle)
start_pt = [lat - (delta * 0.6) * np.cos(rad), lon - (delta * 0.6) * np.sin(rad)]
end_pt = [lat + (delta * 0.6) * np.cos(rad), lon + (delta * 0.6) * np.sin(rad)]

folium.PolyLine(
    locations=[start_pt, end_pt],
    color="#00BFFF",
    weight=5,
    opacity=0.9,
    tooltip="اتجاه تدفق المياه الجوفية المتوقع"
).add_to(m)

folium.RegularPolygonMarker(
    location=end_pt,
    fill_color="#00BFFF",
    color="#00BFFF",
    number_of_sides=3,
    radius=10,
    rotation=flow_angle - 90
).add_to(m)

# عرض الخريطة ومقياس الألوان
st_folium(m, width=900, height=520)

st.markdown("""
<div style="display: flex; align-items: center; justify-content: space-between; max-width: 900px; padding: 8px 12px; background-color: #1e1e1e; color: white; border-radius: 6px; font-size: 14px;">
    <span><b>بارد (رطوبة عالية)</b></span>
    <div style="flex-grow: 1; height: 14px; margin: 0 15px; background: linear-gradient(to right, #313695, #74add1, #ffffbf, #f46d43, #a50026); border-radius: 4px;"></div>
    <span><b>حار (جفاف)</b></span>
</div>
""", unsafe_allow_html=True)
