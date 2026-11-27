import streamlit as st
import numpy as np
import matplotlib as mpl
import plotly.graph_objects as go

st.set_page_config(page_title="تحليل الخرائط الحرارية والرطوبة", layout="wide")
st.title("الخريطة الحرارية ومؤشر الرطوبة السطحية")

def make_thermal_rgba(grid_2d, colormap_name="RdYlBu_r", opacity=0.72):
    vmin, vmax = np.nanmin(grid_2d), np.nanmax(grid_2d)
    norm = np.clip((grid_2d - vmin) / (vmax - vmin + 1e-9), 0, 1)
    cmap = mpl.colormaps[colormap_name]
    rgba = cmap(norm)
    rgba[..., 3] = np.where(np.isnan(grid_2d), 0, opacity)
    return (rgba * 255).astype(np.uint8)

# إعدادات الموقع
with st.sidebar:
    st.header("إعدادات الموقع والتحليل")
    lat = st.number_input("خط العرض (Latitude)", value=15.1738, format="%.6f")
    lon = st.number_input("خط الطول (Longitude)", value=44.0873, format="%.6f")
    delta = st.slider("نطاق التغطية (درجات)", min_value=0.005, max_value=0.05, value=0.015, step=0.005)
    opacity = st.slider("شفافية الطبقة الحرارية", min_value=0.2, max_value=1.0, value=0.72, step=0.05)
    flow_angle = st.slider("اتجاه التدفق المتوقع (درجة)", min_value=0, max_value=360, value=135, step=5)
    show_grid = st.checkbox("إظهار شبكة الإحداثيات", value=True)

# توليد بيانات تجريبية (يمكن استبدالها ببيانات راستر LST / NDWI أو ملف مرفوع)
y, x = np.mgrid[-1:1:200j, -1:1:200j]
thermal_grid = (
    34.5
    - 6.5 * np.exp(-((x + 0.35) ** 2 + (y - 0.25) ** 2) / 0.14)
    - 2.5 * np.exp(-((x - 0.20) ** 2 + (y + 0.40) ** 2) / 0.20)
)

lon_min, lon_max = lon - delta, lon + delta
lat_min, lat_max = lat - delta, lat + delta

rgba_img = make_thermal_rgba(thermal_grid, colormap_name="RdYlBu_r", opacity=opacity)

fig = go.Figure()

# إضافة الطبقة الحرارية المرجّعة بالإحداثيات
fig.add_trace(
    go.Image(
        z=rgba_img,
        dx=(lon_max - lon_min) / rgba_img.shape[1],
        dy=(lat_max - lat_min) / rgba_img.shape[0],
        x0=lon_min,
        y0=lat_min,
        hovertemplate="خط الطول: %{x:.5f}<br>خط العرض: %{y:.5f}<extra></extra>",
    )
)

# نقطة الإحداثيات المحددة
fig.add_trace(
    go.Scatter(
        x=[lon],
        y=[lat],
        mode="markers+text",
        name="نقطة الرصد",
        text=[f"{lat:.4f}, {lon:.4f}"],
        textposition="top center",
        marker=dict(size=12, color="#FF1E56", line=dict(color="white", width=2)),
    )
)

# حساب بداية ونهاية سهم التدفق المتوقع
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
        textfont=dict(color="#00E5FF", size=12),
        showlegend=False,
    )
)

# شريط مقياس الألوان الجانبي
fig.add_trace(
    go.Scatter(
        x=[None],
        y=[None],
        mode="markers",
        marker=dict(
            colorscale="RdYlBu_r",
            cmin=float(np.nanmin(thermal_grid)),
            cmax=float(np.nanmax(thermal_grid)),
            colorbar=dict(
                title="مؤشر الحرارة/الرطوبة",
                titleside="right",
            ),
            showscale=True,
        ),
        hoverinfo="none",
        showlegend=False,
    )
)

fig.update_layout(
    height=520,
    margin=dict(l=10, r=10, t=20, b=20),
    xaxis=dict(
        title="خط الطول (Longitude)",
        range=[lon_min, lon_max],
        showgrid=show_grid,
        gridcolor="rgba(255,255,255,0.2)",
    ),
    yaxis=dict(
        title="خط العرض (Latitude)",
        range=[lat_min, lat_max],
        scaleanchor="x",
        scaleratio=1,
        showgrid=show_grid,
        gridcolor="rgba(255,255,255,0.2)",
    ),
    plot_bgcolor="#161b22",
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
