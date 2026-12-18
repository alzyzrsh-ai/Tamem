import json
import ee
import folium
import geopandas as gpd
import numpy as np
import pandas as pd
from pyproj import Transformer
import streamlit as st
from streamlit_folium import st_folium

st.set_page_config(layout="wide", page_title="تحليل الخطيات DEM & SAR")
st.title("تحليل الخطيات (Lineaments) ومقاطعتها مع الآبار والتصريف")


@st.cache_resource
def init_ee():
  """تهيئة Google Earth Engine عبر Secrets أو بيانات الاعتماد الافتراضية."""
  try:
    if "gcp_service_account" in st.secrets:
      sa_info = st.secrets["gcp_service_account"]
      if isinstance(sa_info, str):
        sa_info = json.loads(sa_info)
      service_account = sa_info.get("client_email")
      credentials = ee.ServiceAccountCredentials(
          service_account, key_data=json.dumps(sa_info)
      )
      ee.Initialize(credentials)
    else:
      ee.Initialize()
  except Exception as e:
    st.error(
        f"تعذر تهيئة Google Earth Engine. تأكد من إعداد Secrets أو المصادقة:"
        f" {e}"
    )
    st.stop()


init_ee()


def ee_tile_layer(
    ee_image, vis_params, name, show=True, opacity=0.85, overlay=True
):
  """تحويل صورة Earth Engine إلى طبقة Folium."""
  map_id = ee_image.getMapId(vis_params)
  return folium.TileLayer(
      tiles=map_id["tile_fetcher"].url_format,
      attr="Google Earth Engine",
      name=name,
      overlay=overlay,
      control=True,
      show=show,
      opacity=opacity,
  )


# الإحداثيات الافتراضية من اللقطة: 38Q 356886 1878441 (ارتفاع 1948 م)
transformer = Transformer.from_crs("EPSG:32638", "EPSG:4326", always_xy=True)
default_lon, default_lat = transformer.transform(356886, 1878441)

with st.sidebar:
  st.header("إعدادات المنطقة والتحليل")
  lat = st.number_input("خط العرض (Lat)", value=float(default_lat), format="%.6f")
  lon = st.number_input("خط الطول (Lon)", value=float(default_lon), format="%.6f")
  buffer_m = st.slider(
      "نصف قطر منطقة التحليل (متر)", 1000, 10000, 3500, step=500
  )
  azimuth = st.slider(
      "زاوية إضاءة الظلال (Azimuth)", 0, 360, 315, step=15
  )

  st.markdown("---")
  st.subheader("طبقات البيانات الحقلية (اختياري)")
  wells_file = st.file_uploader(
      "رفع ملف الآبار (CSV: أعمدة lon, lat, status)", type=["csv"]
  )
  drainage_file = st.file_uploader(
      "رفع شبكة التصريف (GeoJSON / KML / ZIP)",
      type=["geojson", "json", "kml", "zip"],
  )

point = ee.Geometry.Point([lon, lat])
aoi = point.buffer(buffer_m).bounds()

# 1. DEM: الظلال التضاريسية والانحدار والتدرج
dem = ee.Image("USGS/SRTMGL1_003").clip(aoi)
hillshade = ee.Terrain.hillshade(dem, azimuth=azimuth, elevation=35)
slope = ee.Terrain.slope(dem)
dem_grad = dem.gradient().x().hypot(dem.gradient().y())

# 2. SAR: رادار Sentinel-1 VV وتدرج الحواف الخطية
s1 = (
    ee.ImageCollection("COPERNICUS/S1_GRD")
    .filterBounds(aoi)
    .filterDate("2025-01-01", "2026-12-17")
    .filter(ee.Filter.eq("instrumentMode", "IW"))
    .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV"))
    .select("VV")
    .median()
    .clip(aoi)
)
s1_smooth = s1.focal_median(30, "circle", "meters")
sar_grad = s1_smooth.gradient().x().hypot(s1_smooth.gradient().y())

# مؤشر مركب مبدئي لإبراز التدرجات الخطية (DEM + SAR)
lineament_index = (
    dem_grad.unitScale(0, 0.3)
    .multiply(0.5)
    .add(sar_grad.unitScale(0, 3).multiply(0.5))
)

# بناء الخريطة التفاعلية عبر Folium
m = folium.Map(location=[lat, lon], zoom_start=14, tiles=None)

# خرائط أساس
folium.TileLayer(
    tiles="https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}",
    attr="Google Satellite",
    name="Google Satellite",
    overlay=False,
    control=True,
).add_to(m)

folium.TileLayer(
    tiles="OpenStreetMap",
    name="OpenStreetMap",
    overlay=False,
    control=True,
).add_to(m)

# طبقات Earth Engine
ee_tile_layer(
    hillshade,
    {"min": 0, "max": 255},
    "Hillshade (DEM)",
    show=True,
    opacity=0.55,
).add_to(m)
ee_tile_layer(
    slope,
    {"min": 0, "max": 35, "palette": ["green", "yellow", "red"]},
    "Slope (deg)",
    show=False,
    opacity=0.65,
).add_to(m)
ee_tile_layer(
    s1_smooth,
    {"min": -22, "max": -5},
    "Sentinel-1 VV (dB)",
    show=False,
    opacity=0.75,
).add_to(m)
ee_tile_layer(
    lineament_index,
    {"min": 0.1, "max": 0.9, "palette": ["white", "orange", "darkred"]},
    "Lineament / Edge Index",
    show=True,
    opacity=0.70,
).add_to(m)

# إضافة شبكة التصريف إن وجدت
if drainage_file is not None:
  try:
    gdf_drain = gpd.read_file(drainage_file)
    if gdf_drain.crs and gdf_drain.crs.to_string() != "EPSG:4326":
      gdf_drain = gdf_drain.to_crs("EPSG:4326")
    folium.GeoJson(
        gdf_drain.__geo_interface__,
        name="Drainage Network",
        style_function=lambda _: {
            "color": "#00bfff",
            "weight": 3,
            "opacity": 0.9,
        },
    ).add_to(m)
  except Exception as e:
    st.warning(f"تعذر قراءة ملف شبكة التصريف: {e}")

# إضافة نقاط الآبار وحساب مؤشر الخطيات/التدرج حول كل بئر
wells_table_df = None
if wells_file is not None:
  try:
    df_wells = pd.read_csv(wells_file)
    if {"lon", "lat"}.issubset(df_wells.columns):
      status_col = "status" if "status" in df_wells.columns else None
      scores = []

      for _, row in df_wells.iterrows():
        w_lon = float(row["lon"])
        w_lat = float(row["lat"])
        label = str(row[status_col]) if status_col else "بئر"

        if "ضعيف" in label:
          marker_color = "red"
        elif "مقترح" in label:
          marker_color = "purple"
        else:
          marker_color = "blue"

        w_pt = ee.Geometry.Point([w_lon, w_lat])
        val = lineament_index.reduceRegion(
            reducer=ee.Reducer.mean(), geometry=w_pt.buffer(60), scale=30
        ).getInfo()
        score = list(val.values())[0] if val else None
        scores.append(score if score is not None else np.nan)

        score_txt = f"{score:.3f}" if score is not None else "N/A"
        folium.CircleMarker(
            location=[w_lat, w_lon],
            radius=7,
            color="black",
            weight=1.5,
            fill=True,
            fill_color=marker_color,
            fill_opacity=0.9,
            popup=folium.Popup(
                f"<b>{label}</b><br>مؤشر التدرج (60m): {score_txt}",
                max_width=220,
            ),
            tooltip=f"{label} ({score_txt})",
        ).add_to(m)

      df_wells["lineament_index_60m"] = scores
      wells_table_df = df_wells
    else:
      st.warning("يجب أن يحتوي ملف CSV على عمودي 'lon' و 'lat'.")
  except Exception as e:
    st.warning(f"تعذر قراءة ملف الآبار: {e}")

folium.LayerControl(collapsed=False).add_to(m)
st_folium(m, width="100%", height=560)

if wells_table_df is not None:
  st.subheader("جدول تقاطع الآبار مع مؤشر الخطيات/التدرج (نطاق 60 م)")
  st.dataframe(wells_table_df, use_container_width=True)
  csv_out = wells_table_df.to_csv(index=False).encode("utf-8-sig")
  st.download_button(
      label="تحميل نتائج الآبار (CSV)",
      data=csv_out,
      file_name="wells_lineament_analysis.csv",
      mime="text/csv",
  )
