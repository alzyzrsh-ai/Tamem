import ee
import geemap.foliumap as geemap
import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from pyproj import Transformer
import streamlit as st

st.set_page_config(layout="wide", page_title="تحليل الخطيات DEM & SAR")
st.title("تحليل الخطيات (Lineaments) ومقاطعتها مع الآبار والتصريف")


@st.cache_resource
def init_ee():
  try:
    ee.Initialize()
  except Exception:
    ee.Authenticate()
    ee.Initialize()


init_ee()

# الإحداثيات الافتراضية من اللقطة: 38Q 356886 1878441
transformer = Transformer.from_crs("EPSG:32638", "EPSG:4326", always_xy=True)
default_lon, default_lat = transformer.transform(356886, 1878441)

with st.sidebar:
  st.header("إعدادات المنطقة والتحليل")
  lat = st.number_input("خط العرض (Lat)", value=float(default_lat), format="%.6f")
  lon = st.number_input("خط الطول (Lon)", value=float(default_lon), format="%.6f")
  buffer_m = st.slider("نصف قطر منطقة التحليل (متر)", 1000, 10000, 3500, step=500)
  azimuth = st.slider("زاوية إضاءة الظلال (Azimuth)", 0, 360, 315, step=15)

  wells_file = st.file_uploader(
      "رفع ملف الآبار (CSV يحتوي على lon, lat, status)", type=["csv"]
  )
  drainage_file = st.file_uploader(
      "رفع شبكة التصريف (GeoJSON)", type=["geojson"]
  )

point = ee.Geometry.Point([lon, lat])
aoi = point.buffer(buffer_m).bounds()

# 1. DEM: Hillshade & Slope
dem = ee.Image("USGS/SRTMGL1_003").clip(aoi)
hillshade = ee.Terrain.hillshade(dem, azimuth=azimuth, elevation=35)
slope = ee.Terrain.slope(dem)

# 2. SAR: Sentinel-1 VV + Edge/Gradient indicator
s1 = (
    ee.ImageCollection("COPERNICUS/S1_GRD")
    .filterBounds(aoi)
    .filterDate("2025-01-01", "2026-12-01")
    .filter(ee.Filter.eq("instrumentMode", "IW"))
    .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV"))
    .select("VV")
    .median()
    .clip(aoi)
)
s1_smooth = s1.focal_median(30, "circle", "meters")
sar_grad = s1_smooth.gradient().x().hypot(s1_smooth.gradient().y())
dem_grad = dem.gradient().x().hypot(dem.gradient().y())

# مؤشر مركب مبدئي لإبراز التدرجات الخطية (DEM + SAR)
lineament_index = (
    dem_grad.unitScale(0, 0.3)
    .multiply(0.5)
    .add(sar_grad.unitScale(0, 3).multiply(0.5))
)

# عرض الخريطة التفاعلية
m = geemap.Map(center=[lat, lon], zoom=14)
m.addLayer(hillshade, {"min": 0, "max": 255}, "Hillshade (DEM)")
m.addLayer(
    slope,
    {"min": 0, "max": 35, "palette": ["green", "yellow", "red"]},
    "Slope (deg)",
    False,
)
m.addLayer(s1_smooth, {"min": -22, "max": -5}, "Sentinel-1 VV (dB)", False)
m.addLayer(
    lineament_index,
    {"min": 0.1, "max": 0.9, "palette": ["white", "orange", "darkred"]},
    "Lineament / Edge Index",
)

# إسقاط الآبار وحساب قربها من مؤشر الخطيات/التدرج
if wells_file is not None:
  df_wells = pd.read_csv(wells_file)
  if {"lon", "lat"}.issubset(df_wells.columns):
    status_col = "status" if "status" in df_wells.columns else None
    for _, row in df_wells.iterrows():
      w_pt = ee.Geometry.Point([float(row["lon"]), float(row["lat"])])
      val = lineament_index.reduceRegion(
          reducer=ee.Reducer.mean(), geometry=w_pt.buffer(60), scale=30
      ).getInfo()
      score = list(val.values())[0] if val else None
      label = str(row[status_col]) if status_col else "بئر"
      color = (
          "red"
          if "ضعيف" in label
          else ("purple" if "مقترح" in label else "blue")
      )
      m.add_marker(
          location=[float(row["lat"]), float(row["lon"])],
          popup=f"{label} | مؤشر التدرج (60m): {round(score, 3) if score is not None else 'N/A'}",
      )

    st.subheader("جدول تقاطع الآبار مع مؤشر الخطيات/التدرج (نطاق 60 م)")
    scores = []
    for _, row in df_wells.iterrows():
      w_pt = ee.Geometry.Point([float(row["lon"]), float(row["lat"])])
      val = lineament_index.reduceRegion(
          reducer=ee.Reducer.mean(), geometry=w_pt.buffer(60), scale=30
      ).getInfo()
      scores.append(list(val.values())[0] if val else np.nan)
    df_wells["lineament_index_60m"] = scores
    st.dataframe(df_wells, use_container_width=True)

if drainage_file is not None:
  gdf_drain = gpd.read_file(drainage_file)
  m.add_gdf(gdf_drain, layer_name="Drainage Network")

m.to_streamlit(height=550)
